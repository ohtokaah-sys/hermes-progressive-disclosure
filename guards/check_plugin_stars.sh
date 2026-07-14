#!/bin/bash
# check_plugin_stars.sh — 监控自己的 4 个公开 repo 的 star/issue 变化
# 无变化 → 静默退出 (exit 0, stdout empty → cron 不推送)
# 有变化 → 输出报告 (stdout → cron 推送微信)
set -e

STATE_FILE="$HOME/.hermes/state/plugin-stats.json"
REPOS=(
    "ohtokaah-sys/hermes-agent"
    "ohtokaah-sys/hermes-qing"
    "ohtokaah-sys/hermes-security-baseline"
    "ohtokaah-sys/hermes-plugin-memory-summary"
    "ohtokaah-sys/hermes-plugin-l0-safety-guard"
    "ohtokaah-sys/hermes-plugin-conclusion-anchor"
    "ohtokaah-sys/ohtokaah-sys"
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
