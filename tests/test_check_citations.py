"""check_citations.py 的行为锁（只用标准库 unittest，不依赖 pytest）。

纪律：每个用例的「仓」都在临时目录现造，不读本机 pd-repo 现状；
目标仓用 `--repo` 或环境变量 `PD_REPO` 指过去，登记表用 `--file` 指过去。
跑法：`make test` 或 `python3 -m unittest discover -s tests -v`
"""
from __future__ import annotations

import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

TOOL = Path(__file__).resolve().parents[1] / "tools" / "check_citations.py"
GOOD_ROWS = ["README.md\t3\talpha", "README.md\t4\tbeta", "tools/x.py\t2\tB = 2"]


def run(args: list[str], env_extra: dict | None = None) -> subprocess.CompletedProcess:
    env = dict(os.environ)
    env.pop("PD_REPO", None)
    if env_extra:
        env.update(env_extra)
    return subprocess.run([sys.executable, str(TOOL), *args],
                          capture_output=True, text=True, env=env, cwd=str(TOOL.parent))


def build_repo(root: Path) -> Path:
    """造一个小仓：README 4 行、tools/x.py 2 行、docs/COMPARISON.md 含已登记引用 + 围栏里的假引用。"""
    (root / "docs").mkdir(parents=True)
    (root / "tools").mkdir()
    (root / "README.md").write_text("# demo\n\n第三行 alpha 结论\n第四行 beta 结论\n", encoding="utf-8")
    (root / "tools" / "x.py").write_text("A = 1\nB = 2\n", encoding="utf-8")
    (root / "docs" / "COMPARISON.md").write_text(
        "对照见 `README.md:3` 与 `:4`；实现见 `tools/x.py:2`。\n\n```text\n`README.md:99`\n```\n",
        encoding="utf-8")
    return root


def write_tsv(root: Path, rows: list[str]) -> Path:
    tsv = root / "citations.tsv"
    tsv.write_text("# 注释行不算条目\n\n" + "\n".join(rows) + "\n", encoding="utf-8")
    return tsv


