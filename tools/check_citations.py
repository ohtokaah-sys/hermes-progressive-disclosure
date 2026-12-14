#!/usr/bin/env python3
"""引用锚点核对（双向：登记 → 文档，文档 → 登记）。

动机：行号存在 ≠ 内容对得上。本仓出现过把「24,579 轮次」记成 :103（实为 :105）、
把 38 字段与 25 键两套口径混引的错——路径检查器对这类错零覆盖。
反过来也漏：原版只核对 TSV 里**已登记**的行，文档里新写一条从未登记的错引用
永远绿（复核实测：往 docs 里加 `README.md:9` 假引用，检查照样 pass）。
现在第二遍反向扫描：docs 里出现的每个仓内引用（`README.md:NNN` 及同行的 `:NNN`
简写）都必须登记；未登记默认 FAIL，`--warn-unregistered` 可临时降为 WARN。

用法：
  python3 tools/check_citations.py                     # 正向 + 反向，全绿才 exit 0
  python3 tools/check_citations.py --list              # 只列已登记条目
  python3 tools/check_citations.py --scan-docs         # 只跑反向（列未登记引用）
  python3 tools/check_citations.py --warn-unregistered # 未登记只告警不判红
  python3 tools/check_citations.py --repo /tmp/mut     # 对变异副本跑
  PD_REPO=/tmp/mut python3 tools/check_citations.py    # 同上，环境变量写法（测试/CI 用）

目标仓优先级：`--repo` > 环境变量 `PD_REPO` > 本脚本所在仓（tools/ 的上一级）。

退出码：
  0 = 全对
  1 = 检查不通过（对不上 / 未登记 / 登记表为空 / 登记表有格式坏行）
  2 = 环境问题（目标仓不存在 / 登记表缺失）——与「检查不通过」分开，便于调用方区分
      「环境没准备好」和「真红」

登记格式（TSV，一行一条，制表符分隔）：<文件>\t<行号>\t<该行必须包含的片段>
新增引用时同步加一行；改文档行号时这里也要跟着改，否则本检查会红——这正是目的。
"""
from __future__ import annotations

import argparse
import os
import re

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
TSV = os.path.join(HERE, "citations.tsv")

# `docs/X.md:12` / `README.md:26` / `templates/a.txt:1`（可带行区间 12-14）
FILE_LINE_RE = re.compile(
    r"^(?P<file>[A-Za-z0-9_][A-Za-z0-9_./-]*\.(?:md|markdown|txt|ya?ml|json|tsv|py))"
    r":(?P<n>\d+)(?:-\d+)?$"
)
# 同行简写：`README.md:26`、`:164` → 后者沿用前一个文件
BARE_LINE_RE = re.compile(r"^:(?P<n>\d+)(?:-\d+)?$")
BACKTICK_RE = re.compile(r"`([^`\n]+)`")
# 明确指向别的仓时不算本仓引用（GLOSSARY 里写「plugins 仓 `README.md:34`」）
EXTERNAL_MARKERS = ("plugins 仓", "qing-plugins", "能力地图仓", "上游仓")


def load(path: str) -> tuple[list[tuple[str, int, str]], int]:
    """读登记表。返回 (条目, 格式坏行数)。坏行出声跳过，但调用方必须把坏行判红（见 main）。"""
    rows = []
    malformed = 0
    with open(path, encoding="utf-8") as fh:
        for raw in fh:
            line = raw.rstrip("\n")
            if not line.strip() or line.lstrip().startswith("#"):
                continue
            parts = line.split("\t")
            if len(parts) != 3 or not parts[1].strip().isdigit():
                # 格式不对：WARN 保留（说明跳过了哪一行），同时计数——坏行=检查失效，必须判红
                print(f"WARN 格式不对，已跳过：{line!r}")
                malformed += 1
                continue
            rows.append((parts[0].strip(), int(parts[1]), parts[2]))
    return rows, malformed


def repo_md_files(repo: str) -> list[str]:
    out = []
    for dirpath, dirnames, filenames in os.walk(repo):
        dirnames[:] = [d for d in dirnames if d not in (".git", "node_modules", "__pycache__")]
        for fn in filenames:
            if fn.endswith(".md"):
                out.append(os.path.relpath(os.path.join(dirpath, fn), repo))
    return sorted(out)


def cite_target(candidate: str, repo: str, prefix: str) -> str | None:
    """把一个反引号内容解析成本仓文件名；不属于本仓/指向别的仓时返回 None。"""
    fm = FILE_LINE_RE.match(candidate)
    if fm:
        name = fm.group("file")
        if not os.path.exists(os.path.join(repo, name)):
            # 别的仓库文件 / 上游运行时文件：不参与本仓登记核对
            return None
        if any(marker in prefix for marker in EXTERNAL_MARKERS):
            return None
        return name
    return None


def line_citations(line: str, repo: str) -> list[tuple[str, int]]:
    """抽出单行里的仓内引用（`:NNN` 简写沿用同行最后一个文件）。"""
    refs: list[tuple[str, int]] = []
    last_file = None
    for match in BACKTICK_RE.finditer(line):
        cand = match.group(1).strip()
        fm = FILE_LINE_RE.match(cand)
        if fm:
            last_file = cite_target(cand, repo, line[: match.start()])
            if last_file is not None:
                refs.append((last_file, int(fm.group("n"))))
            continue
        bm = BARE_LINE_RE.match(cand)
        if bm is not None and last_file is not None:
            refs.append((last_file, int(bm.group("n"))))
    return refs


