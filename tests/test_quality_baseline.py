"""quality_baseline.json 的硬约束（只用标准库 unittest，不依赖 pytest）。

1) 键必须是仓内相对路径——绝对路径会把本机用户名带进公开仓（privacy_gate P1 判红）。
2) 已提交基线不得与当前代码发生任何漂移：文件集合两边一致（新增/消失都算漂）、
   逐文件指标只降不升、debt_totals 的 violations/files/wide_except_handlers 严格相等。
3) 质量工具不在场时退 2 且不写盘（不许写出空基线冒充绿）。
质量工具已 vendored 进本仓 tools/quality_selfcheck.py，所以这些用例在任何 clone 上都跑，不 skip。
跑法：`make test` 或 `python3 -m unittest discover -s tests -v`
"""
from __future__ import annotations

import importlib.util
import json
import os
import subprocess
import sys
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
GEN = REPO / "tools" / "gen_quality_baseline.py"
BASE = REPO / "tools" / "quality_baseline.json"
VENDORED = REPO / "tools" / "quality_selfcheck.py"
SHARED = Path(os.environ.get("QUALITY_SELFCHECK") or VENDORED)


def load_gen():
    """按路径加载基线工具模块（只为测 drift_lines 这类纯函数，不触发写盘）。"""
    spec = importlib.util.spec_from_file_location("gen_quality_baseline_under_test", GEN)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"加载失败：{GEN}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class BaselineKeysCase(unittest.TestCase):
    def test_baseline_keys_are_repo_relative(self) -> None:
        body = json.loads(BASE.read_text(encoding="utf-8"))
        keys = sorted(body["files"])
        self.assertTrue(keys, "基线里一个文件都没有 = 根本没测")
        leaked = [k for k in keys if k.startswith(("/", "~")) or ".." in Path(k).parts]
        self.assertEqual(leaked, [], f"基线键必须是仓内相对路径，不许带本机前缀：{leaked}")
        self.assertEqual(body["debt_totals"]["files"], len(keys))
        self.assertEqual(body["roots"], ["tools", "src"])


class VendoredToolCase(unittest.TestCase):
    def test_vendored_tool_is_present(self) -> None:
        """工具在仓内：clone 即可跑，不靠本机目录。这是 B1 的关键约束。"""
        self.assertTrue(VENDORED.is_file(), f"vendored 工具缺失：{VENDORED}")


class BaselineDriftCase(unittest.TestCase):
    def test_no_drift_against_committed_baseline(self) -> None:
        r = subprocess.run([sys.executable, str(GEN), "--check"],
                           capture_output=True, text=True, cwd=str(REPO))
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)

    def test_deleted_baseline_file_raises_drift(self) -> None:
        """文件消失也要出声：基线里有、当前扫不到 → 一条 DRIFT（文件被删/改名/移出扫描根）。"""
        gen = load_gen()
        body = json.loads(BASE.read_text(encoding="utf-8"))
        base = json.loads(json.dumps(body))
        current = json.loads(json.dumps(body))
        victim = sorted(current["files"])[0]
        del current["files"][victim]
        lines = gen.drift_lines(current, base)
        self.assertTrue(any("当前扫不到" in ln and victim in ln for ln in lines), lines)

    def test_totals_mismatch_raises_drift_even_when_lower(self) -> None:
        """严格相等：总量下调(看似更好)也算漂移——口径变了必须重跑 make baseline 并说明。"""
        gen = load_gen()
        body = json.loads(BASE.read_text(encoding="utf-8"))
        base = json.loads(json.dumps(body))
        base["debt_totals"]["violations"] = body["debt_totals"]["violations"] + 1
        lines = gen.drift_lines(body, base)
        self.assertTrue(any("总量 violations" in ln for ln in lines), lines)

    def test_missing_totals_key_raises_drift(self) -> None:
        """删一条 debt_totals → --check 必须红（验收：删键即漂）。"""
        gen = load_gen()
        body = json.loads(BASE.read_text(encoding="utf-8"))
        base = json.loads(json.dumps(body))
        del base["debt_totals"]["wide_except_handlers"]
        lines = gen.drift_lines(body, base)
        self.assertTrue(any("总量 wide_except_handlers" in ln for ln in lines), lines)

    def test_missing_tool_exits_2_and_writes_nothing(self) -> None:
        """工具不可用 → 退出码 2，且不落盘（不写空基线冒充绿）。"""
        before = BASE.read_bytes()
        env = dict(os.environ)
        env["QUALITY_SELFCHECK"] = str(REPO / "tools" / "no_such_tool.py")
        r = subprocess.run([sys.executable, str(GEN), "--check"],
                           capture_output=True, text=True, cwd=str(REPO), env=env)
        self.assertEqual(r.returncode, 2, r.stdout + r.stderr)
        self.assertIn("质量工具不可用", r.stderr)
        self.assertEqual(BASE.read_bytes(), before)


if __name__ == "__main__":
    unittest.main()
