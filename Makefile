# 唯一检查入口：引用锚点核对（文档里写的 README.md:NNN 是否真含声称的内容）。
# 依赖：python3（stdlib）。
.PHONY: citations list

citations:
	python3 tools/check_citations.py

list:
	python3 tools/check_citations.py --list
