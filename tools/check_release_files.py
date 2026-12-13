#!/usr/bin/env python3
"""校验 README 的「Files in This Release / 本次发布的文件」表：表里列的每个路径都必须真存在。

动机：这张表是外审最先看的东西，也是「说得有、仓里没有」的高发区（幽灵文件行出现过一次）。
本脚本只管这张表：反引号里的第一列路径（支持 `a.py + b.tsv` 这种合并写法），
跳过不含 `/` 的纯命令（如 `make citations`）。

纸门防护（2026-12-13）：原实现 `return 0 if not missing else 1`——发布表被删空时
checked=0、missing=0，返回 0，等于「一条没校验也算通过」。现在要求两个小节都在场
且各自至少解析到 1 个路径：只清空其中一张表（半个检查静默通过）同样判红。

退出码：0=表内路径全部存在；1=有缺失；2=结构异常（小节缺失/为空/未解析到路径）。
"""
from __future__ import annotations

import os
import re

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
README = os.path.join(ROOT, "README.md")
ROW = re.compile(r"^\|\s*`([^`]+)`")
# README 中互为镜像的两张发布表；两张都必须存在且非空
EXPECTED_SECTIONS = ("Files in This Release", "本次发布的文件")


def paths_in_row(cell: str) -> list[str]:
    out = []
    for piece in cell.split("+"):
        cleaned = piece.strip().strip("`")
        if "/" in cleaned:        # 只判「像路径」的；纯命令（make xxx）不判
            out.append(cleaned)
    return out


def strip_html_comments(line: str, in_comment: bool) -> tuple[str, bool]:
    """去掉行内/跨行 HTML 注释：被注释掉的表行不算已校验。"""
    while True:
        if in_comment:
            end = line.find("-->")
            if end == -1:
                return "", True
            line = line[end + 3:]
            in_comment = False
            continue
        start = line.find("<!--")
        if start == -1:
            return line, False
        end = line.find("-->", start + 4)
        if end == -1:
            return line[:start], True
        line = line[:start] + line[end + 3:]


def main() -> int:
    if not os.path.exists(README):
        print(f"FAIL README 缺失：{README}")
        return 1
    checked = 0
    missing = []
    counts = {name: 0 for name in EXPECTED_SECTIONS}
    found = set()
    lines = open(README, encoding="utf-8").read().split("\n")
    section = None
    in_comment = False
    for lineno, raw in enumerate(lines, 1):
        line, in_comment = strip_html_comments(raw, in_comment)
        if line.startswith("## "):
            section = next((name for name in EXPECTED_SECTIONS if name in line), None)
            if section:
                found.add(section)
            continue
        if section is None:
            continue
        m = ROW.match(line.strip())
        if not m:
            continue
        for rel_path in paths_in_row(m.group(1)):
            checked += 1
            counts[section] += 1
            if not os.path.exists(os.path.join(ROOT, rel_path)):
                missing.append((lineno, rel_path))
    for lineno, rel_path in missing:
        print(f"FAIL README.md:{lineno}  列出 `{rel_path}`，但仓库里没有")
    structural = False
    for name in EXPECTED_SECTIONS:
        if name not in found:
            print(f"FAIL 发布表缺失：README 里找不到小节「## {name}」（表被删/标题被改/整段被注释）")
            structural = True
        elif counts[name] == 0:
            print(f"FAIL 发布表为空/未解析到路径：小节「{name}」解析到 0 个路径")
            structural = True
    print(f"release_table_paths={checked} missing={len(missing)}")
    if structural:
        return 2
    return 0 if not missing else 1


if __name__ == "__main__":
    raise SystemExit(main())
