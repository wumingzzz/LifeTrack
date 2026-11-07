"""界面预览：把主窗口各页面渲染为 PNG 便于检查布局（开发工具）。

Qt 的 offscreen 平台在本机没有字体库，因此使用 windows 平台 + WA_DontShowOnScreen，
窗口不会真正显示在桌面上。
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

DEMO_DIR = ROOT / "demo_data"
os.environ.setdefault("LIFETRACK_DATA_DIR", str(DEMO_DIR))

from PyQt5.QtCore import Qt  # noqa: E402
from PyQt5.QtWidgets import QApplication  # noqa: E402

from lifetrack.services import Services  # noqa: E402
from lifetrack.ui import theme  # noqa: E402

OUT = ROOT / "screenshots"


def main() -> None:
    OUT.mkdir(exist_ok=True)
    services = Services.create(DEMO_DIR / "lifetrack.db")
    app = QApplication(sys.argv)
    app.setStyle("Fusion")
    app.setStyleSheet(theme.qss())

    from lifetrack.ui.main_window import MainWindow

    window = MainWindow(services)
    window.setAttribute(Qt.WA_DontShowOnScreen, True)
    window.resize(1360, 880)
    window.show()
    QApplication.processEvents()

    for key in ("dashboard", "time", "expense", "calendar", "diary", "habit", "stats", "settings"):
        window.navigate(key)
        QApplication.processEvents()
        QApplication.processEvents()
        window.grab().save(str(OUT / f"{key}.png"))
        print(f"saved {OUT / (key + '.png')}")

    services.close()


if __name__ == "__main__":
    main()
