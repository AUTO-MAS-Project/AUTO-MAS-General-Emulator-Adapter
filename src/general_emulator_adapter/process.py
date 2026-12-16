"""宿主窗口定位与本次启动的进程静音。"""

import asyncio
import time
from dataclasses import dataclass, field
from pathlib import Path

import psutil
from auto_mas_core import BackgroundTaskGroup, BackgroundTaskHandle
from auto_mas_core.utils import IS_WINDOWS, ProcessInfo, ProcessManager, get_logger

logger = get_logger("通用模拟器")


def _unique_pid(path: Path, arguments: list[str]) -> int | None:
    """仅对同名程序读取路径和参数，多开时无法唯一定位就放弃操作。"""
    target = path.resolve()
    name = target.name.casefold()
    match = None
    for proc in psutil.process_iter(["name"]):
        if (proc.info["name"] or "").casefold() != name:
            continue
        try:
            if Path(proc.exe()).resolve() != target:
                continue
            if arguments and proc.cmdline()[1:] != arguments:
                continue
        except (psutil.Error, OSError):
            continue
        if match is not None:
            return None
        match = proc.pid
    return match


async def find_window_process(
    path: Path | None, arguments: list[str]
) -> ProcessManager | None:
    """外部窗口仅用于窗口操作，不登记为本控制器的子进程。"""
    if not IS_WINDOWS or path is None:
        return None
    pid = await asyncio.to_thread(_unique_pid, path, arguments)
    if pid is None:
        return None
    manager = ProcessManager()
    try:
        await manager.search_process(
            ProcessInfo(pid=pid, exe=str(path)), timeout_seconds=1, owned=False
        )
    except RuntimeError:
        # 匹配后进程已经退出，ADB 连接仍可能可用。
        return None
    return manager


def has_window(manager: ProcessManager) -> bool:
    return manager.main_hwnd is not None


def maximize_window(manager: ProcessManager) -> bool:
    hwnd = manager.main_hwnd
    if hwnd is None:
        return False
    import win32con
    import win32gui

    win32gui.ShowWindow(hwnd, win32con.SW_MAXIMIZE)
    return win32gui.GetWindowPlacement(hwnd)[1] == win32con.SW_SHOWMAXIMIZED


def _audio_pids(pid: int) -> set[int]:
    return {pid, *(child.pid for child in psutil.Process(pid).children(recursive=True))}


@dataclass
class LaunchAudio:
    """仅跟随本次启动的进程，记录已静音的会话以便关闭或卸载时还原。"""

    group: BackgroundTaskGroup
    pending: set[int]
    states: dict[int, bool] = field(default_factory=dict)
    task: BackgroundTaskHandle[None] | None = None
    timer: asyncio.TimerHandle | None = None
    deadline: float = field(default_factory=lambda: time.monotonic() + 600)

    @classmethod
    async def start(cls, group: BackgroundTaskGroup, pid: int) -> "LaunchAudio | None":
        try:
            record = cls(group, await asyncio.to_thread(_audio_pids, pid))
            record._schedule()
            return record
        except (psutil.Error, OSError) as error:
            logger.warning(f"无法读取模拟器音频进程，跳过静音：{error}")
            return None

    def _schedule(self) -> None:
        # 等待首次发声期间不占用插件后台名额，也不阻塞宿主重载预检。
        if self.group.closing:
            return
        if time.monotonic() >= self.deadline:
            logger.warning(f"等待模拟器音频会话超时：{sorted(self.pending)}")
            return
        self.task = self.group.spawn(self._mute, retain_result=False)
        if self.task is None:
            self.timer = asyncio.get_running_loop().call_later(5, self._schedule)

    async def _mute(self) -> None:
        try:
            from auto_mas_core.host.utils import audio
        except ImportError:
            logger.warning("音频静音组件不可用，跳过静音")
            return

        # 音频枚举在线程里执行。即使宿主取消本次检查，也要收回已经修改的原值。
        async with asyncio.TaskGroup() as group:
            sample = group.create_task(audio.mute_once(self.pending))
            try:
                self.states.update(await asyncio.shield(sample))
            except asyncio.CancelledError:
                self.states.update(await sample)
                raise
        self.pending.difference_update(self.states)
        if self.pending:
            self.timer = asyncio.get_running_loop().call_later(5, self._schedule)

    async def restore(self) -> None:
        if self.task is not None:
            await self.task.wait_done()
        if self.timer is not None:
            self.timer.cancel()
        if self.states:
            from auto_mas_core.host.utils import audio

            await audio.restore_processes(self.states)
