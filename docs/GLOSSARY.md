# 术语表 · Glossary

本仓正文里反复出现的词，按「一句话定义 / 在哪见的 / 最容易混淆的邻近词」三栏钉死。定义以本仓与相邻仓的实际用法为准，不引外部教科书口径。

> 阅读约定：`本仓` = `hermes-progressive-disclosure`；`相邻仓` = 代码闸仓（plugins）、能力地图仓（capability forest）、快照仓（profile）。
> 标 ⚠️ 的词是本仓最容易被人按日常语感误读的词。

| 词 | 一句话定义 | 在哪见的 | 易混点 |
|:--|:--|:--|:--|
| 闸 gate | 拦在动作之前、由代码而非文字执行的检查点；判错时按「不许过」处理 | `guards/`、plugins 仓 `packages/*-gate` | 不是「规则」本身。写在 SOUL 里的句子只是规则，没有闸就等于没有执法者 |
| 判据 judge | 把「什么算违例」收敛成机器可判的规则表；同一套判据换谁来跑，结论都一样 | plugins 仓 `packages/claim-verify-gate/`（`__init__.py` + `scripts/claim_verify_gate.py`，`plugin.yaml` 声明钩子） | 判据 ≠ 判官的主观意见。判官可以换，判据必须可复算 |
| golden | 冻结的输入/输出快照，用来证明改动前后行为没漂 | plugins 仓 `tests/golden/`（含 `loader.py`、`run_matrix.py`） | 不是「标准答案」。它只保证「没变」，不保证「对」 |
| fail-closed | 检查自身出错（异常、超时、解析失败）时判「拦」，宁可误拦；且必须出声、不能静默放行 | plugins 仓 `README.md:40`；`docs/ARCH-guard-protocol.md:53`（异常 ⇒ `block`，`rule_id="ADAPTER-ERROR"`） | 与 fail-open 相对。本仓凡涉及删除/外发/凭据，一律 fail-closed |
| fail-open | 检查出错时判「放行」；只在可回退、损失可忽略处允许，且必须逐闸声明 | 同上，逐闸声明 | 不是「偷懒」，是显式选择；未声明的一律按 closed 处理 |
| grandfather | 存量文件超限时登记进基线（`tools/quality_baseline.json`），只许降不许升；新增文件没有基线可依，直接按新阈值判 | plugins 仓 `docs/CODE_QUALITY.md:50` | 不是「豁免」。豁免是永久跳过，grandfather 是「带着欠账往下走，且欠账只能减」 |
| conformance | 两个包之间的接口/行为一致性验收（A 的实现要满足 B 声明的契约） | plugins 仓 `docs/ARCH-guard-protocol.md`、`tests/conformance/` | 不是「单元测试通过」。单测各自绿，契约仍可能对不上 |
| verdict | 闸的裁决词，词表只有三个：allow / warn / block，不允许第四种 | plugins 仓 `docs/ARCH-guard-protocol.md:19` | 别自造「建议」「忽略」——判词一多，红绿语义就散了 |
| shadow | 闸的三档运行态之一：off（不跑）/ shadow（只记账放行、写 `shadow_block`）/ live（真拦）；safety 类闸被禁止写成 shadow/off | plugins 仓 `packages/injection-guard/mode.py:52-76`、`packages/l0-safety-guard/checks/pre_tool.py:304-305` | shadow ≠ 没上线。它在跑、在记账、在积累误报率，只是不阻断 |
| 压缩守卫 / 约束存活检查 | 压缩前后逐键核对「该活的约束还活着」的机械检查 | 本仓 `README.md:127`（summary 逐条核对 `USER_CONSTRAINTS.yaml` 的约束条目，缺则补）+ `templates/MEMORY_CONSTRAINTS.txt` | 不是「压缩率检查」。压得更狠但丢一条约束，就算失败 |
| 证据锚点 | 一句断言后面跟的 `文件:行号`，读者可据此复核 | 全仓通用；能力地图仓每页必备 | ⚠️ 锚点存在 ≠ 断言成立。行号错位在本仓出现过，需逐条核内容而非只核路径 |
| 脱敏声明 | 每份公开文档首屏那句「本文件为脱敏公开版，部分能力无法复现，脱敏可能造成信息损失」 | 各仓 README / INDEX 首屏 | 不是免责话术，是可核验的边界：它承诺的是「一条能力都没删」，删的是可识别细节 |
| 公开边界 | 四段式边界表：公开什么 / 不公开什么 / 可复现什么 / 不可复现什么 | 各仓 README 顶部 | ⚠️ 与「脱敏声明」不同层：声明讲处理方式，边界讲读者能拿它干什么、拿不到什么 |
| 不可复现 | 依赖私有宪法、单机账目或私有实现，外部读者按本仓材料无法重现的那部分结论 | 各仓边界段末行 | 不是「没做」。是「做了但证据链在私有侧」，两者在审计里待遇完全不同 |

## 术语之外的两条写作规则

1. **一个词只留一个意思**。同一份文档里 `闸` 不混用 `守门 / 检查 / 拦截`；`判据` 不混用 `规则 / 策略`。
2. **新词入表再使用**。正文第一次出现表外术语时，要么改用表内词，要么先在本表加一行——否则三份仓文档会各自漂出不同口径。
