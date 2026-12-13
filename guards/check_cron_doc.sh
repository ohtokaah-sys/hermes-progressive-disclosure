#!/bin/bash
# check_cron_doc.sh — Cron 清单同步检查 v2
# 每天一次：jobs.json 与 cron-清单.md 的 ID 双向交叉验证
# 新增/删除/遗漏 → 推微信；一致 → 沉默
set -eo pipefail

HOME="${HOME:-$HOME}"
JOBS_FILE="$HOME/.hermes/cron/jobs.json"
DOC_FILE="$HOME/.hermes/cron/cron-清单.md"

[ ! -f "$JOBS_FILE" ] && exit 0
[ ! -f "$DOC_FILE" ] && { echo "⚠️ cron-清单.md 不存在！"; exit 1; }

TMPDIR=$(mktemp -d)
trap "rm -rf $TMPDIR" EXIT

# ── 从 jobs.json 提取所有 cron ID（含暂停的）──
python3 -c "
import json
with open('$JOBS_FILE') as f:
    jobs = json.load(f)['jobs']
for j in jobs:
    print(j.get('id',''))
" 2>/dev/null | sort | grep -v '^$' > "$TMPDIR/job_ids.txt"

# ── 从 cron-清单.md 提取所有 cron ID ──
# 匹配两种格式：反引号包裹 `abc123def456` 或 管道后裸ID | abc123def456
# 跳过已标记为移除/过时/废弃/删除的行
grep -vE '❌已移除|已移除|已过时|已废弃|已删除' "$DOC_FILE" | grep -oP '(`[a-f0-9]{12}`|\|\s*[a-f0-9]{12})' | sed 's/`//g; s/|\s*//g' | sort -u > "$TMPDIR/doc_ids.txt"

# ── 初始化判定标志（必须早于任何可能置 1 的分支）──
has_issue=0

# ── 格式校验：检查是否有非反引号格式的ID ──
naked_ids=$(grep -vE '❌已移除|已移除|已过时|已废弃|已删除' "$DOC_FILE" | grep -oP '\|\s*\K[a-f0-9]{12}' 2>/dev/null || true)
if [ -n "$naked_ids" ]; then
    echo "⚠️ ${naked_ids} 请给ID加反引号（格式：\`job_id\`）"
    echo ""
    has_issue=1
fi

# ── 双向对比 ──
comm -23 "$TMPDIR/job_ids.txt" "$TMPDIR/doc_ids.txt" > "$TMPDIR/missing.txt" 2>/dev/null || true
comm -13 "$TMPDIR/job_ids.txt" "$TMPDIR/doc_ids.txt" > "$TMPDIR/zombie.txt" 2>/dev/null || true

missing_count=$(wc -l < "$TMPDIR/missing.txt" 2>/dev/null || echo 0)
zombie_count=$(wc -l < "$TMPDIR/zombie.txt" 2>/dev/null || echo 0)

if [ "$missing_count" -gt 0 ]; then
    echo "⚠️ Cron 清单缺失 ${missing_count} 个 cron（jobs.json 有但清单没有）："
    while IFS= read -r id || [ -n "$id" ]; do
        [ -z "$id" ] && continue
        name=$(python3 -c "
import json
with open('$JOBS_FILE') as f:
    jobs = json.load(f)['jobs']
for j in jobs:
    if j.get('job_id')=='$id':
        print(j.get('name','')[:60])
        break
" 2>/dev/null || echo "(解析失败)")
        echo "  ❌ $id | $name"
    done < "$TMPDIR/missing.txt"
    echo ""
    has_issue=1
fi

if [ "$zombie_count" -gt 0 ]; then
    echo "⚠️ Cron 清单有 ${zombie_count} 个僵尸条目（清单有但 jobs.json 已删除）："
    while IFS= read -r id || [ -n "$id" ]; do
        [ -z "$id" ] && continue
        echo "  👻 $id"
    done < "$TMPDIR/zombie.txt"
    echo ""
    has_issue=1
fi

[ "$has_issue" -eq 0 ] && exit 0
# --quick 模式：通过 hermes send 直推微信（供 systemd path unit 使用）
if [ "${1:-}" = "--quick" ] && [ "$has_issue" -eq 1 ]; then
    TMPMSG=$(mktemp)
    cat > "$TMPMSG" << "MSGEOF"
⚠️ Cron 清单不同步——jobs.json 变更检测到异常：
MSGEOF
    [ "$missing_count" -gt 0 ] && echo "  缺失 ${missing_count} 个" >> "$TMPMSG"
    [ "$zombie_count" -gt 0 ] && echo "  僵尸 ${zombie_count} 个" >> "$TMPMSG"
    $HOME/.local/bin/hermes send --file "$TMPMSG" --chat-id "${HERMES_CHAT_ID:?HERMES_CHAT_ID 未设置：本脚本不内置收件人}" 2>/dev/null
    rm -f "$TMPMSG"
fi
echo "请更新 $HOME/.hermes/cron/cron-清单.md（新增/删除/更新对应条目）"
exit 1
