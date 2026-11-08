"""Phase 01 配色校准的改前 / 改后对照渲染。

同一份演示数据、同一个窗口尺寸、同一台机器，只切换 token 取值，
用于验证「只应有颜色变化」。

用法：
    python tools/preview_phase01.py            # 当前代码（改后）
    python tools/preview_phase01.py --legacy   # 还原 v1.2.0 色值（改前）
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

DEMO_DIR = ROOT / "demo_data"
DATA_DIR = Path(os.environ.setdefault("LIFETRACK_DATA_DIR", str(DEMO_DIR)))
os.environ.setdefault("LIFETRACK_NO_TRAY", "1")

LEGACY = "--legacy" in sys.argv

from PyQt5.QtCore import Qt  # noqa: E402
from PyQt5.QtWidgets import QApplication  # noqa: E402

from lifetrack.services import Services  # noqa: E402
from lifetrack.ui import theme  # noqa: E402

# v1.2.0 的色值；只在 --legacy 时覆盖，用于复现改前外观
LEGACY_TOKENS = {
    "MUTED": "#7D899B",
    "PRIMARY_600": "#4B7BF0",
    "PRIMARY_700": "#4B7BF0",
    "PRIMARY_DARK": "#3963D8",
    "SUCCESS_TEXT": "#3FB984",
    "SUCCESS_SOLID": "#3FB984",
    "WARNING_TEXT": "#EFA43C",
    "DANGER_TEXT": "#D34F4F",
    "SIDEBAR_TEXT": "#93A0B8",
    "SIDEBAR_MUTED": "#6C7A93",
}

PAGES = ("dashboard", "time", "expense", "calendar", "diary", "habit", "stats", "settings")
SIZE = (1440, 900)

MODE = "legacy" if LEGACY else "new"
OUT = Path(os.environ.get("LIFETRACK_PREVIEW_OUT", ROOT / "screenshots" / "phase01")) / MODE


def main() -> int:
    if LEGACY:
        for name, value in LEGACY_TOKENS.items():
            setattr(theme, name, value)

    # 临时试验某个 token：LIFETRACK_TOKEN_OVERRIDE='{"SUCCESS": "#1E7A54"}'
    override = os.environ.get("LIFETRACK_TOKEN_OVERRIDE")
    if override:
        import json

        for name, value in json.loads(override).items():
            setattr(theme, name, value)
        print("token override:", override)

    OUT.mkdir(parents=True, exist_ok=True)
    services = Services.create(DATA_DIR / "lifetrack.db")

    # 清掉上次的窗口状态，保证两次渲染的尺寸与页面完全一致
    services.preferences.window_geometry = ""
    services.preferences.last_page = ""
    services.preferences.window_maximized = False

    app = QApplication(sys.argv)
    app.setStyle("Fusion")
    app.setStyleSheet(theme.qss())

    from lifetrack.ui.dialogs.command_palette import CommandPalette
    from lifetrack.ui.main_window import MainWindow

    window = MainWindow(services)
    window.setAttribute(Qt.WA_DontShowOnScreen, True)
    window.resize(*SIZE)
    window.show()
    QApplication.processEvents()

    for key in PAGES:
        window.navigate(key)
        QApplication.processEvents()
        QApplication.processEvents()
        path = OUT / f"{key}.png"
        window.grab().save(str(path))
        print("saved", path.relative_to(ROOT))

    window.navigate("dashboard")
    QApplication.processEvents()
    palette = CommandPalette(services, window)
    palette.setAttribute(Qt.WA_DontShowOnScreen, True)
    palette.show()
    palette.input.setText("学习")
    palette._run_search()
    QApplication.processEvents()
    QApplication.processEvents()
    palette.grab().save(str(OUT / "palette.png"))
    print("saved", (OUT / "palette.png").relative_to(ROOT))
    palette.close()

    window.shutdown(save_state=False)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
