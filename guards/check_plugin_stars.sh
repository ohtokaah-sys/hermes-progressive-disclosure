#!/bin/bash
# check_plugin_stars.sh — 监控公开 repo 的 star/issue 变化
# 只监控公开仓：列表里的仓必须匿名可访问（curl 不带 token 返回 200，如
#   curl -s -o /dev/null -w '%{http_code}' https://api.github.com/repos/ohtokaah-sys/<repo>）
# 私有/改名/删掉的仓不要加进来——gh api 带登录态仍能取到数据，只会让看板看着在工作，
# 实际外部谁都看不到。2026-12-13 匿名核验移除 5 个 404：hermes-agent / hermes-security-baseline /
# hermes-plugin-memory-summary / hermes-plugin-l0-safety-guard / hermes-plugin-conclusion-anchor
# 无变化 → 静默退出 (exit 0, stdout empty → cron 不推送)
# 有变化 → 输出报告 (stdout → cron 推送微信)
# 有仓查不到（gh 失败/网络/限流）→ 往 stderr 打人话 + exit 1（不许静默绿：查不到 ≠ 没变化），
#   且不把查不到的仓写进 state（否则下次会把 0→N 误报成「有变化」）
set -e

STATE_FILE="$HOME/.hermes/state/plugin-stats.json"
REPOS=(
    "ohtokaah-sys/hermes-qing"
    "ohtokaah-sys/hermes-progressive-disclosure"
    "ohtokaah-sys/ohtokaah-sys"
    "ohtokaah-sys/qing-plugins"
    "ohtokaah-sys/hermes-capability-forest"
)

# 加载上次数据（先读，查失败的仓要沿用旧值）
declare -A prev_stars prev_issues
if [ -f "$STATE_FILE" ]; then
    for repo in "${REPOS[@]}"; do
        short=$(basename "$repo")
        prev_stars["$repo"]=$(jq -r ".repos[\"$short\"].stars // 0" "$STATE_FILE")
        prev_issues["$repo"]=$(jq -r ".repos[\"$short\"].open_issues // 0" "$STATE_FILE")
    done
fi

# 获取当前数据
declare -A curr_stars curr_issues
failed=0
failed_list=""
for repo in "${REPOS[@]}"; do
    if ! data=$(gh api "repos/$repo" --jq '{stars: .stargazers_count, issues: .open_issues_count}' 2>/dev/null); then
        data=""
    fi
    if [ -z "$data" ]; then
        echo "⚠️ 无法查询 $repo（gh 失败/网络/限流）——本次不判变化，退出码非 0" >&2
        failed=$((failed + 1))
        failed_list+=" $repo"
        continue
    fi
    curr_stars["$repo"]=$(echo "$data" | jq -r '.stars')
    curr_issues["$repo"]=$(echo "$data" | jq -r '.issues')
done

# 对比（查失败的仓跳过：查不到 ≠ 没变化，也不许拿 0 去比）
changed=false
report=""
for repo in "${REPOS[@]}"; do
    short=$(basename "$repo")
    [ -z "${curr_stars[$repo]+x}" ] && continue
    cs=${curr_stars["$repo"]:-0}
    ci=${curr_issues["$repo"]:-0}
    ps=${prev_stars["$repo"]:-0}
    pi=${prev_issues["$repo"]:-0}

    if [ "$cs" != "$ps" ] || [ "$ci" != "$pi" ]; then
        changed=true
        star_delta=$((cs - ps))
        issue_delta=$((ci - pi))
        if [ "$star_delta" -ne 0 ]; then
            report+="⭐ $short: $ps→$cs ($([ $star_delta -gt 0 ] && echo "+")$star_delta) "
        fi
        if [ "$issue_delta" -ne 0 ]; then
            report+="🐛 $short issues: $pi→$ci ($([ $issue_delta -gt 0 ] && echo "+")$issue_delta) "
        fi
        report+="\n"
    fi
done

# 保存当前状态
mkdir -p "$(dirname "$STATE_FILE")"
json='{"checked_at":"'"$(date -Iseconds)"'","repos":{'
first=true
for repo in "${REPOS[@]}"; do
    short=$(basename "$repo")
    [ "$first" = false ] && json+=','
    first=false
    # 查失败的仓沿用旧值（不写 0，避免下次被误判成「有变化」）
    ss=${curr_stars[$repo]:-${prev_stars[$repo]:-0}}
    ii=${curr_issues[$repo]:-${prev_issues[$repo]:-0}}
    json+="\"$short\":{\"stars\":$ss,\"open_issues\":$ii}"
done
json+='}}'
echo "$json" > "$STATE_FILE"

# 输出
if [ "$changed" = true ]; then
    echo "📊 插件 repo 变化:"
    echo -e "$report"
fi
if [ "$failed" -gt 0 ]; then
    echo "FAIL ${failed} 个仓查不到：${failed_list}（本轮不做变化判断，请查 gh 认证/网络）" >&2
    exit 1
fi
exit 0  # 静默（无变化）或已打印报告
