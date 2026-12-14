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
    QUALITY_SELFCHECK  质量工具路径（默认本仓 tools/quality_selfcheck.py 这份 vendored 副本）
退出码：0=写盘成功/无漂移；1=漂移；2=环境或质量工具不可用（此时不写盘，避免写出空基线冒充绿）
"""
from __future__ import annotations

import argparse
import importlib.util
import json
import os
import sys
from datetime import datetime

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
OUT = os.path.join(HERE, "quality_baseline.json")
TOOL_ENV = "QUALITY_SELFCHECK"
VENDORED_TOOL = os.path.join(HERE, "quality_selfcheck.py")
DEFAULT_TOOL = VENDORED_TOOL   # clone 即自带，不依赖本机目录；QUALITY_SELFCHECK 可覆盖
ROOTS = ("tools", "src")          # 只统计本仓定制代码；tests/ 由 B5 的硬阈值兜底
FUNC_KEYS = ("length", "nesting", "ccn")
SCHEMA = "quality_selfcheck/baseline-relative-v1"
NOTE = (
    "键为仓内相对路径（不写本机绝对路径，避免隐私泄露）。质量工具已 vendored 到本仓 "
    "tools/quality_selfcheck.py（见 tools/NOTICE.md），B5 基线检查用的是外部工作区那一份、"
    "按绝对路径查基线，因此本文件的逐文件条目在 B5 里不参与匹配——B5 靠硬阈值判红绿；"
    "逐文件「逐键 !=」比对由 tests/test_quality_baseline.py 在 make test / make baseline-check 里按相对键真比对。"
    "数字全部由本脚本测量产出，禁手改。"
)


def fail(message: str, code: int = 1) -> SystemExit:
    """统一失败出口：人话进 stderr，退出码按口径给（2 = 环境/工具不可用，不写盘）。"""
    print(message, file=sys.stderr)
    return SystemExit(code)


def import_tool(path: str):
    """按路径加载质量工具（默认本仓 vendored 副本；不装包，避免两份口径漂移）。"""
    spec = importlib.util.spec_from_file_location("quality_selfcheck_shared", path)
    if spec is None or spec.loader is None:
        raise fail(f"FAIL 质量工具无法加载：{path}", 2)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def measure() -> dict:
    """跑质量工具扫 tools/ 与 src/，返回相对键的基线体（含实测 totals 与 meta）。"""
    tool = os.environ.get(TOOL_ENV) or DEFAULT_TOOL
    if not os.path.isfile(tool):
        raise fail(f"FAIL 质量工具不可用：{tool}（用 {TOOL_ENV} 指定路径）", 2)
    qs = import_tool(tool)
    qs.load_thresholds(qs.DEFAULT_THRESHOLDS)
    roots = [os.path.join(ROOT, name) for name in ROOTS if os.path.isdir(os.path.join(ROOT, name))]
    if not roots:
        raise fail("FAIL tools/ 与 src/ 都不存在，无从测量", 2)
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
    """单文件对基线的漂移：**逐键 `!=`**（不是 `>`）——变差要红，变好也要红。

    变好同样红：基线是「已评审过的口径」，数字动了就必须重跑 make baseline 并在 commit 里说明，
    否则谁也说不清这次下降是修好了还是量歪了。
    """
    out = []
    if data["file_lines"] != old.get("file_lines"):
        out.append(f"DRIFT {rel}: file_lines {old.get('file_lines')}->{data['file_lines']}")
    old_funcs = old.get("funcs") or {}
    for name in sorted(set(old_funcs) - set(data["funcs"])):
        out.append(f"DRIFT {rel}: 函数 [{name}] 基线里有、当前扫不到")
    for name, func in data["funcs"].items():
        base = old_funcs.get(name)
        if base is None:
            out.append(f"DRIFT {rel}: 基线外新增函数 [{name}]")
            continue
        out += [f"DRIFT {rel}: func_{key}[{name}] {base.get(key)}->{func[key]}"
                for key in FUNC_KEYS if func[key] != base.get(key)]
    if data["wide_except"] != old.get("wide_except"):
        out.append(f"DRIFT {rel}: wide_except {old.get('wide_except')}->{data['wide_except']}")
    return out


def drift_new_file(rel: str, data: dict, qs) -> list[str]:
    """基线外新增文件：文件集合变了就是漂移（不管有没有债），有债再附明细。"""
    out = [f"DRIFT {rel}: 基线里没有这个文件（新增文件也必须重跑 make baseline）"]
    out += [f"DRIFT {rel}: 新增文件已带债 {item}" for item in qs.new_debt(data)]
    return out


def drift_lines(body: dict, base: dict) -> list[str]:
    """当前实测 vs 已提交基线：返回漂移明细（空 = 无漂移）。

    口径（B2）：文件集合必须两边一致（新增、消失都出声）；逐文件指标**逐键 !=**（变差红、变好也红）；
    debt_totals 的 violations / files / wide_except_handlers 要求**严格相等**
    （总量变动=口径变了，必须重新跑 make baseline 并在 commit 里说明，不许悄悄漂）。
    """
    qs = import_tool(os.environ.get(TOOL_ENV) or DEFAULT_TOOL)
    base_files = base.get("files") or {}
    out: list[str] = []
    for rel in sorted(set(base_files) - set(body["files"])):
        out.append(f"DRIFT {rel}: 基线里有、当前扫不到（文件被删/改名/移出扫描根）")
    for rel in sorted(body["files"]):
        data = body["files"][rel]
        old = base_files.get(rel)
        out += drift_new_file(rel, data, qs) if old is None else drift_file(rel, data, old)
    base_totals = base.get("debt_totals") or {}
    for key in ("violations", "files", "wide_except_handlers"):
        old_v = base_totals.get(key)
        now_v = body["debt_totals"][key]
        if old_v != now_v:
            out.append(f"DRIFT 总量 {key} {old_v}->{now_v}（严格相等口径：要改就重跑 make baseline）")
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
