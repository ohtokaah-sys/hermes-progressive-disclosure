#!/bin/bash
# check_plugin_stars.sh — 监控公开 repo 的 star/issue 变化
# 只监控公开仓：列表里的仓必须匿名可访问（curl 不带 token 返回 200，如
#   curl -s -o /dev/null -w '%{http_code}' https://api.github.com/repos/ohtokaah-sys/<repo>）
# 私有/改名/删掉的仓不要加进来——gh api 带登录态仍能取到数据，只会让看板看着在工作，
# 实际外部谁都看不到。2026-12-13 匿名核验移除 5 个 404：hermes-agent / hermes-security-baseline /
# hermes-plugin-memory-summary / hermes-plugin-l0-safety-guard / hermes-plugin-conclusion-anchor
# 无变化 → 静默退出 (exit 0, stdout empty → cron 不推送)
# 有变化 → 输出报告 (stdout → cron 推送微信)
set -e

STATE_FILE="$HOME/.hermes/state/plugin-stats.json"
REPOS=(
    "ohtokaah-sys/hermes-qing"
    "ohtokaah-sys/hermes-progressive-disclosure"
    "ohtokaah-sys/ohtokaah-sys"
    "ohtokaah-sys/qing-plugins"
    "ohtokaah-sys/hermes-capability-forest"
)

# 获取当前数据
declare -A curr_stars curr_issues
for repo in "${REPOS[@]}"; do
    data=$(gh api "repos/$repo" --jq '{stars: .stargazers_count, issues: .open_issues_count}' 2>/dev/null)
    if [ -z "$data" ]; then
        echo "⚠️ 无法查询 $repo" >&2
        continue
    fi
    curr_stars["$repo"]=$(echo "$data" | jq -r '.stars')
    curr_issues["$repo"]=$(echo "$data" | jq -r '.issues')
done

# 加载上次数据
declare -A prev_stars prev_issues
if [ -f "$STATE_FILE" ]; then
    for repo in "${REPOS[@]}"; do
        short=$(basename "$repo")
        prev_stars["$repo"]=$(jq -r ".repos[\"$short\"].stars // 0" "$STATE_FILE")
        prev_issues["$repo"]=$(jq -r ".repos[\"$short\"].open_issues // 0" "$STATE_FILE")
    done
fi

# 对比
changed=false
report=""
for repo in "${REPOS[@]}"; do
    short=$(basename "$repo")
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
    json+="\"$short\":{\"stars\":${curr_stars[$repo]:-0},\"open_issues\":${curr_issues[$repo]:-0}}"
done
json+='}}'
echo "$json" > "$STATE_FILE"

# 输出
if [ "$changed" = true ]; then
    echo "📊 插件 repo 变化:"
    echo -e "$report"
else
    exit 0  # 静默
fi
