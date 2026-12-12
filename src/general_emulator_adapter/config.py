"""通用模拟器与原生 Android 连接配置。"""

from typing import Annotated

from auto_mas_core import (
    ConfigGroup,
    DualKeyCollection,
    EmulatorDeviceEntry,
    EmulatorEntry,
    ExecutablePath,
    UiVisibility,
    collection,
    ui,
    virtual_field,
)
from pydantic import Field


class GeneralDevice(EmulatorDeviceEntry):
    class Info(EmulatorDeviceEntry.Info):
        slot: Annotated[int, ui(visibility=UiVisibility.DISABLE)] = Field(
            default=0, ge=0, description="历史设备槽位，不再参与设备身份分配"
        )
        adb_address: Annotated[str, ui(visibility=UiVisibility.SHOW)] = Field(
            default="", description="ADB 地址或设备序列号"
        )
        arguments: list[str] = Field(default_factory=list, description="启动参数")

    class Session(ConfigGroup):
        backup: dict = Field(default_factory=dict, description="任务临时调整前的原值")

    info: Info = Field(default_factory=Info)  # pyright: ignore[reportIncompatibleVariableOverride]
    session: Annotated[Session, ui(visibility=UiVisibility.HIDE)] = Field(
        default_factory=Session
    )

    @virtual_field("ui.recovery_pending")
    def _get_recovery_pending(self) -> bool:
        return not self.info.tombstone and bool(self.session.backup)


class GeneralGame(EmulatorEntry):
    class Info(EmulatorEntry.Info):
        adb_path: ExecutablePath = Field(
            default=None, description="ADB 程序，留空使用系统 adb"
        )

    info: Info = Field(default_factory=Info)  # pyright: ignore[reportIncompatibleVariableOverride]
    devices: DualKeyCollection[GeneralDevice] = collection(  # pyright: ignore[reportIncompatibleVariableOverride]
        GeneralDevice, collection_type=DualKeyCollection
    )


@GeneralGame.connect(phase="runtime", group="info")
async def rebuild_on_configuration_change(sender, event):
    """驱动捕获的配置改变时重建，名称与设置策略变化沿用当前控制器。"""
    if event.field in {"adb_path", "path"} and event.value != event.old_value:
        from auto_mas_core.host.core import GameManager

        await GameManager.rebuild_control(sender)


GAME_TYPE_KEY = "general_emulator"
