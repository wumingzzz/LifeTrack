"""v1.2.0 界面预览：命令面板（空查询 / 有结果）与设置页（自启开关）。

沿用 preview.py 的方式：windows 平台 + WA_DontShowOnScreen，不打扰桌面。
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

    from lifetrack.ui.dialogs.command_palette import CommandPalette
    from lifetrack.ui.main_window import MainWindow

    window = MainWindow(services)
    window.setAttribute(Qt.WA_DontShowOnScreen, True)
    window.resize(1360, 880)
    window.show()
    QApplication.processEvents()

    palette = CommandPalette(services, window)
    palette.setAttribute(Qt.WA_DontShowOnScreen, True)
    palette.show()
    QApplication.processEvents()
    palette.grab().save(str(OUT / "palette_actions.png"))
    print("saved palette_actions.png")

    palette.input.setText("学习")
    palette._run_search()
    QApplication.processEvents()
    QApplication.processEvents()
    palette.grab().save(str(OUT / "palette_results.png"))
    print("saved palette_results.png")
    palette.close()

    window.navigate("settings")
    QApplication.processEvents()
    QApplication.processEvents()
    window.grab().save(str(OUT / "settings_v120.png"))
    print("saved settings_v120.png")

    services.close()


if __name__ == "__main__":
    main()
