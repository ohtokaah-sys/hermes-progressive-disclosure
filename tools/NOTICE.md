> 本仓 tools/ 下两份文件是 vendored 副本（拷贝进来，不是引用本机路径）。
> 目的：本仓 clone 出来就能自证——CI 上没有本机任何目录也能跑 `make ci`。

## 1) tools/quality_selfcheck.py —— vendored，**已修改**

来源：本机工作区工具 `DSH_kaah/xq_monitor/xd_audit/quality_selfcheck.py`
（取用时 310 行 / 16030 字节。它不是 qing-plugins 仓的文件——同权利人内部工具，上游为工作区，
工作区里没有 LICENSE；qing-plugins 那边只有 quality_checks.py、quality_thresholds.json、quality_baseline.json。）

与来源的全部差异（`diff -u` 实测：就下面 4 处，其余逐字相同；改后 311 行 / 16165 字节——
两个数都是命令现读：`wc -l < tools/quality_selfcheck.py` 与 `stat -c%s tools/quality_selfcheck.py`，2026-12-15 取）：

1. 新增 1 行注释（在 `DEFAULT_ROOTS` 上方）：
   `# 本仓为 vendored 版：默认只扫当前目录，调用方通常显式传 --root；阈值默认取同目录那份`
2. `DEFAULT_ROOTS`：由写死的组内目录绝对路径（`["/home/<user>/<组内目录>"]`）改为 `["."]`
3. `DEFAULT_THRESHOLDS`：由写死的绝对路径（`"/home/<user>/<…>/qing-plugins/tools/quality_thresholds.json"`）
   改为 `os.path.join(os.path.dirname(os.path.abspath(__file__)), "quality_thresholds.json")`
4. 第 4 行注释两处改写：「（2026-12-11 小D 授权，改动须过评审）」→「（2026-12-11 本仓维护口径，改动须过评审）」；
   阈值来源「读 qing-plugins/tools/quality_thresholds.json」→「读**与本文件同目录**的 quality_thresholds.json」
   （中性化：与 :20 的 `DEFAULT_THRESHOLDS` 实现一致，同时去掉「小D」指向，写法与 hq 仓对齐）

为什么改上面这几处（含两处注释中性化）：公开仓不许留本机绝对路径（隐私闸 P1 判红），且 CI / 干净环境里没有那些目录。
调用方（`tools/gen_quality_baseline.py`）本来就显式传 `--root`，改默认值不影响测量结果。

权利归属与许可：该文件没有版权头，上游工作区也没有 LICENSE / COPYING，因此**无法确认许可**。
据实记：它是与 qing-plugins 同一权利人的内部工具，上游为工作区（不是 qing-plugins 仓的文件），仓内没有 LICENSE；
本仓 LICENSE（MIT）覆盖本仓自有内容，不据此为这份副本主张 MIT。
对外再分发前必须先向权利人（与 qing-plugins 同一权利人）取得授权并留痕；拿不到授权就不得随本仓一起分发——
这一条优先于本仓 LICENSE 里任何看起来可以覆盖它的表述。

## 2) tools/quality_thresholds.json —— 逐字节未改

- 来源：qing-plugins 仓 `tools/quality_thresholds.json`（阈值口径与上面那份工具配套，但文件确实来自那个仓）。
- 校验：`sha256 = bb4aad4603c3abb70d67aef61798c68144a5d672f2dd696eae55de98ba79e335`
  （`sha256sum tools/quality_thresholds.json` 应回显同一值；基线 meta.thresholds_sha256 记的就是它，
  `tests/test_quality_baseline.py` 把这个值钉死——改阈值=改口径，必须当场说明理由）
- 为什么逐字节不动：多仓同一条口径。阈值一旦各仓各改一份，"同一道闸"就名存实亡。

## 维护规则

- 升级 vendored 工具 = 重新拷贝 + 只改上面 1–4 条那几处（含两处注释中性化）+ 更新本文件记录，
  并在同一个 commit 里跑 `make baseline`（`make baseline-check` 会因此变红，属预期）。
- 不许在 vendored 副本里加本仓私有逻辑；本仓自己的测量逻辑放 `tools/gen_quality_baseline.py`。
- `tools/gen_quality_baseline.py` 默认取同目录这份副本（`QUALITY_SELFCHECK` 环境变量可覆盖），
  不许把指向本机目录的路径写成默认值。本文件是唯一例外：它必须写清来源路径，那是溯源信息，不是运行依赖。
