"""应用入口：初始化 Qt、数据库与主窗口。"""
from __future__ import annotations


import os
import sys
import tempfile
import traceback
from datetime import datetime
from pathlib import Path

from PyQt5.QtCore import Qt, QTimer
from PyQt5.QtGui import QFont
from PyQt5.QtWidgets import QApplication, QMessageBox, QSystemTrayIcon

from . import config
from .db import MigrationError
from .services import Services
from .services.preferences import (
    FONT_RENDER_AUTO,
    FONT_RENDER_CHOICES,
    FONT_RENDER_GRAY,
)
from .single_instance import SingleInstance, instance_name
from .ui import theme
from .ui.components import KeyboardFocus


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


def _system_scale() -> float:
    """系统缩放比例（1.25 表示 125%）。不依赖 Qt，可在建 QApplication 前调用。"""
    if sys.platform != "win32":
        return 1.0
    try:
        import winreg

        with winreg.OpenKey(
            winreg.HKEY_CURRENT_USER, r"Control Panel\Desktop\WindowMetrics"
        ) as key:
            dpi, _ = winreg.QueryValueEx(key, "AppliedDPI")
        return float(dpi) / 96.0 if dpi else 1.0
    except Exception:
        return 1.0


def _read_font_render() -> str:
    """读取字体渲染偏好。

    字体引擎只能在创建 QApplication 之前决定，所以这里直接只读查一次
    settings 表，不复用 Services（那会触发迁移、可能弹窗）。
    """
    env = os.environ.get("LIFETRACK_FONT_AA", "").strip().lower()
    if env in FONT_RENDER_CHOICES:
        return env
    try:
        import sqlite3

        uri = f"file:{config.DB_PATH.as_posix()}?mode=ro"
        conn = sqlite3.connect(uri, uri=True, timeout=0.5)
        try:
            row = conn.execute("SELECT value FROM settings WHERE key = 'font_render'").fetchone()
        finally:
            conn.close()
        value = str(row[0]).strip().lower() if row else ""
        return value if value in FONT_RENDER_CHOICES else FONT_RENDER_AUTO
    except Exception:
        return FONT_RENDER_AUTO


def _prefer_grayscale(mode: str) -> bool:
    """是否改用灰度抗锯齿：auto 跟随系统缩放，gray 强制，system 保持系统 ClearType。"""
    if mode == FONT_RENDER_GRAY:
        return True
    if mode == FONT_RENDER_AUTO:
        return _system_scale() >= 1.25
    return False


def _select_font_engine(grayscale: bool) -> None:
    """高分屏改用 FreeType 字体引擎。

    Windows 上 Qt 5 高 DPI 时走 DirectWrite，而 DirectWrite 只提供
    3x1 次像素纹理，没有灰度抗锯齿；QFont.NoSubpixelAntialias 在那条路径上
    被忽略。FreeType 引擎才有干净的灰度抗锯齿（代价是彩色 emoji 变单色）。
    """
    if not grayscale or sys.platform != "win32":
        return
    platform = os.environ.get("QT_QPA_PLATFORM", "").strip()
    if platform and not platform.startswith("windows"):
        return
    if "fontengine=" in platform:
        return
    os.environ["QT_QPA_PLATFORM"] = f"{platform or 'windows'}:fontengine=freetype"


def _apply_ui_font(app: QApplication, grayscale: bool) -> None:
    """统一界面字体，并在高缩放屏上关掉 ClearType 次像素抗锯齿。

    ClearType 把竖笔画拆成 RGB 三个子像素分别取覆盖率，笔画两侧会留下橙/蓝
    彩边；字号越小、笔画越细越明显，中文密排笔画看起来就是「毛刺」。
    """
    font = QFont("Microsoft YaHei UI", 10)
    if grayscale:
        font.setStyleStrategy(QFont.PreferAntialias | QFont.NoSubpixelAntialias)
    app.setFont(font)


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
    grayscale = _prefer_grayscale(_read_font_render())
    _select_font_engine(grayscale)
    app = QApplication(args)
    app.setApplicationName(config.APP_NAME)
    app.setApplicationDisplayName(f"{config.APP_NAME} · {config.APP_NAME_CN}")
    app.setOrganizationName(config.APP_NAME)
    app.setStyle("Fusion")
    _apply_ui_font(app, grayscale)
    app.setStyleSheet(theme.qss())
    # 只在键盘导航时画焦点环；挂在 app 上保持 Python 引用，避免事件过滤器被回收
    app._keyboard_focus = KeyboardFocus(app)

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

    # 界面语言在创建任何窗口/托盘菜单前确定；LIFETRACK_LANG 供自动化测试覆盖
    from . import i18n

    env_lang = os.environ.get("LIFETRACK_LANG", "").strip().lower()
    lang = env_lang if env_lang in i18n.LANGS else services.preferences.language
    i18n.set_language(lang)
    if i18n.is_english():
        app.setApplicationDisplayName(config.APP_NAME)

    # 界面配色在创建任何窗口前确定；LIFETRACK_THEME 供自动化测试覆盖。
    # 早期 setStyleSheet 用的是默认配色，这里按偏好切换后重设一次。
    theme_name = os.environ.get("LIFETRACK_THEME", "").strip().lower()
    if theme_name not in theme.THEME_CHOICES:
        theme_name = services.preferences.ui_theme
    theme.set_theme(theme_name)
    app.setStyleSheet(theme.qss())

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
        # 自检只关心「建得起来、关得掉、返回 0」，不需要 Python 的退出清理。
        # 新增记忆点页后 Qt 对象树更大，Py_Finalize 阶段随机析构仍会偶发
        # access violation（rc=139）；跑完一次完整事件循环后直接以真实结果结束，
        # 数据库已在 shutdown() 里关闭，这里跳过析构是安全的。
        QTimer.singleShot(0, app.quit)
        code = app.exec_()
        sys.stdout.flush()
        sys.stderr.flush()
        os._exit(code)

    if minimized and tray_available:
        # 开机自启：只驻留托盘，不打断用户当前工作
        window.hide()
    else:
        window.present()
        if minimized and not tray_available:
            window.show_toast("系统托盘不可用，已按普通方式启动", "info")
    return app.exec_()
