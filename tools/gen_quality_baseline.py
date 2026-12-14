#!/usr/bin/env python3
"""生成 tools/quality_baseline.json（结构债基线）。

口径与 qing-plugins/tools/gen_baseline.py 同一条：**数字只由命令产出，人不许手敲**。
本脚本不测量也不判断，只做三件事：调用共享质量工具 scan、把绝对路径改写成仓内相对路径、写盘。

为什么要改写路径：quality_selfcheck 的扫描键是 `Path(...).resolve()` 出来的绝对路径，
原样落盘会把本机家目录前缀带进公开仓（privacy_gate P1 机器扫描直接判红），
所以这里的键一律是仓内相对路径（如 `tools/check_citations.py`）。
代价要讲清楚：共享工具 compare() 是按绝对路径查基线的，相对键在它那里匹配不上，
**B5 那一道靠的是硬阈值（文件 600 行 / 函数 80 行 / 嵌套 4 / CCN 15 / 裸 except>0）**，
逐文件「只降不升」由 tests/test_quality_baseline.py（`make test` 里跑）按相对键真比对。

用法：
    python3 tools/gen_quality_baseline.py            # 重新测量并写盘
    python3 tools/gen_quality_baseline.py --check    # 只比对已提交基线，漂移即 exit 1
环境变量：
    QUALITY_SELFCHECK  共享质量工具路径（默认 ~/DSH_kaah/xq_monitor/xd_audit/quality_selfcheck.py）
退出码：0=写盘成功/无漂移；1=漂移；2=质量工具不可用（此时不写盘，避免写出空基线冒充绿）
"""
from __future__ import annotations

import argparse
import importlib.util
import json
import os
from datetime import datetime

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
OUT = os.path.join(HERE, "quality_baseline.json")
TOOL_ENV = "QUALITY_SELFCHECK"
DEFAULT_TOOL = os.path.expanduser("~/DSH_kaah/xq_monitor/xd_audit/quality_selfcheck.py")
ROOTS = ("tools", "src")          # 只统计本仓定制代码；tests/ 由 B5 的硬阈值兜底
FUNC_KEYS = ("length", "nesting", "ccn")
SCHEMA = "quality_selfcheck/baseline-relative-v1"
NOTE = (
    "键为仓内相对路径（不写本机绝对路径，避免隐私泄露）。共享工具 quality_selfcheck 按绝对路径查基线，"
    "因此本文件的逐文件条目在 B5 里不参与匹配——B5 靠硬阈值判红绿；逐文件「只降不升」由 "
    "tests/test_quality_baseline.py 在 make test 里按相对键真比对。数字全部由本脚本测量产出，禁手改。"
)