class CitationsCase(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory(prefix="pd-citations-")
        self.addCleanup(self._tmp.cleanup)
        self.tmp = Path(self._tmp.name)

    def test_clean_repo_passes(self) -> None:
        repo = build_repo(self.tmp / "repo")
        tsv = write_tsv(repo, GOOD_ROWS)
        r = run(["--repo", str(repo), "--file", str(tsv)])
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("fail=0", r.stdout)
        self.assertIn("unregistered=0", r.stdout)   # 围栏里的 `README.md:99` 不算引用

    def test_missing_repo_via_env_is_exit_2_without_traceback(self) -> None:
        tsv = write_tsv(self.tmp, GOOD_ROWS)
        r = run(["--file", str(tsv)], env_extra={"PD_REPO": str(self.tmp / "不存在的仓")})
        self.assertEqual(r.returncode, 2, r.stdout + r.stderr)
        self.assertIn("目标仓不存在", r.stdout)
        self.assertNotIn("Traceback", r.stdout + r.stderr)

    def test_missing_repo_via_flag_is_exit_2(self) -> None:
        tsv = write_tsv(self.tmp, GOOD_ROWS)
        r = run(["--repo", str(self.tmp / "nope"), "--file", str(tsv)])
        self.assertEqual(r.returncode, 2, r.stdout + r.stderr)
        self.assertIn("目标仓不存在", r.stdout)
        self.assertNotIn("Traceback", r.stdout + r.stderr)

    def test_empty_registry_is_red(self) -> None:
        repo = build_repo(self.tmp / "repo")
        tsv = write_tsv(repo, [])                 # 只有注释
        r = run(["--repo", str(repo), "--file", str(tsv)])
        self.assertNotEqual(r.returncode, 0, "空登记表等于检查失效，不能绿")
        self.assertIn("登记表为空", r.stdout)

    def test_unregistered_reference_is_red(self) -> None:
        repo = build_repo(self.tmp / "repo")
        tsv = write_tsv(repo, GOOD_ROWS)
        (repo / "docs" / "EXTRA.md").write_text("新写的引用 `README.md:2` 从没登记过。\n", encoding="utf-8")
        r = run(["--repo", str(repo), "--file", str(tsv)])
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        self.assertIn("UNREGISTERED docs/EXTRA.md", r.stdout)
        self.assertIn("README.md:2", r.stdout)

    def test_warn_unregistered_downgrades_to_green(self) -> None:
        repo = build_repo(self.tmp / "repo")
        tsv = write_tsv(repo, GOOD_ROWS)
        (repo / "docs" / "EXTRA.md").write_text("新写的引用 `README.md:2` 从没登记过。\n", encoding="utf-8")
        r = run(["--repo", str(repo), "--file", str(tsv), "--warn-unregistered"])
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("UNREGISTERED", r.stdout, "降级为告警仍要出声")

    def test_wrong_fragment_is_red(self) -> None:
        repo = build_repo(self.tmp / "repo")
        tsv = write_tsv(repo, ["README.md\t3\tgamma"])   # 该行实际是 alpha
        r = run(["--repo", str(repo), "--file", str(tsv)])
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        self.assertIn("该行不含", r.stdout)

    def test_line_out_of_range_is_red(self) -> None:
        repo = build_repo(self.tmp / "repo")
        tsv = write_tsv(repo, ["README.md\t999\talpha"])
        r = run(["--repo", str(repo), "--file", str(tsv)])
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        self.assertIn("行号越界", r.stdout)

    def test_empty_fragment_is_red(self) -> None:
        """空片段以前恒绿：`"" in 任何行` 都为真，登记「文件:行号 + 空内容」等于没核对。

        清掉 docs 让空片段成为唯一红因，避免红从 unregistered 或 missing 串进来。
        """
        repo = build_repo(self.tmp / "repo")
        (repo / "docs" / "COMPARISON.md").unlink()
        tsv = write_tsv(repo, ["README.md\t3\t"])
        r = run(["--repo", str(repo), "--file", str(tsv)])
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        self.assertIn("登记片段为空", r.stdout)
        self.assertIn("fail=1", r.stdout)
        self.assertIn("unregistered=0", r.stdout)

    def test_whitespace_fragment_is_red(self) -> None:
        """纯空白片段与空片段同罪：strip() 后为空就是没有核对内容。"""
        repo = build_repo(self.tmp / "repo")
        (repo / "docs" / "COMPARISON.md").unlink()
        tsv = write_tsv(repo, ["README.md\t3\t   "])
        r = run(["--repo", str(repo), "--file", str(tsv)])
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        self.assertIn("登记片段为空", r.stdout)

    def test_external_repo_reference_is_ignored(self) -> None:
        repo = build_repo(self.tmp / "repo")
        tsv = write_tsv(repo, GOOD_ROWS)
        (repo / "docs" / "OTHER.md").write_text("plugins 仓 `README.md:2` 是别的仓的锚点。\n", encoding="utf-8")
        r = run(["--repo", str(repo), "--file", str(tsv)])
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)

    def test_missing_target_file_is_red(self) -> None:
        """文档引用本仓不存在的文件 → MISSING-TARGET 判红（复核实测的 docs/gone.md:99 曾经静默绿）。"""
        repo = build_repo(self.tmp / "repo")
        tsv = write_tsv(repo, GOOD_ROWS)
        (repo / "docs" / "GONE.md").write_text(
            "锚点 `docs/gone.md:99` 指向的文件本仓没有。\n", encoding="utf-8")
        r = run(["--repo", str(repo), "--file", str(tsv)])
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        self.assertIn("MISSING-TARGET docs/GONE.md", r.stdout)
        self.assertIn("docs/gone.md:99", r.stdout)
        self.assertIn("missing=1", r.stdout)

    def test_missing_target_with_external_marker_is_green(self) -> None:
        """指向别的仓（同行有外部仓标记）的不存在文件不算假锚点——GLOSSARY 的写法。"""
        repo = build_repo(self.tmp / "repo")
        tsv = write_tsv(repo, GOOD_ROWS)
        (repo / "docs" / "OTHER.md").write_text(
            "plugins 仓 `docs/ARCH-guard-protocol.md:53` 是别的仓的文件。\n", encoding="utf-8")
        r = run(["--repo", str(repo), "--file", str(tsv)])
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("missing=0", r.stdout)

    def test_missing_target_not_downgraded_by_warn_unregistered(self) -> None:
        """missing 不是「没登记」而是假锚点，--warn-unregistered 不许把它降成绿。"""
        repo = build_repo(self.tmp / "repo")
        tsv = write_tsv(repo, GOOD_ROWS)
        (repo / "docs" / "GONE.md").write_text(
            "锚点 `docs/gone.md:99` 指向的文件本仓没有。\n", encoding="utf-8")
        r = run(["--repo", str(repo), "--file", str(tsv), "--warn-unregistered"])
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        self.assertIn("MISSING-TARGET", r.stdout)

    def test_scan_docs_missing_target_is_red(self) -> None:
        """只跑反向扫描时，假锚点同样要红（防 report_scan_only 漏掉 missing）。"""
        repo = build_repo(self.tmp / "repo")
        tsv = write_tsv(repo, GOOD_ROWS)
        (repo / "docs" / "GONE.md").write_text(
            "锚点 `docs/gone.md:99` 指向的文件本仓没有。\n", encoding="utf-8")
        r = run(["--repo", str(repo), "--file", str(tsv), "--scan-docs"])
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        self.assertIn("MISSING-TARGET docs/GONE.md", r.stdout)
        self.assertIn("missing=1", r.stdout)

    def test_bad_row_alone_is_red(self) -> None:
        """唯一失败原因就是 bad>0 的用例（防 `if bad:` 被改成 `if False:` 后仍然全绿）。

        上面 test_wrong_fragment_is_red 的仓里有 docs/COMPARISON.md 的未登记引用，
        即使 verdict 的 `if bad:` 被短路，红仍然来自 unregistered——覆盖不到 bad 这条。
        这里把 docs 清空，让「对不上」成为唯一红因。
        """
        repo = build_repo(self.tmp / "repo")
        (repo / "docs" / "COMPARISON.md").unlink()
        tsv = write_tsv(repo, ["README.md\t3\tgamma"])   # 该行实际是 alpha
        r = run(["--repo", str(repo), "--file", str(tsv)])
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        self.assertIn("fail=1", r.stdout)
        self.assertIn("unregistered=0", r.stdout)

    def test_malformed_registry_row_is_red(self) -> None:
        """登记表有格式坏行 = 那一行没被核对，检查失效 → FAIL + RC=1，WARN 文案保留。"""
        repo = build_repo(self.tmp / "repo")
        tsv = write_tsv(repo, GOOD_ROWS + ["这一行没有两个制表符"])
        r = run(["--repo", str(repo), "--file", str(tsv)])
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        self.assertIn("WARN 格式不对，已跳过", r.stdout)
        self.assertIn("malformed=1", r.stdout)
        self.assertIn("FAIL 登记表有 1 行格式坏", r.stdout)

    def test_scan_docs_unregistered_is_red(self) -> None:
        """反向扫描单独跑也必须出声（防 report_scan_only 的 `else 1` 被改成 `else 0`）。"""
        repo = build_repo(self.tmp / "repo")
        tsv = write_tsv(repo, GOOD_ROWS)
        (repo / "docs" / "EXTRA.md").write_text("新写的引用 `README.md:2` 从没登记过。\n", encoding="utf-8")
        r = run(["--repo", str(repo), "--file", str(tsv), "--scan-docs"])
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        self.assertIn("UNREGISTERED docs/EXTRA.md", r.stdout)

    def test_scan_docs_clean_is_green(self) -> None:
        repo = build_repo(self.tmp / "repo")
        tsv = write_tsv(repo, GOOD_ROWS)
        r = run(["--repo", str(repo), "--file", str(tsv), "--scan-docs"])
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)


if __name__ == "__main__":
    unittest.main()
