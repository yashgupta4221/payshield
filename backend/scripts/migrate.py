"""Bring the database up to date. Runs automatically before the API starts.

* new, empty database      -> run every migration
* database made BEFORE we used Alembic (tables exist, no version yet)
                           -> mark it as version 0001, then run newer migrations
* already managed          -> run only the migrations it is missing
"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from alembic import command  # noqa: E402
from alembic.config import Config  # noqa: E402
from sqlalchemy import inspect  # noqa: E402

import payshield.chargebacks.models  # noqa: E402,F401
import payshield.payments.models  # noqa: E402,F401
from payshield.core.database import Base, engine  # noqa: E402

config = Config(str(ROOT / "alembic.ini"))
config.set_main_option("script_location", str(ROOT / "migrations"))
tables = set(inspect(engine).get_table_names())

if "alembic_version" not in tables and "payments" in tables:
    print("Existing database without migration history: marking it as revision 0001")
    Base.metadata.create_all(bind=engine)     # adds any table that was still missing
    command.stamp(config, "0001")

command.upgrade(config, "head")
print("Database is up to date")
