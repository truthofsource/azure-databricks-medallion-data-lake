# Databricks notebook source
# Only for the supplied fictional files. Keep permissions on published storage read-only.
# Set this to the exact published root in the private workspace copy only.
ROOT = "REPLACE_WITH_PUBLISHED_URI"
import json, re, hashlib
fields = ["batch_id","source_id","revision","sha256","category","method"]
POLICY = "29b7a33fdd000fc5171cd0018c64db95d96028a9511a9e36a180f2831b1fd3e1"
TRAINING = "aa2643539247c60b66225dbe7b0b0dc1186703c08e5280edd00e559fab0cdd0a"
HELD = "4cb88ea5cc987e9cdb4888437ee6ec4d2525198c1c9adc9c38d45b64036efd01"
FIXTURES = {"A": POLICY, "B": TRAINING, "C": POLICY, "D": HELD}

def unique_object(pairs):
    obj = dict(pairs)
    if len(obj) != len(pairs):
        raise ValueError("Repeated JSON key")
    return obj

def validate_manifest(data, expected):
    if not re.fullmatch(r"[0-9a-f]{64}", expected) or hashlib.sha256(data).hexdigest() != expected:
        raise ValueError("Export differs from its recorded SHA-256")
    if not 0 < len(data) <= 8192:
        raise ValueError("Expected a small lab export")
    rows = [json.loads(line, object_pairs_hook=unique_object)
            for line in data.decode("utf-8").splitlines()]
    if len(rows) != 3:
        raise ValueError("Expected exactly three eligible rows")
    for row in rows:
        if not isinstance(row,dict) or set(row) != set(fields):
            raise ValueError("Unexpected fields")
        if not all(isinstance(v,str) and v.strip() for v in row.values()):
            raise ValueError("Missing or invalid value")
        if row["batch_id"] != "batch-001" or row["source_id"] not in ("A","B","C"):
            raise ValueError("Unexpected batch or source alias")
        key = row["source_id"]
        kind, method = ("training","ocr") if key=="B" else ("policy","native")
        if (row["category"],row["method"],row["sha256"]) != (kind,method,FIXTURES[key]):
            raise ValueError("The row does not match the approved fictional file")
        if not re.fullmatch("[a-zA-Z0-9_-]{1,64}",row["revision"]):
            raise ValueError("Use a short opaque revision alias")
    if {r["source_id"] for r in rows} != {"A","B","C"}:
        raise ValueError("Duplicate or missing source")
    return rows

SILVER_SQL = """
SELECT batch_id, category, sha256, COUNT(*) AS occurrences
FROM lab_bronze GROUP BY batch_id, category, sha256
"""
GOLD_SQL = """
SELECT batch_id, category, COUNT(*) AS documents, SUM(occurrences) AS source_rows
FROM lab_silver GROUP BY batch_id, category
"""

# COMMAND ----------
if __name__ != "_offline_validation_":
    if "spark" not in globals() or "dbutils" not in globals():
        raise RuntimeError("Use Databricks or run check_sample.py for offline validation")
    from pyspark.sql.types import StringType, StructType
    dbutils.widgets.text("batch_id", "batch-001")
    dbutils.widgets.text("manifest_sha256", "")
    batch = dbutils.widgets.get("batch_id")
    expected = dbutils.widgets.get("manifest_sha256")
    if batch != "batch-001" or not ROOT.startswith("abfss://"):
        raise ValueError("Set the Azure ADLS Gen2 published root and use batch-001")
    path = ROOT.rstrip("/") + "/batch-001/approved.jsonl"
    # Read the exact bytes once. The exporter must enforce the 8 KiB bound before upload.
    objects = spark.read.format("binaryFile").load(path).select("content").limit(2).collect()
    if len(objects)!=1:
        raise ValueError("Expected exactly one export")
    rows = validate_manifest(bytes(objects[0]["content"]),expected)
    schema = StructType()
    for field in fields:
        schema.add(field, StringType())


    # Write-once table pattern for this isolated one-batch schema.
    # A replay must see identical contents. Never overwrite an unrelated table.
    def save_once(layer,frame):
        target = "portfolio.docs."+layer
        if not spark.catalog.tableExists(target):
            frame.write.format("delta").mode("errorifexists").saveAsTable(target)
        existing = spark.table(target)
        if existing.dtypes!=frame.dtypes or existing.exceptAll(frame).count() or frame.exceptAll(existing).count():
            raise ValueError("Table differs from expected lab output. Stop and reconcile "+layer)
        print(layer,existing.count())
        return existing
    bronze = save_once("bronze",spark.createDataFrame(rows,schema))
    bronze.createOrReplaceTempView("lab_bronze")
    silver = save_once("silver", spark.sql(SILVER_SQL))
    silver.createOrReplaceTempView("lab_silver")
    gold = save_once("gold", spark.sql(GOLD_SQL))
    display(gold.orderBy("category"))
else:
    print("Loaded notebook rules locally. No Spark session or cloud connection.")
