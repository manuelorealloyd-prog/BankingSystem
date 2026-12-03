import sqlite3

database = "backups/banking_backup_2026-12-03.sqlite3"

connection = sqlite3.connect(database)

integrity = connection.execute("PRAGMA integrity_check").fetchone()[0]
tables = connection.execute(
    "SELECT COUNT(*) FROM sqlite_master WHERE type='table'"
).fetchone()[0]

print("Integrity:", integrity)
print("Tables:", tables)

connection.close()