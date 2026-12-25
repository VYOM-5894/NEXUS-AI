"""One-time local migration into an empty PostgreSQL target."""

import sqlite3
import sys
from pathlib import Path
from sqlalchemy import text
from server import db


def migrate(path):
    if db.dialect.name != "postgresql":
        raise RuntimeError("Set a PostgreSQL DATABASE_URL before import")
    source = sqlite3.connect(Path(path).resolve().as_uri() + "?mode=ro", uri=True)
    source.row_factory = sqlite3.Row
    tables = ("accounts", "zones", "samples", "events", "documents")
    try:
        source.execute("begin")
        with db.begin() as target:
            target.execute(
                text(
                    "lock table accounts,zones,samples,events,documents in access exclusive mode"
                )
            )
            for table in tables:
                if target.execute(text(f"select 1 from {table} limit 1")).first():
                    raise RuntimeError("Target contains data. Import refused.")
            for table in tables:
                cursor = source.execute(f"select * from {table}")
                columns = [col[0] for col in cursor.description]
                permitted = target.execute(
                    text(f"select * from {table} limit 0")
                ).keys()
                if not set(columns).issubset(permitted):
                    raise RuntimeError("Incompatible schema")
                stmt = text(
                    f"insert into {table} ({','.join(columns)}) values ({','.join(':'+col for col in columns)})"
                )
                count = 0
                while batch := cursor.fetchmany(500):
                    target.execute(stmt, [dict(item) for item in batch])
                    count += len(batch)
                if (
                    target.execute(text(f"select count(*) from {table}")).scalar()
                    != count
                ):
                    raise RuntimeError("Row count mismatch")
                print(table, count)
    finally:
        source.close()


if __name__ == "__main__":
    migrate(sys.argv[1])
