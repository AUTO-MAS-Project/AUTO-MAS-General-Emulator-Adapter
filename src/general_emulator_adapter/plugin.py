"""游戏适配登记；具体控制器资源由配置信号与插件生命周期配对释放。"""

from functools import partial

from auto_mas_core import Config, GameAdapterPlugin, GameTypeDecl, config_manager
from auto_mas_core.adapters.game import game_control_created
from auto_mas_core.utils import get_logger

from .config import GAME_TYPE_KEY, GeneralDevice, GeneralGame
from .control import Control, search


class Plugin(GameAdapterPlugin):
    game_type_key = GAME_TYPE_KEY
    decl = GameTypeDecl(
        game_class=GeneralGame,
        device_class=GeneralDevice,
        control_class=Control,
        search=search,
    )

    async def on_enable(self):
        self._controls = {}

        # 配置信号在回调上记录解订信息，绑定方法本身不能附加属性。
        self._remove_receiver = partial(self.remove_control)
        game_control_created.connect(self.prepare_created_control, weak=False)
        Config.GameConfig.connect(self._remove_receiver, phase="runtime", kind="remove")
        for entry in self.instances():
            if entry._game_control is not None:
                await self.prepare_created_control(entry, control=entry._control)

    async def prepare_created_control(self, sender, *, control):
        if not isinstance(sender, GeneralGame):
            return
        previous = self._controls.get(sender.uid)
        if previous is control:
            return
        control.background_tasks = self.background_tasks

        async def rollback():
            if previous is None:
                self._controls.pop(sender.uid, None)
            else:
                self._controls[sender.uid] = previous
            await control.close_resources()

        async def complete():
            if previous is not None:
                await previous.close_resources()
            if self._controls.get(sender.uid) is not control:
                return
            try:
                await control.refresh()
                await control.restore_resources()
            except Exception as error:  # noqa: BLE001 - 设备离线时保留配置，允许稍后重试
                get_logger("游戏适配").warning(
                    f"游戏暂不可用，保留配置和恢复材料：{error}"
                )

        async with config_manager.transaction():
            self._controls[sender.uid] = control
            config_manager.on_rollback(rollback)
            config_manager.on_commit(complete)

    async def remove_control(self, _sender, event):
        if not isinstance(event.entry, GeneralGame):
            return
        control = self._controls.get(event.uid)
        if control is None:
            return

        async def complete():
            if self._controls.get(event.uid) is control:
                self._controls.pop(event.uid)
            await control.close_resources()

        config_manager.on_commit(complete)

    async def on_disable(self):
        await self.on_teardown()

    async def on_fail_cleanup(self, during, lifecycle_context, exc):
        await self.on_teardown()

    async def on_teardown(self):
        game_control_created.disconnect(self.prepare_created_control)
        if hasattr(self, "_remove_receiver"):
            Config.GameConfig.disconnect(
                self._remove_receiver, phase="runtime", kind="remove"
            )
        controls = getattr(self, "_controls", {})
        self._controls = {}
        for control in controls.values():
            try:
                await control.close_resources()
            except Exception as error:  # noqa: BLE001 - 继续清理其他控制器
                get_logger("游戏适配").warning(f"游戏观察资源清理失败：{error}")