def scan_docs(repo: str, registered: set) -> tuple[list, int]:
    """反向扫描：文档里出现、但 TSV 没登记的仓内引用。返回 (未登记列表, 扫过的 md 数)。"""
    unregistered: list = []
    files = repo_md_files(repo)
    for rel in files:
        text = open(os.path.join(repo, rel), encoding="utf-8").read()
        in_fence = False
        for lineno, line in enumerate(text.split("\n"), 1):
            if line.strip().startswith("```"):
                in_fence = not in_fence
                continue
            if in_fence:
                continue
            for name, num in line_citations(line, repo):
                if (name, num) not in registered:
                    unregistered.append((rel, lineno, f"{name}:{num}"))
    return unregistered, len(files)


def check_rows(repo: str, rows: list[tuple[str, int, str]]) -> tuple[int, list[str]]:
    """正向核对：每条登记的 文件/行号/片段 是否对得上。返回 (坏条数, 明细行)。"""
    bad = 0
    detail: list[str] = []
    for name, num, frag in rows:
        path = os.path.join(repo, name)
        if not os.path.exists(path):
            detail.append(f"FAIL {name}:{num}  文件不存在")
            bad += 1
            continue
        lines = open(path, encoding="utf-8").read().split("\n")
        if num < 1 or num > len(lines):
            detail.append(f"FAIL {name}:{num}  行号越界（该文件只有 {len(lines)} 行）")
            bad += 1
            continue
        if frag not in lines[num - 1]:
            detail.append(f"FAIL {name}:{num}  该行不含 {frag!r}；实际是：{lines[num - 1][:80]!r}")
            bad += 1
    return bad, detail


def env_problem(repo: str, tsv: str) -> str | None:
    """fail-closed 前置：目标仓/登记表不在场时说清楚，不逐条刷「文件不存在」。"""
    if not os.path.isdir(repo):
        return f"FAIL 目标仓不存在：{repo}（用 --repo 或 PD_REPO 指定，citations 需要同级克隆 pd-repo）"
    if not os.path.exists(tsv):
        return f"FAIL 登记表缺失：{tsv}"
    return None


def verdict(bad: int, unregistered: list, warn_unregistered: bool) -> int:
    if bad:
        return 1
    if unregistered and not warn_unregistered:
        return 1
    return 0


def report_scan_only(unregistered: list, scanned: int, warn_unregistered: bool) -> int:
    for doc, lineno, cite in unregistered:
        print(f"UNREGISTERED {doc}:{lineno}  {cite}")
    print(f"docs={scanned} unregistered={len(unregistered)}")
    return 0 if (not unregistered or warn_unregistered) else 1


def run_checks(args: argparse.Namespace, repo: str, rows: list, malformed: int = 0) -> int:
    registered = {(f, n) for f, n, _ in rows}
    unregistered, scanned = scan_docs(repo, registered)
    if args.scan_docs:
        rc = report_scan_only(unregistered, scanned, args.warn_unregistered)
        return 1 if malformed and rc == 0 else rc
    bad, detail = check_rows(repo, rows)
    for line in detail:
        print(line)
    for doc, lineno, cite in unregistered:
        print(f"UNREGISTERED {doc}:{lineno}  {cite}")
    print(f"citations={len(rows)} fail={bad} malformed={malformed} docs={scanned} unregistered={len(unregistered)}")
    if malformed:
        print(f"FAIL 登记表有 {malformed} 行格式坏——这些行没被核对，检查失效，不能绿")
    return verdict(bad, unregistered, args.warn_unregistered) or (1 if malformed else 0)


def parse_args() -> argparse.Namespace:
    ap = argparse.ArgumentParser()
    ap.add_argument("--file", default=TSV)
    ap.add_argument("--repo", default=None, help="目标仓（默认取 PD_REPO，再退回本脚本所在仓）")
    ap.add_argument("--list", action="store_true")
    ap.add_argument("--scan-docs", action="store_true", help="只跑反向扫描（文档 → 登记表）")
    ap.add_argument("--warn-unregistered", action="store_true",
                    help="未登记的仓内引用只告警，不判红（临时用，默认 fail-closed）")
    return ap.parse_args()


def main() -> int:
    args = parse_args()
    repo = args.repo or os.environ.get("PD_REPO") or ROOT
    problem = env_problem(repo, args.file)
    if problem is not None:
        print(problem)
        return 2
    rows, malformed = load(args.file)
    if not rows:
        # fail-closed：登记表清空等于检查失效，不能绿（--list/--scan-docs 同样按红处理）
        print(f"FAIL 登记表为空：{args.file}")
        return 1
    if args.list:
        for name, num, frag in rows:
            print(f"{name}:{num}  {frag}")
        return 1 if malformed else 0
    rc = run_checks(args, repo, rows, malformed)
    return rc


if __name__ == "__main__":
    raise SystemExit(main())
