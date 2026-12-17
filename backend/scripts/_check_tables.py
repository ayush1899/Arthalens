import sqlite3
import sys

path = sys.argv[1] if len(sys.argv) > 1 else "bma_migrate.sqlite3"
conn = sqlite3.connect(path)
count = conn.execute(
    "select count(*) from sqlite_master where type='table'"
).fetchone()[0]
names = [r[0] for r in conn.execute(
    "select name from sqlite_master where type='table' order by name"
)]
print("tables (incl alembic_version):", count)
print(names)
