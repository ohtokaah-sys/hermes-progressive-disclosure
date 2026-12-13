#!/usr/bin/env python3
"""校验 README 的「Files in This Release / 本次发布的文件」表：表里列的每个路径都必须真存在。

动机：这张表是外审最先看的东西，也是「说得有、仓里没有」的高发区（幽灵文件行出现过一次）。
本脚本只管这张表：反引号里的第一列路径（支持 `a.py + b.tsv` 这种合并写法），
跳过不含 `/` 的纯命令（如 `make citations`）。

退出码：0=全部存在，1=有缺失。
"""
from __future__ import annotations

import os
import re

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
README = os.path.join(ROOT, "README.md")
ROW = re.compile(r"^\|\s*`([^`]+)`")


def paths_in_row(cell: str) -> list[str]:
    out = []
    for piece in cell.split("+"):
        cleaned = piece.strip().strip("`")
        if "/" in cleaned:        # 只判「像路径」的；纯命令（make xxx）不判
            out.append(cleaned)
    return out


def main() -> int:
    if not os.path.exists(README):
        print(f"FAIL README 缺失：{README}")
        return 1
    checked = 0
    missing = []
    lines = open(README, encoding="utf-8").read().split("\n")
    in_table = False
    for lineno, line in enumerate(lines, 1):
        if line.startswith("## ") and ("Files in This Release" in line or "本次发布的文件" in line):
            in_table = True
            continue
        if in_table and line.startswith("## "):
            in_table = False
            continue
        if not in_table:
            continue
        m = ROW.match(line.strip())
        if not m:
            continue
        for rel_path in paths_in_row(m.group(1)):
            checked += 1
            if not os.path.exists(os.path.join(ROOT, rel_path)):
                missing.append((lineno, rel_path))
    for lineno, rel_path in missing:
        print(f"FAIL README.md:{lineno}  列出 `{rel_path}`，但仓库里没有")
    print(f"release_table_paths={checked} missing={len(missing)}")
    return 0 if not missing else 1


if __name__ == "__main__":
    raise SystemExit(main())
