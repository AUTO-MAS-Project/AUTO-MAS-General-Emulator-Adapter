"""验证宿主加载的插件入口和随包资源。"""

from pathlib import Path

import general_emulator_adapter


def test_package_files():
    package = Path(general_emulator_adapter.__file__).resolve().parent
    required = {
        "__init__.py",
        "adb.py",
        "config.py",
        "control.py",
        "plugin.py",
        "process.py",
        "py.typed",
        "auto_mas_icon.png",
        *(
            f"i18n/{locale}.json"
            for locale in ("zh_CN", "en", "ja", "zh-TW", "de-DE", "sv-SE")
        ),
    }
    missing = sorted(name for name in required if not (package / name).is_file())
    assert not missing, missing
