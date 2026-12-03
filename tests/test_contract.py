"""The image test run executes the shared HTTP contract.

id: ADR-0004
"""

import importlib.util
from pathlib import Path

_PATH = Path(__file__).resolve().parents[1] / "shared" / "contract_test.py"
_SPEC = importlib.util.spec_from_file_location("shared_contract_test", _PATH)
_MODULE = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(_MODULE)

ContractTests = _MODULE.ContractTests
