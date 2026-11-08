"""应用入口：初始化 Qt、数据库与主窗口。"""
from __future__ import annotations

import os
import sys
import tempfile
import traceback
from datetime import datetime
from pathlib import Path

from PyQt5.QtCore import Qt
from PyQt5.QtGui import QFont
from PyQt5.QtWidgets import QApplication, QMessageBox, QSystemTrayIcon

from . import config
from .db import MigrationError
from .services import Services
from .single_instance import SingleInstance, instance_name
from .ui import theme


def _log_startup_error() -> Path | None:
    """把启动异常落盘，便于无控制台的打包版排查。

    依次尝试数据目录、程序目录、临时目录：部分安全软件会拦截未签名程序
    往临时目录写入，程序目录通常仍可写，能保住这份排查线索。
    """
    text = "".join(traceback.format_exception(*sys.exc_info()))
    program_dir = (
        Path(sys.executable).resolve().parent
        if getattr(sys, "frozen", False)
        else Path(__file__).resolve().parent.parent
    )
    for base in (config.DATA_DIR, program_dir, Path(tempfile.gettempdir())):
        try:
            base.mkdir(parents=True, exist_ok=True)
            path = base / "startup_error.log"
            with path.open("a", encoding="utf-8") as fh:
                fh.write(f"[{datetime.now():%Y-%m-%d %H:%M:%S}] startup failed\n")
                fh.write(text)
                fh.write("\n")
            return path
        except Exception:
            continue
    return None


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
    minimized = "--minimized" in args
    if "--no-tray" in args:
        os.environ["LIFETRACK_NO_TRAY"] = "1"
    if sys.platform == "win32":
        # Windows 用 AppUserModelID 关联任务栏/托盘图标；缺失时打包后的程序
        # 托盘图标可能不显示。必须在 QApplication 创建之前调用。
        try:
            import ctypes

            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(
                f"{config.APP_NAME}.TrayIcon.1.0"
            )
        except Exception:
            pass
    QApplication.setAttribute(Qt.AA_EnableHighDpiScaling, True)
    QApplication.setAttribute(Qt.AA_UseHighDpiPixmaps, True)
    app = QApplication(args)
    app.setApplicationName(config.APP_NAME)
    app.setApplicationDisplayName(f"{config.APP_NAME} · {config.APP_NAME_CN}")
    app.setOrganizationName(config.APP_NAME)
    app.setStyle("Fusion")
    app.setFont(QFont("Microsoft YaHei UI", 10))
    app.setStyleSheet(theme.qss())

    # 单实例：第二个进程只唤醒已有窗口，不碰数据库
    guard = None
    if not smoke_test and os.environ.get("LIFETRACK_NO_SINGLE_INSTANCE") != "1":
        guard = SingleInstance(instance_name(config.DB_PATH))
        if not guard.try_acquire():
            return 0

    _migrate_legacy_data()

    try:
        services = Services.create()
    except MigrationError as exc:
        log_path = _log_startup_error()
        backup = f"\n\n升级前的自动备份：\n{exc.backup_path}" if exc.backup_path else ""
        log_hint = f"\n\n详细记录：\n{log_path}" if log_path else ""
        QMessageBox.critical(
            None,
            "数据库升级失败",
            f"{exc}\n\n原有数据没有被删除，数据库仍停留在上一版本。"
            f"请关闭软件后备份数据目录，再联系维护者。{backup}{log_hint}\n\n数据目录：{config.DATA_DIR}",
        )
        return 1
    except Exception as exc:  # 数据库损坏 / 权限不足等
        print(f"STARTUP FAIL: {exc!r}", file=sys.stderr, flush=True)
        traceback.print_exc()
        log_path = _log_startup_error()
        log_hint = f"\n\n详细记录：\n{log_path}" if log_path else ""
        QMessageBox.critical(
            None,
            "无法启动 LifeTrack",
            f"数据库初始化失败：\n{exc}{log_hint}\n\n数据目录：{config.DATA_DIR}",
        )
        return 1

    try:
        services.backup.maybe_auto_backup()
    except Exception:
        pass

    try:
        services.trash.purge_expired(services.preferences.trash_retention_days)
    except Exception:
        pass

    try:
        services.autostart.refresh_if_enabled()
    except Exception:
        pass

    from .ui.main_window import MainWindow

    window = MainWindow(services)
    if guard is not None:
        guard.start_listening(window.activate_from_second_instance)
    tray_available = (
        QSystemTrayIcon.isSystemTrayAvailable()
        and os.environ.get("LIFETRACK_NO_TRAY") != "1"
    )
    app.setQuitOnLastWindowClosed(not tray_available)

    if smoke_test:
        # 打包后的自检：不显示窗口，验证数据库、界面与资源都能正常初始化
        window.setAttribute(Qt.WA_DontShowOnScreen, True)
        window.resize(1360, 880)
        window.show()
        app.processEvents()
        window.shutdown(save_state=False)
        return 0

    if minimized and tray_available:
        # 开机自启：只驻留托盘，不打断用户当前工作
        window.hide()
    else:
        window.present()
        if minimized and not tray_available:
            window.show_toast("系统托盘不可用，已按普通方式启动", "info")
    return app.exec_()
