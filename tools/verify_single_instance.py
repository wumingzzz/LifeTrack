"""跨进程验证单实例：第一个进程占位，第二个进程必须只唤醒它后退出。

用法：
    python tools/verify_single_instance.py
"""
from __future__ import annotations

import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def run_child(data_dir: str) -> None:
    os.environ["LIFETRACK_DATA_DIR"] = data_dir
    os.environ["QT_QPA_PLATFORM"] = "offscreen"
    from PyQt5.QtCore import QTimer
    from PyQt5.QtWidgets import QApplication

    from lifetrack import config
    from lifetrack.single_instance import SingleInstance, instance_name

    app = QApplication([])
    guard = SingleInstance(instance_name(config.DB_PATH))
    if not guard.try_acquire():
        print("SECONDARY", flush=True)
        return
    flag = Path(data_dir) / "activated.flag"

    def _activated() -> None:
        flag.write_text("1", encoding="utf-8")
        print("ACTIVATED", flush=True)

    guard.start_listening(_activated)
    print("ACQUIRED", flush=True)
    QTimer.singleShot(4000, app.quit)
    app.exec_()
    guard.close()


def main() -> int:
    if "--child" in sys.argv:
        run_child(sys.argv[sys.argv.index("--child") + 1])
        return 0

    data_dir = tempfile.mkdtemp(prefix="lifetrack_single_")
    env = dict(os.environ)
    env["PYTHONPATH"] = str(ROOT)

    first = subprocess.Popen(
        [sys.executable, __file__, "--child", data_dir],
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        env=env,
        cwd=str(ROOT),
    )
    line = first.stdout.readline().strip()
    print(f"first: {line}")
    if line != "ACQUIRED":
        first.kill()
        return 1

    started = time.time()
    second = subprocess.run(
        [sys.executable, __file__, "--child", data_dir],
        capture_output=True,
        text=True,
        env=env,
        cwd=str(ROOT),
        timeout=20,
    )
    elapsed = (time.time() - started) * 1000
    second_out = (second.stdout or "").strip()
    print(f"second: {second_out} in {elapsed:.0f} ms")
    if second_out != "SECONDARY":
        first.kill()
        return 1

    flag = Path(data_dir) / "activated.flag"
    deadline = time.time() + 3
    while time.time() < deadline and not flag.exists():
        time.sleep(0.05)
    woke = flag.exists()
    print(f"first window wake signal: {woke}")
    first.terminate()
    try:
        first.wait(timeout=3)
    except subprocess.TimeoutExpired:
        first.kill()
    print("PASS" if woke and elapsed < 3000 else "FAIL")
    return 0 if woke and elapsed < 3000 else 1


if __name__ == "__main__":
    sys.exit(main())
