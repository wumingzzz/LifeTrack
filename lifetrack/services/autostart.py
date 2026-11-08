"""开机自启：只写当前用户的 Run 键，不需要管理员权限。

- 默认关闭，必须由用户在设置里显式打开；
- 每次启动刷新一次命令，程序目录搬家后不会指向旧路径；
- 写入失败（安全软件拦截等）会抛出带原因的错误，由界面明确提示，不静默。
"""
from __future__ import annotations

import sys
from pathlib import Path

RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
VALUE_NAME = "LifeTrack"
LAUNCH_ARGS = ("--minimized",)


def build_command(executable: str | Path, script: str | Path | None = None) -> str:
    """拼出 Windows 命令行：带引号，避免路径中有空格。"""
    parts = [f'"{Path(executable)}"']
    if script is not None:
        parts.append(f'"{Path(script)}"')
    parts.extend(LAUNCH_ARGS)
    return " ".join(parts)


class AutostartService:
    def __init__(
        self,
        app_name: str = VALUE_NAME,
        key_path: str = RUN_KEY,
        project_root: str | Path | None = None,
    ) -> None:
        self.app_name = app_name
        self.key_path = key_path
        self.project_root = Path(project_root) if project_root else Path(__file__).resolve().parents[2]

    @staticmethod
    def supported() -> bool:
        return sys.platform == "win32"

    def command(self) -> str:
        if getattr(sys, "frozen", False):
            return build_command(sys.executable)
        pythonw = Path(sys.executable).with_name("pythonw.exe")
        if not pythonw.exists():
            pythonw = Path(sys.executable)
        return build_command(pythonw, self.project_root / "run.py")

    # ------------------------------------------------------------ 注册表
    def is_enabled(self) -> bool:
        if not self.supported():
            return False
        import winreg

        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, self.key_path, 0, winreg.KEY_READ) as key:
                value, _kind = winreg.QueryValueEx(key, self.app_name)
                return bool(str(value).strip())
        except FileNotFoundError:
            return False
        except OSError:
            return False

    def enable(self) -> None:
        if not self.supported():
            raise RuntimeError("当前系统不支持开机自启")
        import winreg

        try:
            with winreg.CreateKeyEx(
                winreg.HKEY_CURRENT_USER, self.key_path, 0, winreg.KEY_SET_VALUE
            ) as key:
                winreg.SetValueEx(key, self.app_name, 0, winreg.REG_SZ, self.command())
        except OSError as exc:
            raise RuntimeError(f"无法写入开机启动项：{exc}") from exc

    def disable(self) -> None:
        if not self.supported():
            return
        import winreg

        try:
            with winreg.OpenKey(
                winreg.HKEY_CURRENT_USER, self.key_path, 0, winreg.KEY_SET_VALUE
            ) as key:
                winreg.DeleteValue(key, self.app_name)
        except FileNotFoundError:
            pass
        except OSError as exc:
            raise RuntimeError(f"无法删除开机启动项：{exc}") from exc

    def set_enabled(self, enabled: bool) -> None:
        if enabled:
            self.enable()
        else:
            self.disable()

    def refresh_if_enabled(self) -> None:
        """程序目录可能被移动：开关打开时把命令改写成当前路径。"""
        try:
            if self.is_enabled():
                self.enable()
        except RuntimeError:
            pass
