"""回归检查：近 7 天图表标签与真实日期一致 + 记录条数卡片文案。

在隔离临时库中只在 2026-11-07（周六）写一条 9 小时记录，然后分别在
11/07、11/08、11/09 打开时间记录页，核对柱子的星期标签、悬停说明、
标题日期范围和统计卡文案。窗口不显示在桌面，并输出截图留存。

运行：python tools/verify_week_labels.py
"""
from __future__ import annotations

import os
import sys
import tempfile
from datetime import date, datetime, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

DATA = Path(tempfile.mkdtemp(prefix="lifetrack_weekcheck_"))
os.environ["LIFETRACK_DATA_DIR"] = str(DATA)
os.environ["LIFETRACK_NO_TRAY"] = "1"

from PyQt5.QtCore import Qt  # noqa: E402
from PyQt5.QtWidgets import QApplication  # noqa: E402

from lifetrack import config  # noqa: E402
from lifetrack.services import Services  # noqa: E402
from lifetrack.ui import theme  # noqa: E402
from lifetrack.ui.main_window import MainWindow  # noqa: E402

# 截图写入临时目录，不污染源码仓库
OUT = Path(tempfile.gettempdir()) / "lifetrack_weekcheck_shots"
RESULTS: list[tuple[str, bool]] = []


def check(name: str, ok: bool, detail: str) -> None:
    RESULTS.append((name, ok))
    print(("PASS " if ok else "FAIL ") + name + " | " + detail)


def main() -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    services = Services.create(DATA / "lifetrack.db")
    services.time.save_entry(
        datetime(2026, 11, 7, 9, 0), datetime(2026, 11, 7, 18, 0), "验证用记录", None
    )

    app = QApplication(sys.argv)
    app.setStyle("Fusion")
    app.setStyleSheet(theme.qss())
    window = MainWindow(services)
    window.setAttribute(Qt.WA_DontShowOnScreen, True)
    window.resize(1360, 880)
    window.show()
    QApplication.processEvents()
    window.navigate("time")
    QApplication.processEvents()
    page = window.pages["time"]

    for day in (date(2026, 11, 7), date(2026, 11, 8), date(2026, 11, 9)):
        tag = day.isoformat()
        # 走真实日期导航控件，与用户点击的行为一致（顶部日期与页面同步）
        page.date_nav.set_date(day, emit=True)
        QApplication.processEvents()
        QApplication.processEvents()

        start = day - timedelta(days=6)
        values = page.week_chart._values
        labels = [label for label, _ in values]
        expected = [config.WEEKDAY_NAMES[(start + timedelta(days=i)).weekday()] for i in range(7)]
        check(f"{tag} 7 个标签按真实星期生成", labels == expected,
              f"实际={labels} 期望={expected}")

        bars = [(i, label, value) for i, (label, value) in enumerate(values) if value > 0]
        check(f"{tag} 11/07 的记录只出现一根柱子且标为周六",
              len(bars) == 1 and bars[0][1] == "周六" and bars[0][2] == 540,
              f"有值柱子={bars}")

        tips = page.week_chart._labels
        tip_ok = any("2026-11-07" in tip and "周六" in tip for tip in tips)
        check(f"{tag} 悬停说明含完整日期", tip_ok, f"tooltips={tips}")

        title = page.week_title.text()
        check(f"{tag} 标题标明窗口范围", f"{start.month}/{start.day}" in title and
              f"{day.month}/{day.day}" in title, f"标题='{title}'")

        sub = page.count_card.sub_label.text()
        check(f"{tag} 记录条数卡片文案指向明细", sub == "在下方「时间明细」中编辑",
              f"文案='{sub}'")

        window.grab().save(str(OUT / f"time_{tag}.png"))

    failed = [name for name, ok in RESULTS if not ok]
    print(f"\n汇总：{len(RESULTS) - len(failed)}/{len(RESULTS)} 通过；截图目录 {OUT}")
    app.quit()
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
