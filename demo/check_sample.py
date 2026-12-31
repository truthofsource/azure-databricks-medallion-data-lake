"""Offline exercise only. Never use fixture results as a scan or approval."""
from pathlib import Path
import hashlib, json, runpy
folder = Path(__file__).resolve().parent
# Exercise the same pure Python validator the notebook uses, without loading Spark.
sample=runpy.run_path(str(folder/"medallion.py"), run_name="_offline_validation_")
validate=sample["validate_manifest"]
paths=sorted((folder/"Fictional PDFs").iterdir())
expected=sample["FIXTURES"]
if [p.name for p in paths]!=[k+".pdf" for k in sorted(expected)]:
    raise ValueError("Expected only A.pdf through D.pdf")
for path in paths:
    if hashlib.sha256(path.read_bytes()).hexdigest()!=expected[path.stem]:
        raise ValueError("Changed PDF "+path.name)

data=(folder/"approved.jsonl").read_bytes()
# Fixed file hash for the distributed sample only. Cloud runs use the ledger value.
digest="96d9407b7ee4ed785051eadf0f6461a44ef6bf27c491b3f9a81811516041cb57"
rows=validate(data,digest)
def reject(value,label,recorded=None):
    body=value if isinstance(value,bytes) else json.dumps(value).encode()
    try:
        validate(body,recorded or hashlib.sha256(body).hexdigest())
    except ValueError:
        print("Rejected",label)
        return
    raise AssertionError("Unexpected acceptance of "+label)
def mutate(**changes):
    return b"\n".join(json.dumps(x).encode() for x in [dict(rows[0],**changes),*rows[1:]])
reject(data+b" ","changed bytes",digest)
reject(mutate(source_id="D"),"held alias")
reject(mutate(source_id="C"),"duplicate alias")
reject(mutate(category="other"),"wrong category")
reject(mutate(method="ocr"),"wrong extraction method")
reject(mutate(sha256="0"*64),"unrecognized file")
reject(mutate(filename="fake"),"unexpected field")
reject(mutate(batch_id="batch-002"),"wrong batch")
reject(mutate(revision=""),"missing revision")
reject(data.splitlines()[0],"incomplete batch")
reject(data.replace(b'{"batch_id":',b'{"batch_id":"test","batch_id":',1),"duplicate JSON key")
seen={}
for attempt in (1,2):
    for r in rows:
        seen[r["batch_id"],r["source_id"],r["revision"]]=r
    totals={}
    for r in seen.values():
        totals.setdefault(r['category'],[]).append(r['sha256'])
    report={k:(len(set(v)),len(v)) for k,v in totals.items()}
    if report!={"policy":(1,2),"training":(1,1)}:
        raise ValueError("Unexpected totals")
    print("Pass",attempt,"| 4 received | 1 held | 3 eligible | 2 unique",report)
