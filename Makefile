# 唯一检查入口：引用锚点核对（文档里写的 README.md:NNN 是否真含声称的内容；
# 反向也查：文档里出现但未登记进 tools/citations.tsv 的引用默认判红）。
# 依赖：python3（stdlib）。
.PHONY: ci check citations release-files list

# 一条命令跑全部检查（ci 与 check 等价，check 是给习惯 `make check` 的人留的别名）
ci: check

check: citations release-files

citations:
	python3 tools/check_citations.py

# README 发布表里列的路径是否都存在
release-files:
	python3 tools/check_release_files.py

list:
	python3 tools/check_citations.py --list
