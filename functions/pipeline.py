"""Single-batch teaching worker. All external effects go through an adapter."""

import hashlib
import io
import json

from pypdf import PdfReader

BATCH = "batch-001"
POLICY = "29b7a33fdd000fc5171cd0018c64db95d96028a9511a9e36a180f2831b1fd3e1"
FIXTURES = {
    "A": POLICY,
    "B": "aa2643539247c60b66225dbe7b0b0dc1186703c08e5280edd00e559fab0cdd0a",
    "C": POLICY,
    "D": "4cb88ea5cc987e9cdb4888437ee6ec4d2525198c1c9adc9c38d45b64036efd01",
}
LIMIT = 1024 * 1024


def require(ok):
    if not ok:
        raise ValueError("Batch validation failed")


def sha(data):
    return hashlib.sha256(data).hexdigest()


def dropbox_hash(data):
    size = 4 * 1024 * 1024
    return sha(
        b"".join(
            hashlib.sha256(data[i : i + size]).digest()
            for i in range(0, len(data), size)
        )
    )


def discover(client):
    page = client.files_list_folder("/" + BATCH)
    files = {}
    for _ in range(10):
        for item in page.entries:
            key = item.name[:1]
            require(key in FIXTURES and key not in files and item.name == key + ".pdf")
            require(
                0 < item.size <= LIMIT and item.rev and item.id and item.content_hash
            )
            files[key] = item
        if not page.has_more:
            require(
                set(files) == set(FIXTURES) and len({x.id for x in files.values()}) == 4
            )
            return files
        page = client.files_list_folder_continue(page.cursor)
    raise ValueError("Unexpected pagination")


def download(client, key, item):
    info, response = client.files_download("rev:" + item.rev)
    try:
        data = response.content
        require((info.id, info.rev, info.size) == (item.id, item.rev, item.size))
        require(len(data) == item.size and sha(data) == FIXTURES[key])
        require(dropbox_hash(data) == item.content_hash == info.content_hash)
        return data
    finally:
        response.close()


def scan_record(event, account, topic):
    require(event["topic"].casefold() == topic.casefold())
    require(event["eventType"] == "Microsoft.Security.MalwareScanningResult")
    data = event["data"]
    prefix = f"https://{account}.blob.core.windows.net/quarantine/{BATCH}/"
    uri = data["blobUri"]
    require(uri.startswith(prefix))
    key = uri[len(prefix) :].removesuffix(".pdf")
    require(key in FIXTURES and uri == prefix + key + ".pdf")
    etag = data["eTag"].strip('"')
    require(0 < len(etag) <= 128)
    return (
        key,
        etag,
        "clean" if data["scanResultType"] == "No threats found" else "blocked",
    )


def approved(ledger):
    require(set(ledger) == set(FIXTURES))
    for k, row in ledger.items():
        require(
            row["digest"] == FIXTURES[k] and row["etag"] and row["verdict"] == "clean"
        )
        require(row["decision"] == ("hold" if k == "D" else "approve"))


def native(key, data):
    require(sha(data) == FIXTURES[key])
    reader = PdfReader(io.BytesIO(data), strict=True)
    require(len(reader.pages) == 1)
    text = reader.pages[0].extract_text().strip()
    if key == "B":
        require(not text)
    else:
        require("DEMO-A" in text)
    return text


def export():
    rows = [
        {
            "batch_id": BATCH,
            "source_id": k,
            "revision": "v1",
            "sha256": FIXTURES[k],
            "category": "training" if k == "B" else "policy",
            "method": "ocr" if k == "B" else "native",
        }
        for k in "ABC"
    ]
    return b"".join((json.dumps(r) + "\n").encode() for r in rows)


def step(api, mode):
    """Each tick performs at most one paid submission. Replays reuse the receipt."""
    if mode == "intake":
        client = api.source()
        files = discover(client)
        # Pin the entire snapshot before any upload. Re-list on retry, never skip a page.
        for k, item in sorted(files.items()):
            api.pin(k, item.id, item.rev, FIXTURES[k])
        for k, item in sorted(files.items()):
            data = download(client, k, item)
            etag = api.write_once("quarantine", k + ".pdf", data)
            api.bind(k, etag)
        return {"state": "uploaded", "count": 4}

    require(mode == "publish")
    ledger = api.read()
    approved(ledger)
    for k in "ACB":
        native(k, api.fetch(k, ledger[k]["etag"]))
    state, receipt = api.ocr_state()
    if state == "new":
        data = api.fetch("B", ledger["B"]["etag"])
        require(sha(data) == FIXTURES["B"])
        api.reserve()
        receipt = api.submit(data)
        api.record(receipt)
        return {"state": "waiting"}
    if state == "submitted":
        result = api.poll(receipt)
        if result is None:
            return {"state": "waiting"}
        require(len(result["pages"]) == 1 and "DEMO-B" in result["content"])
        api.finish(receipt)
    else:
        require(state == "verified")
    approved(api.read())
    payload = export()
    etag = api.write_once("published", "approved.jsonl", payload)
    api.ready(sha(payload), etag)
    return {"state": "ready", "manifest_sha256": sha(payload), "count": 3}
