"""统一测试入口：固定 top-level 目录，避免相对导入被静默跳过。

直接 `python -m unittest discover -s tests` 会因为缺少顶层目录（`.`）而漏跑
依赖 `from tests.base import ...` 的模块，导致测试数从应有的 ~145 掉到 90。

用法：
    python tools/run_tests.py            # 跑全部单测
    python tools/run_tests.py -v         # 详细输出
    python tools/run_tests.py -k diary   # 只跑名称含 diary 的用例
"""
from __future__ import annotations

import argparse
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def main() -> int:
    parser = argparse.ArgumentParser(description="LifeTrack 单元测试入口")
    parser.add_argument("-v", "--verbose", action="store_true", help="详细输出")
    parser.add_argument("-k", "--keyword", default="", help="按名称过滤用例（子串）")
    args = parser.parse_args()

    sys.path.insert(0, str(ROOT))
    loader = unittest.TestLoader()
    suite = loader.discover(start_dir=str(ROOT / "tests"), top_level_dir=str(ROOT))
    if args.keyword:
        filtered = unittest.TestSuite()
        for group in suite:
            filtered.addTests(
                [test for test in group if args.keyword in str(test)]
            )
        suite = filtered

    verbosity = 2 if args.verbose else 1
    result = unittest.TextTestRunner(verbosity=verbosity).run(suite)
    return 0 if result.wasSuccessful() else 1


if __name__ == "__main__":
    raise SystemExit(main())
