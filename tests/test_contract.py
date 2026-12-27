"""The image test run executes the shared HTTP contract.

id: ADR-0004
"""

import importlib
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from shared.contract_test import ContractTests  # noqa: E402


class ContractModuleNameTests(unittest.TestCase):
    def test_make_test_changed_can_import_the_contract_tests_by_name(self):
        """id: ADR-0004"""
        module = importlib.import_module(ContractTests.__module__)
        self.assertIs(module.ContractTests, ContractTests)
