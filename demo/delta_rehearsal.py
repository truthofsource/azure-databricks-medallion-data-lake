"""Local Delta Lake rehearsal. No Azure credentials, external tables or network required."""
import hashlib
import sqlite3
from tempfile import TemporaryDirectory
from pathlib import Path

import pyarrow as pa
from deltalake import DeltaTable, write_deltalake
from local_demo import HERE, EXPECTED, contract


def save_once(path, proposed):
    if not path.exists():
        write_deltalake(str(path), proposed, mode="error")
    table = DeltaTable(str(path))
    actual = table.to_pyarrow_table(engine="datafusion")
    # DataFusion returns Arrow view columns. Normalize string storage before sorting.
    if actual.column_names != proposed.column_names:
        raise ValueError(f"Unexpected columns in {path.name}")
    for left, right in zip(actual.schema, proposed.schema):
        if left.type != right.type and not (
            pa.types.is_string_view(left.type) and pa.types.is_string(right.type)
        ):
            raise ValueError(f"Unexpected type for {left.name}: {left.type}")
    actual = actual.cast(proposed.schema)
    keys = [(key, "ascending") for key in proposed.column_names]
    if not actual.sort_by(keys).equals(proposed.sort_by(keys)):
        raise ValueError(f"Conflicting replay at {path.name}")
    print(f"  {path.name:7}  rows={len(actual)}  Delta version={table.version()}")
    return actual


def transform(db, source, layer, query):
    name = "lab_" + layer
    cols = ", ".join(source.column_names)
    db.execute(f"CREATE TABLE {name} ({cols})")
    markers = ", ".join(":" + col for col in source.column_names)
    db.executemany(f"INSERT INTO {name} VALUES ({markers})", source.to_pylist())
    return pa.Table.from_pylist([dict(row) for row in db.execute(query)])


def process(root, data, digest, stop_after_bronze=False):
    rows = contract["validate_manifest"](data, digest)
    bronze = save_once(root / "bronze", pa.Table.from_pylist(
        [{key: r[key] for key in contract["fields"]} for r in rows]
    ))
    if stop_after_bronze:
        return
    db = sqlite3.connect(":memory:")
    db.row_factory = sqlite3.Row
    try:
        silver = save_once(root / "silver", transform(db, bronze, "bronze", contract["SILVER_SQL"]))
        gold = save_once(root / "gold", transform(db, silver, "silver", contract["GOLD_SQL"]))
        return gold.sort_by([("category", "ascending")]).to_pylist()
    finally:
        db.close()


def main():
    data = (HERE / "approved.jsonl").read_bytes()
    expected = [
        dict(batch_id="batch-001", category="policy", documents=1, source_rows=2),
        dict(batch_id="batch-001", category="training", documents=1, source_rows=1),
    ]
    with TemporaryDirectory() as folder:
        root = Path(folder)
        print("1. Simulate a stop after the first Delta commit")
        process(root, data, EXPECTED, stop_after_bronze=True)
        if (root / "silver").exists() or (root / "gold").exists():
            raise RuntimeError("Unexpected downstream commit")
        for label in ("2. Resume from Bronze", "3. Replay the same export"):
            print(label)
            if process(root, data, EXPECTED) != expected:
                raise RuntimeError("Unexpected report")
        print("4. Change one revision and supply its new digest")
        changed = data.replace(b'"v1"', b'"v2"', 1)
        try:
            process(root, changed, hashlib.sha256(changed).hexdigest())
        except ValueError as exc:
            if str(exc) != "Conflicting replay at bronze":
                raise
            print("  Rejected:", exc)
        else:
            raise RuntimeError("Conflicting replay accepted")
        for name in ("bronze", "silver", "gold"):
            if DeltaTable(str(root / name)).version() != 0:
                raise RuntimeError("Extra Delta commit detected")
        print("PASS  No duplicate commits. Temporary tables are removed on exit.")


if __name__ == "__main__":
    main()
