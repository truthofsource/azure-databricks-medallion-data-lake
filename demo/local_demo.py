"""Rehearse a single approved batch in SQLite with no cloud dependencies."""
import hashlib
import runpy
import sqlite3
from pathlib import Path

HERE = Path(__file__).resolve().parent
contract = runpy.run_path(str(HERE / "medallion.py"), run_name="_offline_validation_")
EXPECTED = "96d9407b7ee4ed785051eadf0f6461a44ef6bf27c491b3f9a81811516041cb57"


def load(db, payload, expected):
    """Reject conflicts before updating either reporting layer."""
    rows = contract["validate_manifest"](payload, expected)
    with db:
        db.execute("""CREATE TABLE IF NOT EXISTS bronze (
            batch_id TEXT, source_id TEXT, revision TEXT, sha256 TEXT,
            category TEXT, method TEXT, PRIMARY KEY(batch_id, source_id, revision))""")
        db.executemany("""INSERT INTO bronze VALUES
            (:batch_id,:source_id,:revision,:sha256,:category,:method)
            ON CONFLICT(batch_id,source_id,revision) DO NOTHING""", rows)
        current = db.execute("SELECT * FROM bronze ORDER BY source_id").fetchall()
        proposed = sorted(tuple(r[k] for k in contract["fields"]) for r in rows)
        if current != proposed:
            raise ValueError("Conflicting replay of batch-001")
        db.execute("CREATE VIEW IF NOT EXISTS lab_bronze AS SELECT * FROM bronze")
        db.execute("CREATE VIEW IF NOT EXISTS silver AS " + contract["SILVER_SQL"])
        db.execute("CREATE VIEW IF NOT EXISTS lab_silver AS SELECT * FROM silver")
        db.execute("CREATE VIEW IF NOT EXISTS gold AS " + contract["GOLD_SQL"])
        return db.execute("SELECT * FROM gold ORDER BY category").fetchall()


def main():
    for label, digest in contract["FIXTURES"].items():
        path = HERE / "Fictional PDFs" / (label + ".pdf")
        if hashlib.sha256(path.read_bytes()).hexdigest() != digest:
            raise ValueError("Unexpected bytes in " + path.name)
    payload = (HERE / "approved.jsonl").read_bytes()
    db = sqlite3.connect(":memory:")
    try:
        for run in (1, 2):
            report = load(db, payload, EXPECTED)
            counts = [db.execute("SELECT count(*) FROM " + t).fetchone()[0]
                      for t in ("bronze", "silver", "gold")]
            if counts != [3, 2, 2] or report != [
                ("batch-001", "policy", 1, 2), ("batch-001", "training", 1, 1)
            ]:
                raise ValueError("Unexpected layer totals")
            print(f"Run {run} | Bronze 3 | Silver 2 | Gold 2")
        for _, category, documents, source_rows in report:
            print(f"{category} | documents {documents} | source rows {source_rows}")
    finally:
        db.close()


if __name__ == "__main__":
    main()
