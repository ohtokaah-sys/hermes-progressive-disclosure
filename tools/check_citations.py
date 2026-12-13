#!/usr/bin/env python3
"""引用锚点核对：docs 里写「README.md:NNN」时，这一行是否真含有你声称的内容。

动机：行号存在 ≠ 内容对得上。本仓出现过把「24,579 轮次」记成 :103（实为 :105）、
把 38 字段与 25 键两套口径混引的错——路径检查器对这类错零覆盖。

用法：
  python3 tools/check_citations.py            # 核对 tools/citations.tsv 里登记的每条
  python3 tools/check_citations.py --list     # 只列已登记条目
退出码：0=全对，1=有对不上。

登记格式（TSV，一行一条，制表符分隔）：<文件>\t<行号>\t<该行必须包含的片段>
新增引用时同步加一行；改文档行号时这里也要跟着改，否则本检查会红——这正是目的。
"""
from __future__ import annotations

import argparse
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
TSV = os.path.join(HERE, "citations.tsv")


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


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--file", default=TSV)
    ap.add_argument("--repo", default=ROOT)
    ap.add_argument("--list", action="store_true")
    args = ap.parse_args()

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

    print(f"citations={len(rows)} fail={bad}")
    return 0 if bad == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
