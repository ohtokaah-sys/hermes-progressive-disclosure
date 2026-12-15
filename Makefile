# 唯一检查入口：引用锚点核对（正向：登记行是否真对得上；反向：文档里的仓内引用是否都已登记）
# + README 发布表路径存在性 + 结构债基线不漂 + 真跑的单测。依赖：只有 python3 标准库（不用 pytest，不要求 pip install）。
.PHONY: ci check citations release-files test list baseline baseline-check

# 一条命令跑全部检查：citations + release-files + test（真跑单测）+ baseline-check（基线不漂），四步依次跑。
# `make check` 只是前两步（引用核对 + 发布文件表）——**不是** ci 的别名，别再把两者当等价。
# 基线漂移检查必须进 ci：否则 make baseline 重新写盘后没有任何东西能证明「数字只降不升」。
# 四步的实现收在 tools/ci_entry.py（纯标准库 Python）：Makefile 只留一行转发，
# Windows/PowerShell 上没有 make 也能跑同一个入口（`python3 tools/ci_entry.py`），判定与顺序不变。
ci:
	python3 tools/ci_entry.py

check: citations release-files

citations:
	python3 tools/check_citations.py

# README 发布表里列的路径是否都存在
release-files:
	python3 tools/check_release_files.py

# 真跑的单测：只用标准库 unittest（本仓是公开仓，clone 下来 `python3` 就能跑，不要求先装包）。
# 每个用例的「仓」都在临时目录现造，不读本机现状。
test:
	python3 -m unittest discover -s tests -v

# 重新测量结构债基线（数字只由命令产出，禁手改）
baseline:
	python3 tools/gen_quality_baseline.py

# 只比对已提交基线，不写盘：漂移 exit 1，工具不可用 exit 2
baseline-check:
	python3 tools/gen_quality_baseline.py --check

list:
	python3 tools/check_citations.py --list
