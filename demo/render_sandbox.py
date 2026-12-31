"""Render the fictional managed-volume notebook and manual ADF request offline."""
from pathlib import Path
import argparse
import hashlib
import json
import re
import uuid

def render(catalog, host, job, batch_token):
    if not re.fullmatch(r"[a-z][a-z0-9_]{2,60}", catalog):
        raise ValueError("Use a simple, dedicated sandbox catalog name")
    if not re.fullmatch(r"adb-[0-9]+\.[0-9]+\.azuredatabricks\.net", host):
        raise ValueError("Expected the Azure workspace hostname only")
    if job <= 0:
        raise ValueError("Expected a positive job ID")
    root = "/Volumes/" + catalog + "/default/published"
    src = Path(__file__).resolve().parent
    sha = hashlib.sha256((src / "approved.jsonl").read_bytes()).hexdigest()
    if sha != "96d9407b7ee4ed785051eadf0f6461a44ef6bf27c491b3f9a81811516041cb57":
        raise ValueError("Check the fixture and LF line endings")
    notebook = (src / "medallion.py").read_text(encoding="utf8")
    cat = catalog
    assert notebook.count('REPLACE_WITH_PUBLISHED_URI')==1 and notebook.count('"portfolio.docs."')==1
    notebook=notebook.replace('REPLACE_WITH_PUBLISHED_URI',root).replace('not ROOT.startswith("abfss://")','ROOT != '+repr(root)).replace('"portfolio.docs."','"'+cat+'.default."')
    assert notebook.count('    display(gold.orderBy("category"))') == 1
    notebook=notebook.replace('    display(gold.orderBy("category"))','''    results = {r.category: [int(r.documents),int(r.source_rows)] for r in gold.collect()}
    assert results == {"policy":[1,2],"training":[1,1]}
    assert (bronze.count(),silver.count(),gold.count()) == (3,2,2)
    for layer,df in [("bronze",bronze),("silver",silver),("gold",gold)]:
        save_once(layer,df)
    versions=[spark.sql("DESCRIBE HISTORY CATALOG_PLACEHOLDER.default."+layer+" LIMIT 1").first()["version"] for layer in ("bronze","silver","gold")]
    assert versions==[0,0,0]
    dbutils.notebook.exit(json.dumps(dict(counts=[3,2,2],categories=results,versions=versions)))''')
    notebook=notebook.replace('CATALOG_PLACEHOLDER',cat)
    compile(notebook,'medallion.py','exec')
    activity = {
        "name": "RunMedallion", "type": "WebActivity",
        "policy": {"timeout": "0.00:02:00", "retry": 0, "secureInput": True, "secureOutput": True},
        "typeProperties": {
            "method": "POST", "url": "https://" + host + "/api/2.2/jobs/run-now",
            "headers": {"Content-Type": "application/json"},
            "body": json.dumps({"job_id": job, "idempotency_token": uuid.UUID(batch_token).hex}),
            "authentication": {"type": "MSI", "resource": "2ff814a6-3304-4ab8-85cb-cd0e6f879c1d"},
        },
    }
    return notebook, {"properties": {"activities": [activity]}}

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("catalog")
    parser.add_argument("hostname")
    parser.add_argument("job_id", type=int)
    parser.add_argument("batch_uuid")
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    target = args.output.resolve()
    if target.is_relative_to(Path(__file__).resolve().parents[1]):
        parser.error("Keep generated workspace details outside the project")
    code, pipeline = render(args.catalog, args.hostname, args.job_id, args.batch_uuid)
    target.mkdir(exist_ok=False)
    (target / "medallion.py").write_text(code, encoding="utf8")
    (target / "MedallionProof.json").write_text(json.dumps(pipeline, indent=2), encoding="utf8")
