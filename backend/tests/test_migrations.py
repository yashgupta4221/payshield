"""The migrations must build exactly the tables and columns the models describe."""
from pathlib import Path

from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, inspect

import payshield.chargebacks.models  # noqa: F401
import payshield.payments.models  # noqa: F401
from payshield.core.database import Base

BACKEND = Path(__file__).resolve().parents[1]


def _config(url: str) -> Config:
    cfg = Config(str(BACKEND / "alembic.ini"))
    cfg.set_main_option("script_location", str(BACKEND / "migrations"))
    cfg.set_main_option("sqlalchemy.url", url)
    return cfg


def test_migrations_match_models(tmp_path):
    url = f"sqlite:///{tmp_path / 'migrated.db'}"
    command.upgrade(_config(url), "head")
    db = inspect(create_engine(url))
    for table in Base.metadata.sorted_tables:
        assert table.name in db.get_table_names(), f"migration is missing table {table.name}"
        migrated = {c["name"] for c in db.get_columns(table.name)}
        assert migrated == {c.name for c in table.columns}, f"columns differ in {table.name}"


def test_downgrade_removes_everything(tmp_path):
    url = f"sqlite:///{tmp_path / 'down.db'}"
    command.upgrade(_config(url), "head")
    command.downgrade(_config(url), "base")
    assert set(inspect(create_engine(url)).get_table_names()) <= {"alembic_version"}


def test_config_files_are_used():
    from payshield.core.config_files import feature_set, load
    from payshield.risk.cost import CostAssumptions
    from payshield.risk.evidence import SCENARIOS

    assert CostAssumptions().margin_rate == load("cost_assumptions")["fraud"]["margin_rate"]
    assert set(SCENARIOS) == set(load("merchant_scenarios"))
    numeric, categorical = feature_set("fraud", load("training")["fraud_model"]["feature_set"])
    assert "amount" in numeric and "payment_method" in categorical
