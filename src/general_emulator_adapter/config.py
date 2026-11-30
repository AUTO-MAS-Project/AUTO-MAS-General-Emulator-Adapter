"""通用模拟器与原生 Android 连接配置。"""

from typing import Annotated

from auto_mas_core import (
    DualKeyCollection,
    EmulatorEntry,
    ExecutablePath,
    UiVisibility,
    collection,
    ui,
)
from auto_mas_core.devices import ManagedEmulatorDevice
from pydantic import Field


class GeneralDevice(ManagedEmulatorDevice):
    class Info(ManagedEmulatorDevice.Info):
        adb_address: Annotated[str, ui(visibility=UiVisibility.SHOW)] = Field(
            default="", description="ADB 地址或设备序列号"
        )
        arguments: list[str] = Field(default_factory=list, description="启动参数")

    info: Info = Field(default_factory=Info)  # pyright: ignore[reportIncompatibleVariableOverride]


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
        await sender._control.rebuild()
