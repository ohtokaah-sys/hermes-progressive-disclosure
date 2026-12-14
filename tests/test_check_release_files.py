"""check_release_files.py 的行为锁（只用标准库 unittest，不依赖 pytest）。

覆盖：发布表路径齐全 → 0；改一条为不存在 → 1；缺小节/整表被注释 → 2（纸门防护）。
纪律：仓一律在临时目录现造（README 两张表 + 被列的文件都在临时仓里）。
跑法：`make test` 或 `python3 -m unittest discover -s tests -v`
"""
from __future__ import annotations

import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

TOOL = Path(__file__).resolve().parents[1] / "tools" / "check_release_files.py"
EN = "## Files in This Release"
ZH = "## 本次发布的文件"


def run(args: list[str], env_extra: dict | None = None) -> subprocess.CompletedProcess:
    env = dict(os.environ)
    env.pop("PD_REPO", None)
    if env_extra:
        env.update(env_extra)
    return subprocess.run([sys.executable, str(TOOL), *args],
                          capture_output=True, text=True, env=env, cwd=str(TOOL.parent))


def build_repo(root: Path, en_row: str, zh_row: str, extra_row: str = "") -> Path:
    (root / "tools").mkdir(parents=True)
    (root / "docs").mkdir()
    (root / "tools" / "x.py").write_text("print(1)\n", encoding="utf-8")
    (root / "docs" / "g.md").write_text("# g\n", encoding="utf-8")
    rows = "\n".join(r for r in (extra_row, zh_row) if r)
    (root / "README.md").write_text(
        f"# demo\n\n{EN}\n\n| 文件 | 说明 |\n|------|------|\n{en_row}\n\n{ZH}\n\n| 文件 | 说明 |\n|------|------|\n{rows}\n",
        encoding="utf-8")
    return root


class ReleaseFilesCase(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory(prefix="pd-release-")
        self.addCleanup(self._tmp.cleanup)
        self.tmp = Path(self._tmp.name)

    def test_all_paths_present_is_green(self) -> None:
        repo = build_repo(self.tmp / "repo", "| `tools/x.py` | 工具 |",
                          "| `tools/x.py + docs/g.md` | 合并写法 |",
                          extra_row="| `make citations` | 纯命令不判 |")
        r = run(["--repo", str(repo)])
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("release_table_paths=3", r.stdout)   # 合写算 2 条，纯命令不算

    def test_missing_file_is_red(self) -> None:
        repo = build_repo(self.tmp / "repo", "| `tools/x.py` | 工具 |", "| `docs/nope.md` | 幽灵文件 |")
        r = run(["--repo", str(repo)])
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        self.assertIn("docs/nope.md", r.stdout)
        self.assertIn("但仓库里没有", r.stdout)

    def test_missing_section_is_structural_exit_2(self) -> None:
        repo = build_repo(self.tmp / "repo", "| `tools/x.py` | 工具 |", "| `tools/x.py` | 占位 |")
        readme = repo / "README.md"
        readme.write_text(readme.read_text(encoding="utf-8").replace(ZH, "## 其他"), encoding="utf-8")
        r = run(["--repo", str(repo)])
        self.assertEqual(r.returncode, 2, r.stdout + r.stderr)
        self.assertIn("发布表缺失", r.stdout)

    def test_commented_out_row_does_not_count(self) -> None:
        repo = build_repo(self.tmp / "repo", "| `tools/x.py` | 工具 |", "<!-- | `tools/x.py` | 整行被注释 | -->")
        r = run(["--repo", str(repo)])
        self.assertEqual(r.returncode, 2, r.stdout + r.stderr)
        self.assertIn("发布表为空", r.stdout)

    def test_env_var_repo_is_honoured(self) -> None:
        repo = build_repo(self.tmp / "repo", "| `tools/x.py` | 工具 |", "| `docs/g.md` | 说明 |")
        r = run([], env_extra={"PD_REPO": str(repo)})
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("missing=0", r.stdout)

    def test_multiline_comment_block_does_not_count(self) -> None:
        """跨行 HTML 注释里的幽灵路径不许被当成表行（防 `if in_comment:` 被改成 `if False:`）。

        单行 `<!-- ... -->` 走的是「行内同时有起止标记」那条分支；只有跨行注释才经过 in_comment 状态。
        """
        repo = build_repo(self.tmp / "repo", "| `tools/x.py` | 工具 |",
                          "<!--\n| `docs/ghost.md` | 跨行注释里的幽灵 |\n-->")
        r = run(["--repo", str(repo)])
        self.assertEqual(r.returncode, 2, r.stdout + r.stderr)   # 唯一的表行被注释掉了 → 空表
        self.assertIn("发布表为空", r.stdout)

    def test_root_level_path_without_slash_is_checked(self) -> None:
        """没写斜杠的根目录文件（LICENSE）同样必须存在（B7 口径，防只判含 `/` 的实现）。"""
        repo = build_repo(self.tmp / "repo", "| `tools/x.py` | 工具 |", "| `LICENSE` | 根目录文件 |")
        r = run(["--repo", str(repo)])
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        self.assertIn("LICENSE", r.stdout)
        (repo / "LICENSE").write_text("MIT\n", encoding="utf-8")
        r2 = run(["--repo", str(repo)])
        self.assertEqual(r2.returncode, 0, r2.stdout + r2.stderr)

    def test_missing_repo_is_exit_2(self) -> None:
        """--repo 指错目录 = 环境问题 → 2，别让人误以为 README 内容坏了。"""
        r = run(["--repo", str(self.tmp / "no-such-repo")])
        self.assertEqual(r.returncode, 2, r.stdout + r.stderr)
        self.assertIn("目标仓不存在", r.stdout)

    def test_readme_missing_is_exit_1(self) -> None:
        """仓在、README 不在 → 1（真红）。"""
        repo = build_repo(self.tmp / "repo", "| `tools/x.py` | 工具 |", "| `tools/x.py` | x |")
        (repo / "README.md").unlink()
        r = run(["--repo", str(repo)])
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        self.assertIn("README 缺失", r.stdout)


if __name__ == "__main__":
    unittest.main()