def import_tool(path: str):
    """按路径加载共享质量工具（不装包、不复制代码，避免两份口径漂移）。"""
    spec = importlib.util.spec_from_file_location("quality_selfcheck_shared", path)
    if spec is None or spec.loader is None:
        raise SystemExit(f"FAIL 质量工具无法加载：{path}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def measure() -> dict:
    """跑共享工具扫 tools/ 与 src/，返回相对键的基线体（含实测 totals 与 meta）。"""
    tool = os.environ.get(TOOL_ENV) or DEFAULT_TOOL
    if not os.path.isfile(tool):
        raise SystemExit(f"FAIL 质量工具不可用：{tool}（用 {TOOL_ENV} 指定路径）")
    qs = import_tool(tool)
    qs.load_thresholds(qs.DEFAULT_THRESHOLDS)
    roots = [os.path.join(ROOT, name) for name in ROOTS if os.path.isdir(os.path.join(ROOT, name))]
    if not roots:
        raise SystemExit("FAIL tools/ 与 src/ 都不存在，无从测量")
    current = qs.scan(roots, qs.DEFAULT_EXCLUDES)
    files = {os.path.relpath(abs_path, ROOT).replace(os.sep, "/"): data
             for abs_path, data in current["files"].items()}
    totals = {
        "violations": qs.total_violations(current),
        "files": len(files),
        "wide_except_handlers": sum(d["wide_except"] for d in files.values()),
    }
    meta = {
        "recorded_at": datetime.now().astimezone().isoformat(timespec="seconds"),
        "tool": "tools/gen_quality_baseline.py",
        "quality_selfcheck": os.path.basename(tool),
        "thresholds": os.path.basename(qs.DEFAULT_THRESHOLDS),
        "thresholds_sha256": qs.THRESHOLDS_SHA256,
        "limits": dict(qs.LIMITS),
        "max_file_lines": qs.MAX_FILE_LINES,
    }
    return {"schema": SCHEMA, "_note": NOTE, "roots": list(ROOTS),
            "files": files, "debt_totals": totals, "meta": meta}


def write_body(body: dict) -> None:
    text = json.dumps(body, ensure_ascii=False, indent=2, sort_keys=True) + "\n"
    with open(OUT, "w", encoding="utf-8") as fh:
        fh.write(text)
    totals = body["debt_totals"]
    print(f"WROTE {os.path.relpath(OUT, ROOT)}  files={totals['files']} "
          f"violations={totals['violations']} wide_except={totals['wide_except_handlers']} "
          f"thr={body['meta']['thresholds_sha256'][:8]}")


def drift_file(rel: str, data: dict, old: dict) -> list[str]:
    """单文件对基线的漂移：文件行数、函数三指标、裸 except 只降不升。"""
    out = []
    if data["file_lines"] > old.get("file_lines", 0):
        out.append(f"DRIFT {rel}: file_lines {old.get('file_lines')}->{data['file_lines']}")
    old_funcs = old.get("funcs") or {}
    for name, func in data["funcs"].items():
        base = old_funcs.get(name)
        if base is None:
            continue
        out += [f"DRIFT {rel}: func_{key}[{name}] {base.get(key)}->{func[key]}"
                for key in FUNC_KEYS if func[key] > base.get(key, 0)]
    if data["wide_except"] > old.get("wide_except", 0):
        out.append(f"DRIFT {rel}: wide_except {old.get('wide_except')}->{data['wide_except']}")
    return out


def drift_new_file(rel: str, data: dict, qs) -> list[str]:
    return [f"DRIFT {rel}: 基线外新增文件已带债 {item}" for item in qs.new_debt(data)]


def drift_lines(body: dict, base: dict) -> list[str]:
    """当前实测 vs 已提交基线：返回漂移明细（空 = 无漂移）。"""
    qs = import_tool(os.environ.get(TOOL_ENV) or DEFAULT_TOOL)
    base_files = base.get("files") or {}
    out: list[str] = []
    for rel in sorted(body["files"]):
        data = body["files"][rel]
        old = base_files.get(rel)
        out += drift_new_file(rel, data, qs) if old is None else drift_file(rel, data, old)
    base_total = int((base.get("debt_totals") or {}).get("violations", -1))
    now_total = int(body["debt_totals"]["violations"])
    if 0 <= base_total < now_total:
        out.append(f"DRIFT 总量 violations {base_total}->{now_total}（只降不升）")
    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true", help="只比对已提交基线，不写盘")
    args = ap.parse_args()
    body = measure()
    if not args.check:
        write_body(body)
        return 0
    if not os.path.exists(OUT):
        print(f"FAIL 基线文件不存在：{os.path.relpath(OUT, ROOT)}（先跑 make baseline）")
        return 2
    with open(OUT, encoding="utf-8") as fh:
        base = json.load(fh)
    problems = drift_lines(body, base)
    for line in problems:
        print(line)
    print(f"CHECK files={body['debt_totals']['files']} violations={body['debt_totals']['violations']} "
          f"baseline_files={len(base.get('files') or {})} drift={len(problems)}")
    return 1 if problems else 0


if __name__ == "__main__":
    raise SystemExit(main())
