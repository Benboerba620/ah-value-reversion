import copy
import sys
from pathlib import Path

import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from avr.config import Config, load  # noqa: E402

FIX = Path(__file__).resolve().parent / "fixtures"


@pytest.fixture
def cfg(tmp_path):
    base = load()
    return Config(rules=copy.deepcopy(base.rules), settings=copy.deepcopy(base.settings), root=tmp_path, config_dir=base.config_dir)


def series(dates, values):
    return pd.DataFrame({"date": pd.to_datetime(dates), "value": values})


def weekly(start, n, values):
    return pd.DataFrame({"date": pd.date_range(start, periods=n, freq="7D"), "value": values})
