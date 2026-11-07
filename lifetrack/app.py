"""应用入口：初始化 Qt、数据库与主窗口。"""
from __future__ import annotations

import os
import sys

from PyQt5.QtCore import Qt
from PyQt5.QtGui import QFont
from PyQt5.QtWidgets import QApplication, QMessageBox, QSystemTrayIcon

from . import config
from .db import MigrationError
from .services import Services
from .ui import theme


def _migrate_legacy_data() -> None:
    """首次使用便携目录时把旧数据复制过来，旧文件保留不删。

    显式指定 LIFETRACK_DATA_DIR（测试/自定义目录）时不迁移，避免污染隔离数据。
    """
    if os.environ.get("LIFETRACK_DATA_DIR"):
        return
    old_dir, new_dir = config.LEGACY_DATA_DIR, config.DATA_DIR
    try:
        if old_dir.resolve() == new_dir.resolve() or not old_dir.exists():
            return
    except OSError:
        return
    old_db, new_db = old_dir / "lifetrack.db", config.DB_PATH
    if new_db.exists() or not old_db.exists():
        return
    try:
        new_dir.mkdir(parents=True, exist_ok=True)
        import shutil
        import sqlite3

        src = sqlite3.connect(str(old_db))
        dst = sqlite3.connect(str(new_db))
        try:
            src.backup(dst)  # 在线备份 API，保证复制时数据一致
        finally:
            dst.close()
            src.close()
        for sub in ("backups", "exports"):
            src_dir, dst_dir = old_dir / sub, new_dir / sub
            if not src_dir.is_dir():
                continue
            dst_dir.mkdir(parents=True, exist_ok=True)
            for item in src_dir.iterdir():
                if item.is_file() and not (dst_dir / item.name).exists():
                    shutil.copy2(item, dst_dir / item.name)
    except Exception as exc:  # 迁移失败不阻断启动，旧数据仍在原处
        print(f"legacy data migration failed: {exc}", file=sys.stderr)
        try:
            new_db.unlink(missing_ok=True)
        except OSError:
            pass


def main(argv: list[str] | None = None) -> int:
    args = argv if argv is not None else sys.argv
    smoke_test = "--smoke-test" in args
    if "--no-tray" in args:
        os.environ["LIFETRACK_NO_TRAY"] = "1"
    QApplication.setAttribute(Qt.AA_EnableHighDpiScaling, True)
    QApplication.setAttribute(Qt.AA_UseHighDpiPixmaps, True)
    app = QApplication(args)
    app.setApplicationName(config.APP_NAME)
    app.setApplicationDisplayName(f"{config.APP_NAME} · {config.APP_NAME_CN}")
    app.setOrganizationName(config.APP_NAME)
    app.setStyle("Fusion")
    app.setFont(QFont("Microsoft YaHei UI", 10))
    app.setStyleSheet(theme.qss())

    _migrate_legacy_data()

    try:
        services = Services.create()
    except MigrationError as exc:
        backup = f"\n\n升级前的自动备份：\n{exc.backup_path}" if exc.backup_path else ""
        QMessageBox.critical(
            None,
            "数据库升级失败",
            f"{exc}\n\n原有数据没有被删除，数据库仍停留在上一版本。"
            f"请关闭软件后备份数据目录，再联系维护者。{backup}\n\n数据目录：{config.DATA_DIR}",
        )
        return 1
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
    tray_ready = (
        QSystemTrayIcon.isSystemTrayAvailable()
        and services.preferences.minimize_to_tray
        and os.environ.get("LIFETRACK_NO_TRAY") != "1"
    )
    app.setQuitOnLastWindowClosed(not tray_ready)

    if smoke_test:
        # 打包后的自检：不显示窗口，验证数据库、界面与资源都能正常初始化
        window.setAttribute(Qt.WA_DontShowOnScreen, True)
        window.resize(1360, 880)
        window.show()
        app.processEvents()
        window.shutdown()
        return 0

    screen = app.primaryScreen()
    if screen is not None:
        available = screen.availableGeometry()
        width = min(1380, max(1080, available.width() - 80))
        height = min(900, max(700, available.height() - 100))
        window.resize(width, height)
    window.show()
    return app.exec_()
