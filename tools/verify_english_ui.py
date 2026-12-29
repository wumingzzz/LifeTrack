"""英文界面级验收：在隔离临时库中以英文启动真实 Qt 主窗口，验证翻译与功能不串数据。

用法：
    python tools/verify_english_ui.py
    python tools/verify_english_ui.py --shots D:/tmp/lt_en_shots   # 同时导出英文界面截图
"""
from __future__ import annotations

import os
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

TMP = Path(tempfile.mkdtemp(prefix="lifetrack_en_check_"))
os.environ["LIFETRACK_DATA_DIR"] = str(TMP)
os.environ["LIFETRACK_NO_TRAY"] = "1"
os.environ["LIFETRACK_NO_RESTART"] = "1"

from PyQt5.QtCore import Qt
from PyQt5.QtWidgets import QApplication, QLabel, QPushButton

from lifetrack import config, i18n
from lifetrack.services import Services
from lifetrack.services.preferences import LANG_EN, LANG_ZH

RESULTS: list[tuple[str, bool, str]] = []


def check(name: str, detail: str, ok: bool) -> None:
    RESULTS.append((name, ok, detail))
    print(("PASS " if ok else "FAIL ") + name + " | " + detail, flush=True)


def find_remaining_cn(widgets: list) -> list[str]:
    found: set[str] = set()
    for w in widgets:
        if not (isinstance(w, (QLabel, QPushButton)) and w.isVisible()):
            continue
        txt = w.text().strip()
        if not txt or txt.startswith("──"):
            continue
        if any("一" <= ch <= "鿿" for ch in txt):
            found.add(txt[:60])
    return sorted(found)


def main() -> int:
    app = QApplication.instance() or QApplication(sys.argv)
    app.setStyle("Fusion")
    from lifetrack.ui import theme

    app.setStyleSheet(theme.qss())
    i18n.set_language(LANG_EN)

    services = Services.create(TMP / "lifetrack.db")
    services.preferences.language = LANG_EN
    from lifetrack.ui.main_window import MainWindow

    window = MainWindow(services)
    window.setAttribute(Qt.WA_DontShowOnScreen, True)
    window.resize(1440, 900)
    window.show()
    app.processEvents()

    # 1. 侧栏九项全部为英文
    nav_texts = {k: b.text() for k, b in window.nav_buttons.items()}
    check("侧栏导航英文", str(nav_texts), all(not any("一" <= c <= "鿿" for c in v) for v in nav_texts.values()))

    # 2. 九个页面均可切换
    ok_nav = True
    for key in ("dashboard", "time", "expense", "calendar", "diary", "memory", "habit", "stats", "settings"):
        window.navigate(key)
        app.processEvents()
        if window.stack.currentWidget() is not window.pages[key]:
            ok_nav = False
    check("英文模式九页切换", "9 pages navigated", ok_nav)

    # 3. 落一条真实餐饮花销与一条学习记录，检查数据库分类仍是中文、界面显示英文
    cat_id = next(c.id for c in services.categories.list("expense") if c.name == "餐饮")
    from lifetrack.utils import today

    day = today()
    services.expense.add(day, "35.50", cat_id, "Lunch with team")
    window.navigate("expense")
    window.pages["expense"].refresh()
    app.processEvents()

    # 检查筛选下拉中存在 Dining 且通过 currentData 选它能过滤出记录
    page = window.pages["expense"]
    combo = page.filter_category
    dining_idx = combo.findData(cat_id)
    item_label = combo.itemText(dining_idx) if dining_idx >= 0 else "(missing)"
    combo.setCurrentIndex(dining_idx)
    app.processEvents()
    visible_rows = page.table.rowCount() if hasattr(page, "table") else -1
    check(
        "英文分类筛选按 ID 生效",
        f"option='{item_label}', rows={visible_rows}",
        item_label == "Dining" and visible_rows == 1,
    )

    # 数据库内分类名仍为中文「餐饮」
    cats_in_db = [c.name for c in services.categories.list("expense")]
    check("数据库分类名保持中文", "餐饮 in db" if "餐饮" in cats_in_db else str(cats_in_db), "餐饮" in cats_in_db)

    # 4. 设置页语言下拉切换
    window.navigate("settings")
    settings_page = window.pages["settings"]
    app.processEvents()
    lang_combo = settings_page.lang_combo
    en_selected = lang_combo.currentData() == LANG_EN
    btn_init_hidden = not settings_page.lang_restart_btn.isVisible()
    lang_combo.setCurrentIndex(lang_combo.findData(LANG_ZH))
    saved_zh = services.preferences.language == LANG_ZH
    btn_visible_zh = settings_page.lang_restart_btn.isVisible()
    lang_combo.setCurrentIndex(lang_combo.findData(LANG_EN))
    saved_en = services.preferences.language == LANG_EN
    btn_visible_en = settings_page.lang_restart_btn.isVisible()
    check(
        "语言下拉持久化与重启按钮联动",
        f"init_en={en_selected}(btn_hidden={btn_init_hidden}), to_zh={saved_zh}(btn={btn_visible_zh}), back_en={saved_en}(btn={btn_visible_en})",
        en_selected and btn_init_hidden and saved_zh and btn_visible_zh and saved_en and not btn_visible_en,
    )

    # 5. 扫描英文模式下可见控件的中文残留（报告性质 + 关键入口必须为英文）
    residual_report: list[str] = []
    for key in ("dashboard", "time", "expense", "calendar", "diary", "memory", "habit", "stats", "settings"):
        window.navigate(key)
        window.pages[key].refresh()
        app.processEvents()
        res = find_remaining_cn(window.pages[key].findChildren((QLabel, QPushButton)))
        if res:
            residual_report.append(f"[{key}] " + " / ".join(res[:8]))
    print("\n--- Visible CN text in EN mode (informational) ---")
    for line in residual_report:
        print(line)
    print("--- end residual report ---\n")

    # 导出截图便于人工核对排版
    if "--shots" in sys.argv:
        idx = sys.argv.index("--shots")
        out_dir = Path(sys.argv[idx + 1])
        out_dir.mkdir(parents=True, exist_ok=True)
        for key in ("dashboard", "time", "expense", "stats", "settings"):
            window.navigate(key)
            window.pages[key].refresh()
            app.processEvents()
            app.processEvents()
            window.grab().save(str(out_dir / f"{key}.png"))
        print("Screenshots saved to", out_dir)

    services.close()
    passed = sum(1 for _, ok, _ in RESULTS if ok)
    total = len(RESULTS)
    print(f"\n英文界面验收：{passed}/{total} 通过")
    sys.stdout.flush()
    sys.stderr.flush()
    os._exit(0 if passed == total else 1)


if __name__ == "__main__":
    main()
