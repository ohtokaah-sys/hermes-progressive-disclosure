"""quality_baseline.json 的两条硬约束（只用标准库 unittest，不依赖 pytest）。

1) 键必须是仓内相对路径——绝对路径会把本机用户名带进公开仓（privacy_gate P1 判红）。
2) 已提交基线不得落后于当前代码（逐文件「只降不升」）。共享质量工具不在场时 skip：
   干净 runner / 别人的 clone 上没有那套本机工具，此时由 B5 的硬阈值兜底。
跑法：`make test` 或 `python3 -m unittest discover -s tests -v`
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
GEN = REPO / "tools" / "gen_quality_baseline.py"
BASE = REPO / "tools" / "quality_baseline.json"
SHARED = Path(os.environ.get("QUALITY_SELFCHECK")
              or Path.home() / "DSH_kaah" / "xq_monitor" / "xd_audit" / "quality_selfcheck.py")


class BaselineKeysCase(unittest.TestCase):
    def test_baseline_keys_are_repo_relative(self) -> None:
        body = json.loads(BASE.read_text(encoding="utf-8"))
        keys = sorted(body["files"])
        self.assertTrue(keys, "基线里一个文件都没有 = 根本没测")
        leaked = [k for k in keys if k.startswith(("/", "~")) or ".." in Path(k).parts]
        self.assertEqual(leaked, [], f"基线键必须是仓内相对路径，不许带本机前缀：{leaked}")
        self.assertEqual(body["debt_totals"]["files"], len(keys))
        self.assertEqual(body["roots"], ["tools", "src"])


@unittest.skipUnless(SHARED.is_file(), f"共享质量工具不在场（{SHARED.name}），本机才有逐文件比对")
class BaselineDriftCase(unittest.TestCase):
    def test_no_drift_against_committed_baseline(self) -> None:
        r = subprocess.run([sys.executable, str(GEN), "--check"],
                           capture_output=True, text=True, cwd=str(REPO))
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)


if __name__ == "__main__":
    unittest.main()
