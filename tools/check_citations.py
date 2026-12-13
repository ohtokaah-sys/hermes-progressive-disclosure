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
退出码：0=全对，1=有对不上/未登记/登记表缺失/目标仓不存在。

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


def load(path: str):
    rows = []
    with open(path, encoding="utf-8") as fh:
        for raw in fh:
            line = raw.rstrip("\n")
            if not line.strip() or line.lstrip().startswith("#"):
                continue
            parts = line.split("\t")
            if len(parts) != 3:
                print(f"WARN 格式不对，已跳过：{line!r}")
                continue
            rows.append((parts[0].strip(), int(parts[1]), parts[2]))
    return rows


def repo_md_files(repo: str) -> list[str]:
    out = []
    for dirpath, dirnames, filenames in os.walk(repo):
        dirnames[:] = [d for d in dirnames if d not in (".git", "node_modules", "__pycache__")]
        for fn in filenames:
            if fn.endswith(".md"):
                out.append(os.path.relpath(os.path.join(dirpath, fn), repo))
    return sorted(out)


def scan_docs(repo: str, registered: set):
    """反向扫描：文档里出现、但 TSV 没登记的仓内引用。返回 (未登记列表, 扫过的 md 数)。"""
    unregistered: list = []
    files = repo_md_files(repo)
    for rel in files:
        with open(os.path.join(repo, rel), encoding="utf-8") as fh:
            lines = fh.read().split("\n")
        in_fence = False
        for lineno, line in enumerate(lines, 1):
            if line.strip().startswith("```"):
                in_fence = not in_fence
                continue
            if in_fence:
                continue
            last_file = None
            for m in BACKTICK_RE.finditer(line):
                cand = m.group(1).strip()
                fm = FILE_LINE_RE.match(cand)
                if fm:
                    f = fm.group("file")
                    if not os.path.exists(os.path.join(repo, f)):
                        # 不属于本仓的路径（别的仓库文件/上游运行时文件）不参与登记核对
                        last_file = None
                        continue
                    if any(k in line[: m.start()] for k in EXTERNAL_MARKERS):
                        last_file = None
                        continue
                    last_file = f
                    key = (f, int(fm.group("n")))
                    if key not in registered:
                        unregistered.append((rel, lineno, f"{f}:{fm.group('n')}"))
                    continue
                bm = BARE_LINE_RE.match(cand)
                if bm and last_file:
                    key = (last_file, int(bm.group("n")))
                    if key not in registered:
                        unregistered.append((rel, lineno, f"{last_file}:{bm.group('n')}"))
    return unregistered, len(files)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--file", default=TSV)
    ap.add_argument("--repo", default=ROOT)
    ap.add_argument("--list", action="store_true")
    ap.add_argument("--scan-docs", action="store_true", help="只跑反向扫描（文档 → 登记表）")
    ap.add_argument("--warn-unregistered", action="store_true",
                    help="未登记的仓内引用只告警，不判红（临时用，默认 fail-closed）")
    args = ap.parse_args()

    # fail-closed：目标仓不存在时直接说清楚，而不是每条登记都报「文件不存在」
    if not os.path.isdir(args.repo):
        print(f"FAIL 目标仓不存在：{args.repo}（citations 需要同级克隆 pd-repo，或 --repo 指定）")
        return 1
    if not os.path.exists(args.file):
        # fail-closed：登记表丢了等于检查失效，不能绿（原版 return 0，复核实测「删表=全绿」）
        print(f"FAIL 登记表缺失：{args.file}")
        return 1
    rows = load(args.file)
    if not rows:
        print(f"FAIL 登记表为空：{args.file}")
        return 1
    if args.list:
        for f, n, frag in rows:
            print(f"{f}:{n}  {frag}")
        return 0

    registered = {(f, n) for f, n, _ in rows}
    unregistered, scanned = scan_docs(args.repo, registered)

    if args.scan_docs:
        for doc, lineno, cite in unregistered:
            print(f"UNREGISTERED {doc}:{lineno}  {cite}")
        print(f"docs={scanned} unregistered={len(unregistered)}")
        return 0 if (not unregistered or args.warn_unregistered) else 1

    bad = 0
    for f, n, frag in rows:
        p = os.path.join(args.repo, f)
        if not os.path.exists(p):
            print(f"FAIL {f}:{n}  文件不存在")
            bad += 1
            continue
        lines = open(p, encoding="utf-8").read().split("\n")
        if n < 1 or n > len(lines):
            print(f"FAIL {f}:{n}  行号越界（该文件只有 {len(lines)} 行）")
            bad += 1
            continue
        if frag not in lines[n - 1]:
            print(f"FAIL {f}:{n}  该行不含 {frag!r}；实际是：{lines[n - 1][:80]!r}")
            bad += 1

    for doc, lineno, cite in unregistered:
        print(f"UNREGISTERED {doc}:{lineno}  {cite}")
    print(f"citations={len(rows)} fail={bad} docs={scanned} unregistered={len(unregistered)}")
    if bad:
        return 1
    if unregistered and not args.warn_unregistered:
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
