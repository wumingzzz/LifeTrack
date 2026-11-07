"""应用入口：初始化 Qt、数据库与主窗口。"""
from __future__ import annotations

import sys

from PyQt5.QtCore import Qt
from PyQt5.QtGui import QFont
from PyQt5.QtWidgets import QApplication, QMessageBox

from . import config
from .services import Services
from .ui import theme


def main(argv: list[str] | None = None) -> int:
    args = argv if argv is not None else sys.argv
    smoke_test = "--smoke-test" in args
    QApplication.setAttribute(Qt.AA_EnableHighDpiScaling, True)
    QApplication.setAttribute(Qt.AA_UseHighDpiPixmaps, True)
    app = QApplication(args)
    app.setApplicationName(config.APP_NAME)
    app.setApplicationDisplayName(f"{config.APP_NAME} · {config.APP_NAME_CN}")
    app.setOrganizationName(config.APP_NAME)
    app.setStyle("Fusion")
    app.setFont(QFont("Microsoft YaHei UI", 10))
    app.setStyleSheet(theme.qss())

    try:
        services = Services.create()
    except Exception as exc:  # 数据库损坏 / 权限不足等
        QMessageBox.critical(
            None,
            "无法启动 LifeTrack",
            f"数据库初始化失败：\n{exc}\n\n数据目录：{config.DATA_DIR}",
        )
        return 1

    try:
        services.backup.maybe_auto_backup()
    except Exception:
        pass

    from .ui.main_window import MainWindow

    window = MainWindow(services)
    if smoke_test:
        # 打包后的自检：不显示窗口，验证数据库、界面与资源都能正常初始化
        window.setAttribute(Qt.WA_DontShowOnScreen, True)
        window.resize(1360, 880)
        window.show()
        app.processEvents()
        window.close()
        return 0

    screen = app.primaryScreen()
    if screen is not None:
        available = screen.availableGeometry()
        width = min(1380, max(1080, available.width() - 80))
        height = min(900, max(700, available.height() - 100))
        window.resize(width, height)
    window.show()
    return app.exec_()
