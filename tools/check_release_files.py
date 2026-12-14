#!/usr/bin/env python3
"""校验 README 的「Files in This Release / 本次发布的文件」表：表里列的每个路径都必须真存在。

动机：这张表是外审最先看的东西，也是「说得有、仓里没有」的高发区（幽灵文件行出现过一次）。
本脚本只管这两张表：反引号里的第一列路径（支持 `a.py + b.tsv` 这种合并写法），
表里列出的每个路径都判——不因为没写斜杠就放过（`LICENSE`、`Makefile` 同样要存在）；
只跳过纯命令（含空格且不含 `/`，如 `make citations`）。

用法：python3 tools/check_release_files.py [--repo <目录>]
目标仓优先级：`--repo` > 环境变量 `PD_REPO` > 本脚本所在仓（tools/ 的上一级）。

退出码：0=表内路径全部存在；1=有缺失或 README 缺失；2=环境/结构异常
（目标仓不存在、小节缺失、小节为空、未解析到路径）。

纸门防护（2026-12-13）：原实现 `return 0 if not missing else 1`——发布表被删空时
checked=0、missing=0，返回 0，等于「一条没校验也算通过」。现在要求两个小节都在场
且各自至少解析到 1 个路径：只清空其中一张表（半个检查静默通过）同样判红。
"""
from __future__ import annotations

import argparse
import os
import re

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ROW = re.compile(r"^\|\s*`([^`]+)`")
# README 中互为镜像的两张发布表；两张都必须存在且非空
EXPECTED_SECTIONS = ("Files in This Release", "本次发布的文件")


def paths_in_row(cell: str) -> list[str]:
    """一行单元格 → 要校验的路径列表。含 `/` 的一律判；不含 `/` 的纯命令（带空格，如 `make citations`）跳过。

    B7 口径：路径不因为「没写斜杠」就被放过——`LICENSE`、`Makefile` 这种同样必须存在。
    判据只有一条：不像命令（命令一律含空格且不含 `/`）。
    """
    out = []
    for piece in cell.split("+"):
        cleaned = piece.strip().strip("`").strip()
        if not cleaned:
            continue
        if " " in cleaned and "/" not in cleaned:   # 纯命令，不判
            continue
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


def take_row(line: str, section: str, root: str, lineno: int, acc: dict) -> None:
    """一行表行 → 累计「解析到几个路径 / 有几个缺失」。"""
    m = ROW.match(line.strip())
    if not m:
        return
    for rel_path in paths_in_row(m.group(1)):
        acc["checked"] += 1
        acc["counts"][section] += 1
        if not os.path.exists(os.path.join(root, rel_path)):
            acc["missing"].append((lineno, rel_path))


def walk_table(readme: str, root: str) -> dict:
    """扫 README，收集两张发布表各自的路径数与缺失路径。"""
    acc = {"checked": 0, "missing": [], "counts": {name: 0 for name in EXPECTED_SECTIONS},
           "found": set()}
    section = None
    in_comment = False
    for lineno, raw in enumerate(open(readme, encoding="utf-8").read().split("\n"), 1):
        line, in_comment = strip_html_comments(raw, in_comment)
        if line.startswith("## "):
            section = next((name for name in EXPECTED_SECTIONS if name in line), None)
            if section:
                found = acc["found"]
                found.add(section)
            continue
        if section is None:
            continue
        take_row(line, section, root, lineno, acc)
    return acc


def report_missing(missing: list) -> None:
    for lineno, rel_path in missing:
        print(f"FAIL README.md:{lineno}  列出 `{rel_path}`，但仓库里没有")


def structural_problems(acc: dict) -> bool:
    """两张表都必须命中且各自解析到 ≥1 个路径，否则算结构异常（纸门防护）。"""
    bad = False
    for name in EXPECTED_SECTIONS:
        if name not in acc["found"]:
            print(f"FAIL 发布表缺失：README 里找不到小节「## {name}」（表被删/标题被改/整段被注释）")
            bad = True
        elif acc["counts"][name] == 0:
            print(f"FAIL 发布表为空/未解析到路径：小节「{name}」解析到 0 个路径")
            bad = True
    return bad


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--repo", default=None, help="目标仓（默认取 PD_REPO，再退回本脚本所在仓）")
    args = ap.parse_args()
    root = args.repo or os.environ.get("PD_REPO") or ROOT
    if not os.path.isdir(root):
        # 环境问题与「表里有缺失」分开：--repo 指错目录时给 2，别让人以为是 README 的内容坏了
        print(f"FAIL 目标仓不存在或不是目录：{root}")
        return 2
    readme = os.path.join(root, "README.md")
    if not os.path.exists(readme):
        print(f"FAIL README 缺失：{readme}")
        return 1
    acc = walk_table(readme, root)
    report_missing(acc["missing"])
    structural = structural_problems(acc)
    print(f"release_table_paths={acc['checked']} missing={len(acc['missing'])}")
    if structural:
        return 2
    return 0 if not acc["missing"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
