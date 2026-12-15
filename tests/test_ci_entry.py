"""`tools/ci_entry.py` 的实测（不是看代码猜）：机读与文本同源、注入失败两模式同时红、未知步名 exit 2。

本组用例只跑**单步**（`--only …`）。整跑会把本文件自己再跑一遍（unittest 就在 ci 链里），
那是递归，不是验证；单步已足够覆盖入口的输出层与退出码语义。
"""
import json
import os
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ENTRY = ROOT / "tools" / "ci_entry.py"
PY = sys.executable
SUMMARY_TAG = "SUMMARY pass="


def run_entry(*args: str, env: dict | None = None):
    """跑入口本体，返回 (rc, stdout, stderr)。env 用来注入失败，不落任何文件。"""
    merged = dict(os.environ)
    if env:
        merged.update(env)
    proc = subprocess.run([PY, str(ENTRY), *args], cwd=str(ROOT), capture_output=True,
                          text=True, encoding="utf-8", errors="replace",
                          env=merged, timeout=600)
    return proc.returncode, proc.stdout, proc.stderr


def last_line(text: str) -> str:
    """末行（跳过空行）——摘要行的位置契约就是「末行」。"""
    rows = [ln for ln in text.splitlines() if ln.strip()]
    return rows[-1] if rows else ""


def summary_counts(text: str) -> dict | None:
    """从 `SUMMARY pass=… fail=… skip=… of N checks` 那行抠出三个计数；不是摘要行就返回 None。"""
    line = last_line(text)
    if not line.startswith(SUMMARY_TAG):
        return None
    pairs = dict(tok.split("=", 1) for tok in line.split() if "=" in tok)
    return {key: int(pairs[key]) for key in ("pass", "fail", "skip") if key in pairs}


class EntryPointTest(unittest.TestCase):
    def test_json_stdout_parses_and_matches_text_summary(self) -> None:
        rc_text, out_text, _ = run_entry("--only", "citations")
        rc_json, out_json, err_json = run_entry("--json", "--only", "citations")
        blob = json.loads(out_json)  # stdout 必须是纯 JSON，不能被摘要行污染
        self.assertEqual((rc_text, rc_json), (0, 0))
        self.assertEqual(sorted(blob), ["checks", "partial", "rc", "summary"])
        self.assertEqual(blob["summary"], {"pass": 1, "fail": 0, "skip": 3, "total": 4})
        self.assertEqual(blob["checks"][0]["name"], "citations")
        self.assertEqual(blob["checks"][0]["status"], "pass")  # 迭代9：status 只许小写
        self.assertIs(blob["partial"], True)  # --only ⇒ 有没跑的步 ⇒ partial:true
        text_counts = summary_counts(out_text)
        self.assertIsNotNone(text_counts, "文本模式末行必须是摘要行")
        for key in ("pass", "fail", "skip"):
            self.assertEqual(text_counts[key], blob["summary"][key])
        self.assertEqual(err_json, "", "迭代11：--json 成功路径 stderr 必须 0 字节（人话不打）")
        self.assertEqual(blob["rc"], rc_json)

    def test_injected_failure_turns_both_modes_red(self) -> None:
        broken = {"QUALITY_SELFCHECK": os.path.join(ROOT, "tools", "no-such-tool.py")}
        rc_text, out_text, _ = run_entry("--only", "baseline-check", env=broken)
        rc_json, out_json, _ = run_entry("--json", "--only", "baseline-check", env=broken)
        self.assertNotEqual(rc_text, 0, "注入了不可用的质量工具，文本模式必须红")
        text_counts = summary_counts(out_text)
        self.assertIsNotNone(text_counts, "文本模式末行必须是摘要行")
        assert text_counts is not None
        self.assertGreater(text_counts["fail"], 0)
        blob = json.loads(out_json)
        self.assertNotEqual(blob["rc"], 0, "--json 的 rc 必须非 0")
        self.assertGreater(blob["summary"]["fail"], 0)
        self.assertEqual(blob["rc"], rc_json)

    def test_unknown_step_name_exits_2(self) -> None:
        rc, out, err = run_entry("--only", "no-such-step")
        self.assertEqual(rc, 2)
        self.assertIn("未知步名", err, "迭代11：错误一律走 stderr，stdout 留空")
        self.assertEqual(out, "")

    def test_list_names_the_four_ci_steps(self) -> None:
        rc, out, _ = run_entry("--list")
        self.assertEqual(rc, 0)
        lines = [ln for ln in out.splitlines() if ln.strip()]
        self.assertEqual(lines, ["citations", "release-files", "test", "baseline-check"])
        for name in lines:  # 迭代11：一行一个步名、无装饰（步名即 --only 的参数）
            self.assertRegex(name, r"^[a-z0-9_-]+$")
        rc_help, help_out, _ = run_entry("--help")
        self.assertEqual(rc_help, 0)
        for step_args in ("check_citations.py", "check_release_files.py", "unittest", "gen_quality_baseline.py"):
            self.assertIn(step_args, help_out, "步 → 命令 的对照表必须在 --help 里")
        self.assertIn("--only " + ",".join(lines), help_out)


if __name__ == "__main__":
    unittest.main()
