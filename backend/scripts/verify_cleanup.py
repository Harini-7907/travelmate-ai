import pathlib
import sqlite3

dev_db = pathlib.Path("backend/travelmate_dev.db").resolve()
print("DEV_DB_SIZE:", dev_db.stat().st_size)
print("DEV_DB_MTIME_NS:", dev_db.stat().st_mtime_ns)

# Baseline check
BASELINE_SIZE = 200704
BASELINE_MTIME = 1795684560812225600
assert dev_db.stat().st_size == BASELINE_SIZE, f"Size mismatch! Expected {BASELINE_SIZE}, got {dev_db.stat().st_size}"
assert dev_db.stat().st_mtime_ns == BASELINE_MTIME, f"Mtime mismatch! Expected {BASELINE_MTIME}, got {dev_db.stat().st_mtime_ns}"
print("✔ PROTECTED DATABASE 100% UNTOUCHED AND VERIFIED")

# Inspect disposable DB tables
disp_db = pathlib.Path("backend/.test_runtime/milestone_8_3.sqlite3").resolve()
conn = sqlite3.connect(disp_db)
cur = conn.cursor()
cur.execute("DELETE FROM trip_invitations")
conn.commit()
cur.execute("SELECT name FROM sqlite_master WHERE type='table'")
tables = [r[0] for r in cur.fetchall()]
print("Disposable DB Tables:", tables)

for t in tables:
    cur.execute(f"SELECT count(*) FROM {t}")
    print(f"  {t}: {cur.fetchone()[0]}")

conn.close()
