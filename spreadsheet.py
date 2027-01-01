"""Exercise the spreadsheet UDF without loading the project's model clients."""
import ast
from pathlib import Path
import runpy
import sys
from types import ModuleType

import pytest

source = Path("src/palimpzest")
constants = ModuleType("palimpzest.constants")
for entry in ast.parse((source / "constants.py").read_text()).body:
    if isinstance(entry, ast.Assign) and any(
        getattr(target, "id", None) == "MAX_ROWS" for target in entry.targets
    ):
        constants.MAX_ROWS = ast.literal_eval(entry.value)
sys.modules[constants.__name__] = constants
udfs = ModuleType("palimpzest.utils.udfs")
udfs.__dict__.update(runpy.run_path(str(source / "utils/udfs.py")))
sys.modules["palimpzest.utils.udfs"] = udfs
sys.exit(pytest.main(["--noconftest", "-q", "tests/pytest/test_spreadsheet_udfs.py"]))
