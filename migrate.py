import os
from pathlib import Path

import psycopg


def migrate(db):
    with db.transaction():
        db.execute("CREATE TABLE IF NOT EXISTS migrations (name text PRIMARY KEY)")
        db.execute("LOCK TABLE migrations IN EXCLUSIVE MODE")
        for path in sorted(Path(__file__).with_name("migrations").glob("*.sql")):
            if db.execute("SELECT 1 FROM migrations WHERE name=%s", (path.name,)).fetchone():
                continue
            db.execute(path.read_text(encoding="utf8"))
            db.execute("INSERT INTO migrations VALUES (%s)", (path.name,))


if __name__ == "__main__":
    with psycopg.connect(os.environ["MIGRATION_URL"]) as connection:
        migrate(connection)
    print("Migrations committed")
