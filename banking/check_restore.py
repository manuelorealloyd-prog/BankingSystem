import sqlite3

files = [
    "db.sqlite3",
    "backups/banking_backup_2026-12-03.sqlite3",
    "banking_restore_test.sqlite3"
]

for path in files:
    db = sqlite3.connect(path)

    tables = db.execute(
        "SELECT name FROM sqlite_master WHERE type='table' ORDER BY name"
    ).fetchall()

    print("\nDATABASE:", path)
    print("Table count:", len(tables))
    print("Tables:", [t[0] for t in tables])

    db.close()