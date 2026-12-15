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
import tempfile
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

    def test_extra_file_level_key_raises_drift(self) -> None:
        """当前测量多出基线没有的文件级指标键 → 判漂（复核实测：塞 max_nesting_depth 曾 drift=0）。"""
        gen = load_gen()
        body = json.loads(BASE.read_text(encoding="utf-8"))
        base = json.loads(json.dumps(body))
        current = json.loads(json.dumps(body))
        victim = sorted(current["files"])[0]
        current["files"][victim]["max_nesting_depth"] = 99
        lines = gen.drift_lines(current, base)
        self.assertTrue(any("基线里没有指标键 [max_nesting_depth]" in ln for ln in lines), lines)

    def test_extra_func_level_key_raises_drift(self) -> None:
        """函数级同理：当前测量多出新键（基线没有）也必须红。"""
        gen = load_gen()
        body = json.loads(BASE.read_text(encoding="utf-8"))
        base = json.loads(json.dumps(body))
        current = json.loads(json.dumps(body))
        victim = sorted(current["files"])[0]
        fname = sorted(current["files"][victim]["funcs"])[0]
        current["files"][victim]["funcs"][fname]["params"] = 7
        lines = gen.drift_lines(current, base)
        self.assertTrue(any("基线里没有指标键 [params]" in ln for ln in lines), lines)

    def test_baseline_only_key_raises_drift(self) -> None:
        """反方向：基线里有、当前测量不出的键，也是口径变了 → 红。"""
        gen = load_gen()
        body = json.loads(BASE.read_text(encoding="utf-8"))
        base = json.loads(json.dumps(body))
        victim = sorted(base["files"])[0]
        base["files"][victim]["halstead"] = 100
        lines = gen.drift_lines(body, base)
        self.assertTrue(any("基线有指标键 [halstead]" in ln for ln in lines), lines)

    def test_schema_change_raises_drift(self) -> None:
        """schema 字符串变了（基线格式升级）也要红，不能悄悄按新格式读旧基线。"""
        gen = load_gen()
        body = json.loads(BASE.read_text(encoding="utf-8"))
        base = json.loads(json.dumps(body))
        base["schema"] = "quality_selfcheck/baseline-relative-v0"
        lines = gen.drift_lines(body, base)
        self.assertTrue(any("DRIFT schema" in ln for ln in lines), lines)

    def test_new_metric_key_in_live_tool_is_red_end_to_end(self) -> None:
        """端到端：真实跑 --check，用一个往测量结果里多塞新键的桩工具，必须 RC=1。

        这条盖住的是「键集合两边都变了/一边多一个」时逐键 `!=` 摸不到的那层——
        复核实测：桩注入 max_nesting_depth/params 时 --check 仍 drift=0（假绿）。
        """
        with tempfile.TemporaryDirectory() as tmp:
            stub = Path(tmp) / "stub_tool.py"
            stub.write_text(
                "import importlib.util\n"
                f"spec = importlib.util.spec_from_file_location('vendored', r'{VENDORED}')\n"
                "m = importlib.util.module_from_spec(spec)\n"
                "spec.loader.exec_module(m)\n"
                "_scan = m.scan\n"
                "def scan(roots, excludes):\n"
                "    cur = _scan(roots, excludes)\n"
                "    for data in cur['files'].values():\n"
                "        data['max_nesting_depth'] = 99\n"
                "    return cur\n"
                "load_thresholds = m.load_thresholds\n"
                "DEFAULT_THRESHOLDS = m.DEFAULT_THRESHOLDS\n"
                "DEFAULT_EXCLUDES = m.DEFAULT_EXCLUDES\n"
                "total_violations = m.total_violations\n"
                "new_debt = m.new_debt\n"
                "LIMITS = m.LIMITS\n"
                "MAX_FILE_LINES = 600\n"
                "THRESHOLDS_SHA256 = ''\n",
                encoding="utf-8")
            env = dict(os.environ)
            env["QUALITY_SELFCHECK"] = str(stub)
            r = subprocess.run([sys.executable, str(GEN), "--check"],
                               capture_output=True, text=True, cwd=str(REPO), env=env)
            self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
            self.assertIn("基线里没有指标键 [max_nesting_depth]", r.stdout)

    def test_file_lines_change_raises_drift(self) -> None:
        """行数变了必须红：这条钉住 drift_file 的 file_lines 分支。

        复现过的洞：把该分支改成 `if False:` 之后，给 tools/check_citations.py 多加一行，
        `make ci` 仍然 RC=0——整条分支没有任何用例覆盖（file_lines 也不在 FILE_KEYS 里）。
        """
        gen = load_gen()
        body = json.loads(BASE.read_text(encoding="utf-8"))
        base = json.loads(json.dumps(body))
        current = json.loads(json.dumps(body))
        victim = sorted(current["files"])[0]
        was = current["files"][victim]["file_lines"]
        current["files"][victim]["file_lines"] = was + 1
        lines = gen.drift_lines(current, base)
        hit = [ln for ln in lines if victim in ln and "file_lines" in ln]
        self.assertTrue(hit, lines)
        self.assertIn(f"file_lines {was}->{was + 1}", hit[0])

    def test_file_lines_drift_is_red_end_to_end(self) -> None:
        """端到端：桩工具把每个文件的行数 +1，--check 必须 RC=1（不只靠纯函数一条腿）。"""
        with tempfile.TemporaryDirectory() as tmp:
            stub = Path(tmp) / "stub_tool_lines.py"
            stub.write_text(
                "import importlib.util\n"
                f"spec = importlib.util.spec_from_file_location('vendored', r'{VENDORED}')\n"
                "m = importlib.util.module_from_spec(spec)\n"
                "spec.loader.exec_module(m)\n"
                "_scan = m.scan\n"
                "def scan(roots, excludes):\n"
                "    cur = _scan(roots, excludes)\n"
                "    for data in cur['files'].values():\n"
                "        data['file_lines'] = data['file_lines'] + 1\n"
                "    return cur\n"
                "load_thresholds = m.load_thresholds\n"
                "DEFAULT_THRESHOLDS = m.DEFAULT_THRESHOLDS\n"
                "DEFAULT_EXCLUDES = m.DEFAULT_EXCLUDES\n"
                "total_violations = m.total_violations\n"
                "new_debt = m.new_debt\n"
                "LIMITS = m.LIMITS\n"
                "MAX_FILE_LINES = 600\n"
                "THRESHOLDS_SHA256 = ''\n",
                encoding="utf-8")
            env = dict(os.environ)
            env["QUALITY_SELFCHECK"] = str(stub)
            r = subprocess.run([sys.executable, str(GEN), "--check"],
                               capture_output=True, text=True, cwd=str(REPO), env=env)
            self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
            self.assertIn("DRIFT", r.stdout)
            self.assertIn("file_lines", r.stdout)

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
