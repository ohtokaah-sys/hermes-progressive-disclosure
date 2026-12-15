"""测试套件清单锁：discover 到的测试文件集合必须与下面的硬清单逐字一致。

为什么要有这条：`make test` 用 discover，删掉/改名一个测试文件之后 CI 仍然全绿——
「少跑测试」是不出声的绿。这里把集合钉死，删或加都必须改这份清单（改清单=改口径，评审必看）。
清单含本文件自己。
跑法：`make test` 或 `python3 -m unittest discover -s tests -v`
"""
from __future__ import annotations

import unittest
from pathlib import Path

TESTS_DIR = Path(__file__).resolve().parent

# 硬清单：本目录下应当被 discover 到的全部测试文件（只列文件名，顺序固定便于 diff）。
EXPECTED_TEST_MODULES = [
    "test_check_citations.py",
    "test_check_release_files.py",
    "test_ci_entry.py",
    "test_ci_entry_contract.py",
    "test_quality_baseline.py",
    "test_suite_manifest.py",
]


class SuiteManifestCase(unittest.TestCase):
    def test_discovered_test_files_match_manifest(self) -> None:
        found = sorted(p.name for p in TESTS_DIR.glob("test_*.py"))
        self.assertEqual(found, EXPECTED_TEST_MODULES,
                         "测试文件集合与清单不一致（删了/改了名/新加了但没登记都算）")

    def test_manifest_files_all_importable_suites(self) -> None:
        """清单里的每个文件都必须真被 discover 加载到至少一个用例，不许有空壳文件。"""
        suite = unittest.defaultTestLoader.discover(str(TESTS_DIR), pattern="test_*.py")
        loaded_ids: list[str] = []

        def walk(s):
            for item in s:
                if isinstance(item, unittest.TestSuite):
                    walk(item)
                else:
                    loaded_ids.append(item.id())

        walk(suite)
        for name in EXPECTED_TEST_MODULES:
            stem = name[:-3]  # 去掉 .py
            hits = [i for i in loaded_ids if i.startswith(f"{stem}.") or f".{stem}." in i]
            self.assertTrue(hits, f"{name} 没贡献任何可执行用例（空文件/加载失败）")


if __name__ == "__main__":
    unittest.main()
