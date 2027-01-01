**English** | [简体中文](README.zh-CN.md)

# LifeTrack

[![CI](https://github.com/wumingzzz/LifeTrack/actions/workflows/ci.yml/badge.svg)](https://github.com/wumingzzz/LifeTrack/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)

A **local-first, fully offline** personal life tracker for Windows: time tracking, expenses, schedules, diary, memorable moments, habits, and bill import — all organized around a single date and analyzed in one place.

> **Windows 10/11 · Python 3.11 · PyQt5 · SQLite · Zero network requests**
>
> Current version **1.7.0** · See [CHANGELOG.md](CHANGELOG.md)

> **UI languages**: **English** and **简体中文** are both built in. Switch anytime in **Settings → Appearance → Interface language** and click **Restart now** to apply.

![Daily Overview (English UI)](docs/screenshots/en_dashboard.png)

<sub>Chinese UI screenshot: <img src="docs/screenshots/dashboard.png" width="640"/></sub>

---

## Features

| Module | Capabilities |
|---|---|
| Daily Overview | Current date & weekday, running timer, time breakdown by category, daily & monthly spending, schedule completion (planned vs. actual), habit progress, diary entry point, quick add |
| Time Tracking | Manual entries + timer (start / pause / resume / stop / discard); **one-click activity templates**; 24-hour timeline distinguishing **planned vs. actual**; link entries to schedule items; auto-split across midnight; overlap prevention; auto-pause on close; >24h durations split per day without losing time |
| Expense Tracking | Quick entry; integer **cents (fen)** storage; custom categories; daily/monthly totals & 6-month trend; category breakdown; monthly budget & remaining balance; **year-to-date total, monthly average & YoY comparison**; filter by month, category, note; edit/delete |
| Bill Import | Batch import CSV (and XLSX with optional `openpyxl`) from WeChat, Alipay, and bank statements: auto-detect encoding & header, skip income/refunds/closed orders, deduplicate by transaction ID, flag possible duplicates, suggest categories |
| Schedule & Calendar | Month / week / day views; all-day events; pending / completed / cancelled states; daily / weekly / monthly recurrence; single-occurrence cancellation; calendar markers for schedules, diary, and habits; **start timer directly from a schedule item** |
| Plan vs. Actual | Shows planned duration, actual duration, completion ratio, and start/end deviation per timed event; aggregated in day view and weekly/monthly stats; planned time is never counted as actual work |
| Diary | One entry per date; mood tag; 900 ms debounced auto-save + `Ctrl+S`; clear saved/unsaved/failed status; **month calendar marks only dates with actual diary content**; history list; keyword search |
| Moments | One highlight per special day: multiple photos/videos + thoughts + mood + title; captions per media item; drag-and-drop files; links back and forth to that day's diary; media stored in `data/media` (removed items move to `_removed` for recovery) |
| Habits | Custom icons/colors; daily check-ins (including backfilling past dates); total days, current streak, longest streak, 30-day completion rate; **14-week (98-cell) heatmap**; pause without losing history |
| Statistics | **This week / this month / this year / last 30 days** + previous-period comparisons; year view aggregates daily charts into monthly bars; time allocation, spending breakdown, trends, habit completion, schedule execution rate, **plan vs. actual ratio**, and auto-generated summary sentences from real data |
| Global Search | `Ctrl+K` across time, expenses, schedules, diary, and habits; grouped results, keyboard navigation, jump to exact page & date; works as a command palette when query is empty; **create directly from your search keyword** when nothing matches |
| Trash & Undo | Deleted items go to trash with 12-second undo (`Ctrl+Shift+Z`); single-item restore or permanent delete; 30-day auto-purge; habits are restored together with their check-in history |
| Interface Language | Built-in **English** and **Simplified Chinese** UI; switch in **Settings → Appearance → Interface language** (restart or one-click "Restart now"); built-in categories display localized labels while stored data stays unchanged |
| Interface Theme | Built-in **Classic Navy** (default, the original look) and **Light** themes; switch in **Settings → Appearance → Interface theme** (restart or one-click "Restart now") |
| Desktop Integration | Single-instance launch (second launch wakes existing window); remembers window size/position/last page; optional auto-start minimized to tray; schedule reminders with configurable lead time; sleep-resume handling |

More screenshots are in [`docs/screenshots/`](docs/screenshots/).

---

## Quick Start

### Option 1: Download the portable build (recommended)

1. Download `LifeTrack-v1.7.0-win64.zip` from the [Releases page](https://github.com/wumingzzz/LifeTrack/releases/tag/v1.7.0).
2. Extract the folder anywhere (a non-system drive is recommended).
3. Run `LifeTrack\LifeTrack.exe` — no Python installation needed.

> **First launch**: Windows SmartScreen may warn because the binary is not commercially code-signed. Click **More info → Run anyway**.
>
> **No tray icon?** Some antivirus software (e.g., Lenovo PC Manager, Huorong) blocks unregistered tray icons from unsigned executables. All core features still work; allow `LifeTrack.exe` in your antivirus behavior protection if you need the tray icon.

### Option 2: Run from source

```bash
conda create -n lifetrack python=3.11 -y
conda activate lifetrack
pip install -r requirements.txt
python run.py
```

Verified on Windows 11 + Python 3.11.18 + PyQt5 5.15.11.

For `.xlsx` bill files, install the optional dependency (not needed for CSV imports):

```bash
pip install -r requirements-optional.txt
```

### Try with demo data (safe, uses fake records)

```bash
python tools/demo_seed.py
LIFETRACK_DATA_DIR=demo_data python run.py
```

---

## Data Storage & Portability

LifeTrack runs in **portable mode**: all data lives in a `data\` folder inside the app directory (the extracted build folder, or the project root when running from source).

| Data | Path |
|---|---|
| SQLite database | `data\lifetrack.db` |
| Automatic backups | `data\backups\` |
| CSV exports | `data\exports\` |
| Photos & videos (Moments) | `data\media\YYYY\MM\` |

- On first launch, legacy data from `%APPDATA%\LifeTrack` is copied (not moved) to the new folder.
- Set the environment variable `LIFETRACK_DATA_DIR` to use a custom data directory.
- SQLite runs in **WAL mode**: do not copy a live `lifetrack.db` while the app is open, and do not put a running data folder inside a real-time cloud sync folder. Use **Settings → Backup now**, or close the app and copy the entire `data\` folder.
- Automatic backups run every 24 hours at startup (keeps the last 20). **Note: `.db` backups contain database rows only, not photos/videos** — copy the whole `data\` folder for full backups.

---

## Keyboard Shortcuts

All shortcuts work when the main window is focused:

| Shortcut | Action |
|---|---|
| `Ctrl+1` … `Ctrl+9` | Switch to Overview / Time / Expenses / Calendar / Diary / Moments / Habits / Statistics / Settings |
| `Ctrl+Shift+A` | Quick add (expense / time / schedule) |
| `Ctrl+K` | Global search / command palette |
| `Ctrl+Shift+Z` | Undo last deletion |
| `Ctrl+Shift+Backspace` | Open trash |
| `Ctrl+T` | Sync all pages to today |
| `Alt+←` / `Alt+→` | Back / forward in page navigation history |
| `Ctrl+S` | Save immediately (Diary / Moments) |
| `Tab` / `Shift+Tab` (in command palette) | Move between actions, templates, and search result groups |

**Cross-page sync**: navigating to a date on one page keeps that date across other pages (can be disabled in Settings). Clickable metric cards and charts drill down with date/category context.

---

## Reliability, Privacy & Security

- **Money as integers**: stored as integer fen (`amount_fen INTEGER`) and parsed with `Decimal`, avoiding floating-point errors.
- **Time integrity**: full `YYYY-MM-DD HH:MM` timestamps; cross-midnight records are split at natural-day boundaries; entries >24h are split into multiple daily records so **no time is silently dropped**; overlap checks with concrete conflict hints.
- **Timers**: state persisted in SQLite (`timer_state` table), auto-paused on exit, overlaps trimmed on stop, write + clear in one transaction.
- **Recurring schedules**: expanded at query time (not batch-written), so changing a rule never corrupts past completion states (`schedule_status` per occurrence date).
- **Migrations**: append-only `MIGRATIONS` with per-version transactions, rollback on failure, automatic `pre_migrate_v*` backups before upgrading.
- **Backup & restore safety**: uses SQLite Online Backup API; creates a safety backup before restoring; restores via temp file + atomic replace; validates integrity, schema version, tables, dates/times, amounts, colors, and rejects files containing triggers.
- **Input & rendering safety**: parameterized SQL everywhere; user text rendered with `Qt.PlainText` (never HTML); CSV exports sanitize leading `= + - @` to prevent spreadsheet formula injection.
- **Privacy**: zero network requests, no telemetry, no account. Database and backups are **unencrypted local SQLite** protected by your Windows account — enable BitLocker on shared devices. See [SECURITY.md](SECURITY.md) and section 6 of [docs/SYNC_DESIGN.md](docs/SYNC_DESIGN.md).

---

## Project Structure

```
LifeTrack/
├─ run.py                     Entry point
├─ lifetrack/
│  ├─ app.py                  QApplication / HiDPI / font smoothing / DB init
│  ├─ config.py               Version, data paths, mood definitions
│  ├─ db.py                   Connection, migrations, backup/restore validation
│  ├─ models.py               Dataclasses
│  ├─ utils.py                Date, currency (fen), duration helpers
│  ├─ repo/                   Data access (categories/time/expenses/schedules/diary/habits/...)
│  ├─ services/               Business logic (validation, stats, timers, backup, reminders, bills)
│  └─ ui/
│     ├─ theme.py             Color tokens & global QSS
│     ├─ icons.py             Custom vector icons (cached)
│     ├─ charts.py            Custom-painted donut/bar/timeline/heatmap charts
│     ├─ main_window.py       Sidebar navigation + page stack + shortcuts + tray
│     ├─ pages/               9 main pages
│     └─ dialogs/             Entry/schedule/habit/bill-import/quick-add/command-palette dialogs
├─ tests/                     261 unit & stability tests
├─ tools/                     Demo seed, UI acceptance (99 checks), perf test, week scenario
├─ docs/                      Design notes, performance baseline, screenshots
└─ LifeTrack.spec             PyInstaller configuration
```

**Why custom-painted charts instead of Matplotlib?** Donut, bar, timeline, and heatmap charts are drawn with `QPainter`: zero extra dependencies, smaller installer, crisp on high-DPI screens, theme-aware, and interactive.

---

## Development & Testing

```bash
# 261 unit tests (use this runner so package discovery doesn't skip modules)
python tools/run_tests.py
python tools/run_tests.py -k diary

# 99 UI acceptance checks (real Qt widgets; add QT_QPA_PLATFORM=offscreen on headless setups)
python tools/ui_acceptance.py

# English UI acceptance (5 checks)
python tools/verify_english_ui.py

# One-week scenario consistency & performance benchmarks
python tools/scenario_week.py
python tools/perf_test.py
```

CI on Windows automatically runs both unit tests and offscreen UI acceptance on every push and PR. See [CONTRIBUTING.md](CONTRIBUTING.md).

---

## Packaging

```bat
build_exe.bat
```

By default this activates a conda environment named `lifetrack`. To use a different environment name:

```bat
set LIFETRACK_CONDA_ENV=myenv
build_exe.bat
```

Manual build & smoke test:

```bat
pip install -r requirements.txt -r requirements-dev.txt
pyinstaller --noconfirm --clean LifeTrack.spec
dist\LifeTrack\LifeTrack.exe --smoke-test
```

---

## Known Limitations

1. **Reminders require the app to be running** (window open or minimized to tray). Exiting completely stops reminders. Enable auto-start to keep reminders active after login.
2. **Single-user, single-device**: no cloud sync (sync design proposal in [docs/SYNC_DESIGN.md](docs/SYNC_DESIGN.md)).
3. **Diary is text + mood only**; store photos/videos in the **Moments** page.
4. **Light theme only** (no dark mode yet).
5. **Unencrypted SQLite** on disk; rely on Windows account permissions or BitLocker.
6. **Windows only** (10/11).

---

## Contributing & License

- **License**: [MIT](LICENSE) — free to use, modify, and redistribute with attribution.
- **Contributing**: see [CONTRIBUTING.md](CONTRIBUTING.md) for architecture rules, test commands, and commit conventions.
- **Security reports**: see [SECURITY.md](SECURITY.md).
- **Privacy rule**: never upload personal databases, backups, or real bills to issues/PRs. Use `tools/demo_seed.py` for reproductions.
