"""回归检查：中文输入法组合期间不会把拼音串写进正文或用于筛选。

通过真实的 QInputMethodEvent 模拟微软拼音的「预编辑 -> 上屏」过程，复现用户描述的
慢速输入时正文变成 wo'shi'yi'ge'ren 的问题，并验证日记页（标题/正文/搜索框）与
花销页搜索框修复后的行为。

运行：python tools/verify_ime_diary.py
"""
from __future__ import annotations

import os
import sys
import tempfile
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

DATA = Path(tempfile.mkdtemp(prefix="lifetrack_ime_"))
os.environ["LIFETRACK_DATA_DIR"] = str(DATA)
os.environ["LIFETRACK_NO_TRAY"] = "1"

from PyQt5.QtCore import Qt  # noqa: E402
from PyQt5.QtGui import QInputMethodEvent  # noqa: E402
from PyQt5.QtTest import QTest  # noqa: E402
from PyQt5.QtWidgets import QApplication  # noqa: E402

from lifetrack.services import Services  # noqa: E402
from lifetrack.ui import theme  # noqa: E402
from lifetrack.ui.main_window import MainWindow  # noqa: E402

RESULTS: list[tuple[str, bool]] = []
PREEDIT = "wo'shi'yi'ge'ren"
COMMITTED = "我是一个人"


def check(name: str, ok: bool, detail: str) -> None:
    RESULTS.append((name, ok))
    print(("PASS " if ok else "FAIL ") + name + " | " + detail)


def preedit(widget, text: str) -> None:
    QApplication.sendEvent(widget, QInputMethodEvent(text, []))


def commit(widget, text: str, replace_len: int) -> None:
    event = QInputMethodEvent()
    event.setCommitString(text, 0, replace_len)
    QApplication.sendEvent(widget, event)


def stored(services, day) -> tuple[str, str]:
    entry = services.diary.load(day)
    return (entry.title, entry.content) if entry else ("", "")


