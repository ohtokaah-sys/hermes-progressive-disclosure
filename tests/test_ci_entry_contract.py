"""迭代9 输出契约的实测：`--json` 的 status 取值封闭（只允许小写 pass/fail/skip）、
`--only` 没选的步记 skip 且 JSON 带 `"partial": true`、rc 只由 fail 决定。

三条契约各配一条**变异用例**：在临时目录的仓副本里改掉源码的一行
（`"pass"`→`"PASS"` / skip 记成 pass / partial 写死 False），断言契约检查能把这三种变异都判红。
变异只在副本上做，本仓工作树不动；锚点找不到（有人重写了那几行）就用例本身红，不静默放过。

本组只跑 `--only …` 单步/两步：整跑会把本文件自己再跑一遍（unittest 就在 ci 链里），那是递归不是验证。
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ENTRY = ROOT / "tools" / "ci_entry.py"
PY = sys.executable
SUMMARY_TAG = "SUMMARY pass="
LEGAL_STATUS = {"pass", "fail", "skip"}
STEPS = ["citations", "release-files", "test", "baseline-check"]
COPY_IGNORE = shutil.ignore_patterns(".git", "__pycache__", ".pytest_cache", "*.pyc")


def run_entry(entry: Path = ENTRY, args: tuple = (), env: dict | None = None):
    """跑入口（可指定副本路径），返回 (rc, stdout, stderr)。cwd 取该入口所在仓的根。"""
    merged = dict(os.environ, **(env or {}))
    repo_root = Path(entry).resolve().parents[1]
    proc = subprocess.run([PY, str(entry), *args], cwd=str(repo_root), capture_output=True,
                          text=True, encoding="utf-8", errors="replace",
                          env=merged, timeout=600)
    return proc.returncode, proc.stdout, proc.stderr


def last_line(text: str) -> str:
    rows = [ln for ln in text.splitlines() if ln.strip()]
    return rows[-1] if rows else ""


def contract_violations(rc: int, out: str, err: str, only: str = "citations") -> list[str]:
    """把迭代9 的 JSON 契约写成检查表；返回违规明细（空列表 = 合规）。"""
    bad: list[str] = []
    try:
        blob = json.loads(out)
    except json.JSONDecodeError:
        return [f"stdout 不是单个 JSON 对象：{out[:120]!r}"]
    if not isinstance(blob, dict):
        return [f"stdout JSON 根节点不是对象：{type(blob).__name__}"]
    for key in ("checks", "summary", "rc", "partial"):
        if key not in blob:
            bad.append(f"JSON 缺少键 {key}")
    checks = blob.get("checks") or []
    statuses = {row.get("status") for row in checks}
    extra = statuses - LEGAL_STATUS
    if extra:
        bad.append(f"非法 status 取值 {sorted(extra)}（只允许小写 pass/fail/skip）")
    by_name = {row.get("name"): row for row in checks}
    if sorted(by_name) != sorted(STEPS):
        bad.append(f"checks 没按四步齐全报账：{sorted(by_name)}")
    unselected = [name for name in STEPS if name not in set(only.split(","))]
    for name in unselected:
        got = (by_name.get(name) or {}).get("status")
        if got != "skip":
            bad.append(f"--only 没选的 {name} 记成 {got!r}，契约要求 skip（没跑就不许记 pass）")
    counts = {"pass": 0, "fail": 0, "skip": 0}
    for row in checks:
        if row.get("status") in counts:
            counts[row["status"]] += 1
    if counts["skip"] and blob.get("partial") is not True:
        bad.append(f"有 {counts['skip']} 条 skip，JSON 却没有 \"partial\": true")
    if blob.get("partial") is True and not counts["skip"]:
        bad.append("partial 是 true 却一条 skip 都没有（partial 与 skip 不一致）")
    summary = blob.get("summary") or {}
    want = {"pass": counts["pass"], "fail": counts["fail"], "skip": counts["skip"],
            "total": len(checks)}
    for key, value in want.items():
        if summary.get(key) != value:
            bad.append(f"summary.{key}={summary.get(key)!r} 与 checks 实测 {value} 不一致")
    want_rc = 1 if counts["fail"] else 0
    if blob.get("rc") != want_rc:
        bad.append(f"rc={blob.get('rc')!r}，契约是「只由 fail 决定」={want_rc}（skip 不许导致非 0）")
    if rc != blob.get("rc"):
        bad.append(f"进程退出码 {rc} 与 JSON rc {blob.get('rc')!r} 不一致")
    if err.strip():
        bad.append("--json 成功路径 stderr 必须 0 字节（迭代11：stderr 只留错误），实测 "
                   f"{len(err)} 字节：{last_line(err)!r}")
    if SUMMARY_TAG in out:
        bad.append("摘要行漏进了 stdout（--json 时 stdout 只许一个 JSON 对象）")
    return bad


def summary_counts(text: str) -> dict:
    """从 `SUMMARY pass=… fail=… skip=… of N checks` 抠出计数（含 of 后面的 N）。"""
    line = last_line(text)
    if not line.startswith(SUMMARY_TAG):
        return {}
    pairs = dict(tok.split("=", 1) for tok in line.split() if "=" in tok)
    out = {key: int(pairs[key]) for key in ("pass", "fail", "skip") if key in pairs}
    parts = line.split()
    if "of" in parts:
        out["total"] = int(parts[parts.index("of") + 1])
    return out


class ContractCase(unittest.TestCase):
    """不加变异，直接对入口本体验契约。"""

    def test_only_marks_unselected_skip_and_declares_partial(self) -> None:
        rc, out, err = run_entry(args=("--json", "--only", "citations"))
        self.assertEqual(contract_violations(rc, out, err), [])
        blob = json.loads(out)
        self.assertEqual(blob["checks"][0]["status"], "pass")
        self.assertIs(blob["partial"], True)
        self.assertEqual(rc, 0, "只有 skip 没有 fail 时 rc 必须是 0")
        self.assertEqual(blob["summary"]["skip"], 3)

    def test_text_mode_counts_match_json(self) -> None:
        rc_text, out_text, _ = run_entry(args=("--only", "citations"))
        rc_json, out_json, _ = run_entry(args=("--json", "--only", "citations"))
        self.assertEqual((rc_text, rc_json), (0, 0))
        text_counts = summary_counts(out_text)
        self.assertTrue(text_counts, "文本模式末行必须是 SUMMARY 摘要行")
        blob = json.loads(out_json)
        for key in ("pass", "fail", "skip", "total"):
            self.assertEqual(text_counts[key], blob["summary"][key], f"{key} 两个模式不一致")

    def test_red_step_keeps_rc_1_and_still_partial(self) -> None:
        broken = {"QUALITY_SELFCHECK": str(ROOT / "tools" / "no-such-tool.py")}
        rc, out, err = run_entry(args=("--json", "--only", "baseline-check"), env=broken)
        self.assertEqual(rc, 1, "注入了不可用的质量工具，必须红")
        self.assertEqual(contract_violations(rc, out, err, only="baseline-check"), [])
        blob = json.loads(out)
        self.assertEqual(blob["summary"]["fail"], 1)
        self.assertIs(blob["partial"], True)

    def test_unknown_step_name_exits_2_without_polluting_stdout(self) -> None:
        rc, out, err = run_entry(args=("--json", "--only", "no-such-step"))
        self.assertEqual(rc, 2)
        self.assertIn("未知步名", err, "报错必须走 stderr，stdout 只留 JSON")
        self.assertEqual(out.strip(), "", "--json 模式 stdout 不许出现人话")


class MutationCase(unittest.TestCase):
    """三种变异：改副本源码的一行，断言契约检查把它们都判红（本仓工作树不动）。"""

    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory(prefix="ci_entry_mut_")
        self.addCleanup(tmp.cleanup)
        self.repo = Path(tmp.name) / "repo"
        shutil.copytree(ROOT, self.repo, ignore=COPY_IGNORE)
        self.entry = self.repo / "tools" / "ci_entry.py"

    def mutate_once(self, old: str, new: str) -> None:
        """把 old 换成 new；锚点必须**恰好出现一次**，否则用例直接红（不许静默变异失败）。"""
        text = self.entry.read_text(encoding="utf-8")
        hits = text.count(old)
        self.assertEqual(hits, 1, f"变异锚点必须恰好出现一次，实测 {hits} 次：{old!r}")
        self.entry.write_text(text.replace(old, new), encoding="utf-8")

    def baseline_violations(self) -> list[str]:
        """对照组：同一份副本、未变异时契约必须零违规（证明红/绿是变异带来的）。"""
        rc, out, err = run_entry(self.entry, ("--json", "--only", "citations"))
        return contract_violations(rc, out, err)

    def test_mutation_uppercase_status_is_rejected(self) -> None:
        self.assertEqual(self.baseline_violations(), [], "未变异的副本本该零违规")
        self.mutate_once('    status = PASS if proc.returncode == 0 else FAIL',
                         '    status = "PASS" if proc.returncode == 0 else FAIL')
        rc, out, err = run_entry(self.entry, ("--json", "--only", "citations"))
        self.assertNotEqual(rc, 0, '把 "pass" 改成正统大写 "PASS" 之后进程必须非 0')
        self.assertIn("非法 status", err, "stderr 必须明确报「非法 status」")
        self.assertTrue(contract_violations(rc, out, err),
                        "大写 status 不许被契约检查放过")

    def test_mutation_skip_recorded_as_pass_is_caught(self) -> None:
        self.assertEqual(self.baseline_violations(), [], "未变异的副本本该零违规")
        self.mutate_once('    return {"name": name, "status": SKIP, "detail": "未跑（--only 未包含）"}',
                         '    return {"name": name, "status": PASS, "detail": "未跑（--only 未包含）"}')
        rc, out, err = run_entry(self.entry, ("--json", "--only", "citations"))
        violations = contract_violations(rc, out, err)
        self.assertTrue(violations, "把没跑的步记成 pass（假绿）必须被契约检查判红")

    def test_mutation_missing_partial_is_caught(self) -> None:
        self.assertEqual(self.baseline_violations(), [], "未变异的副本本该零违规")
        self.mutate_once('        blob = {"checks": results, "summary": summary, "rc": rc, "partial": partial}',
                         '        blob = {"checks": results, "summary": summary, "rc": rc, "partial": False}')
        rc, out, err = run_entry(self.entry, ("--json", "--only", "citations"))
        violations = contract_violations(rc, out, err)
        self.assertTrue(violations, "有 skip 却把 partial 写死 False 必须被契约检查判红")


if __name__ == "__main__":
    unittest.main()