def main() -> int:
    services = Services.create(DATA / "lifetrack.db")
    app = QApplication(sys.argv)
    app.setStyle("Fusion")
    app.setStyleSheet(theme.qss())
    window = MainWindow(services)
    window.setAttribute(Qt.WA_DontShowOnScreen, True)
    window.resize(1360, 880)
    window.show()
    QApplication.processEvents()
    window.navigate("diary")
    QApplication.processEvents()
    page = window.pages["diary"]
    day = page.current_date
    editor = page.content_edit
    editor.setFocus()
    QApplication.processEvents()

    # --- 1. 组合开始：拼音串进入编辑器，但不得触发自动保存 ---
    preedit(editor, PREEDIT)
    QApplication.processEvents()
    check("组合态被识别", editor.is_composing(), f"is_composing={editor.is_composing()}")
    check("组合期间不标记为已修改", not page._dirty, f"_dirty={page._dirty}")

    # 隐藏窗口下 Qt 不把 preedit 渲染进文档，这里手动插入拼音串，
    # 复现真实输入法组合时「文档里已经有 wo'shi'yi'ge'ren」的状态。
    editor.insertPlainText(PREEDIT)
    QApplication.processEvents()
    check("复现前提：组合中文档含未上屏拼音", PREEDIT in editor.toPlainText(),
          f"编辑器内容='{editor.toPlainText()}'")
    check("拼音串出现时仍不标记为已修改", not page._dirty, f"_dirty={page._dirty}")
    check("组合期间不启动自动保存计时器", not page._autosave.isActive(),
          f"timerActive={page._autosave.isActive()}")

    # --- 2. 模拟「停顿超过 900ms」/ 手动 Ctrl+S：不得把拼音写进数据库 ---
    page.save_now()
    check("组合中强制保存被推迟", page._autosave.isActive(),
          f"timerActive={page._autosave.isActive()}")
    title, content = stored(services, day)
    check("数据库未被写入拼音串", PREEDIT not in content and PREEDIT not in title,
          f"库中标题='{title}' 正文='{content}'")
    check("编辑器内容与组合态均未被打断",
          editor.is_composing() and PREEDIT in editor.toPlainText(),
          f"is_composing={editor.is_composing()} 内容='{editor.toPlainText()}'")

    # --- 3. 中文上屏，恢复正常自动保存 ---
    editor.setPlainText("")  # 输入法用上屏文字替换掉预编辑串
    QApplication.processEvents()
    commit(editor, COMMITTED, 0)
    QApplication.processEvents()
    check("组合结束后状态复位", not editor.is_composing(),
          f"is_composing={editor.is_composing()}")
    check("正文为纯中文、无拼音残留", editor.toPlainText() == COMMITTED,
          f"内容='{editor.toPlainText()}'")
    check("上屏后标记为已修改并重启计时器", page._dirty and page._autosave.isActive(),
          f"_dirty={page._dirty} timerActive={page._autosave.isActive()}")

    QTest.qWait(1100)  # 等 900ms 防抖到期
    QApplication.processEvents()
    title, content = stored(services, day)
    check("自动保存写入的是中文而非拼音", content == COMMITTED and PREEDIT not in content,
          f"库中正文='{content}'")
    check("保存后脏标记清除", not page._dirty, f"_dirty={page._dirty}")
    status = page.status_label.text()
    check("保存时间戳为当前时刻而非 00:00", status.startswith("已保存 ") and not status.endswith("00:00"),
          f"状态='{status}'")

    # --- 4. 标题输入框同样受保护 ---
    title_edit = page.title_edit
    title_edit.setFocus()
    QApplication.processEvents()
    preedit(title_edit, "ri'ji")
    QApplication.processEvents()
    before = stored(services, day)
    page.save_now()
    after = stored(services, day)
    check("标题组合期间拼音不入库", before == after and "ri'ji" not in after[0],
          f"库中标题='{after[0]}'")
    commit(title_edit, "日记", len("ri'ji"))
    QApplication.processEvents()
    QTest.qWait(1100)
    QApplication.processEvents()
    check("标题上屏后正确落库", stored(services, day)[0] == "日记",
          f"库中标题='{stored(services, day)[0]}'")

    # --- 5. 搜索框组合期间不执行搜索 ---
    search = page.search_edit
    search.setFocus()
    QApplication.processEvents()
    preedit(search, "sou'suo")
    QApplication.processEvents()
    calls = []
    original = page._refresh_list
    page._refresh_list = lambda: calls.append(1) or original()
    page._run_search()
    check("搜索框组合期间不刷新列表", not calls and search.is_composing(),
          f"refresh调用={len(calls)} is_composing={search.is_composing()}")
    commit(search, "搜索", len("sou'suo"))
    QApplication.processEvents()
    page._run_search()
    check("搜索框上屏后正常搜索", bool(calls), f"refresh调用={len(calls)}")
    page._refresh_list = original

    # --- 6. 非 IME 的普通输入仍会自动保存（无回归） ---
    editor.clear()
    editor.setPlainText("直接输入的内容")
    QApplication.processEvents()
    QTest.qWait(1100)
    QApplication.processEvents()
    check("普通键盘输入仍自动保存", stored(services, day)[1] == "直接输入的内容",
          f"库中正文='{stored(services, day)[1]}'")

    # --- 7. 花销页搜索框同样受组合态保护 ---
    window.navigate("expense")
    QApplication.processEvents()
    expense = window.pages["expense"]
    search2 = expense.search_edit
    calls2: list[int] = []
    orig_pop = expense._populate_table
    expense._populate_table = lambda: calls2.append(1) or orig_pop()
    preedit(search2, "can'ying")
    QApplication.processEvents()
    expense._apply_filter()
    check("花销页搜索框组合期间不筛选", not calls2 and search2.is_composing(),
          f"刷新次数={len(calls2)} is_composing={search2.is_composing()}")
    commit(search2, "餐饮", len("can'ying"))
    QApplication.processEvents()
    check("花销页中文上屏后正常筛选", bool(calls2) and search2.text() == "餐饮",
          f"刷新次数={len(calls2)} 搜索词='{search2.text()}'")
    expense._populate_table = orig_pop

    failed = [name for name, ok in RESULTS if not ok]
    print(f"\n汇总：{len(RESULTS) - len(failed)}/{len(RESULTS)} 通过")
    app.quit()
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
