"""No network or credentials. Exercise the worker on the actual four fictional PDFs."""

import runpy
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace as NS
from unittest.mock import Mock, patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "functions"))
from adapters import Azure
from pipeline import FIXTURES, dropbox_hash, scan_record, sha, step


class Lab:
    def __init__(self):
        self.rows = {}
        self.objects = {}
        self.stage = ("new", None)
        self.calls = 0
        self.docs = {
            k: (ROOT / f"demo/Fictional PDFs/{k}.pdf").read_bytes() for k in FIXTURES
        }
        self.meta = {
            k: NS(
                id="file" + k,
                name=k + ".pdf",
                rev=k + "1",
                size=len(v),
                content_hash=dropbox_hash(v),
            )
            for k, v in self.docs.items()
        }

    def source(self):
        return self

    def files_list_folder(self, path):
        assert path == "/batch-001"
        return NS(entries=list(self.meta.values())[:2], has_more=True, cursor="next")

    def files_list_folder_continue(self, cursor):
        assert cursor == "next"
        return NS(entries=list(self.meta.values())[2:], has_more=False)

    def files_download(self, ref):
        assert ref.startswith("rev:")
        k = ref[4]
        return self.meta[k], NS(content=self.docs[k], close=lambda: None)

    def pin(self, k, i, r, h):
        prior = self.rows.setdefault(
            k,
            {
                "id": i,
                "rev": r,
                "digest": h,
                "etag": None,
                "verdict": None,
                "decision": None,
            },
        )
        if (prior["id"], prior["rev"], prior["digest"]) != (i, r, h):
            raise ValueError("Snapshot changed")

    def write_once(self, container, path, data):
        if self.objects.setdefault((container, path), data) != data:
            raise ValueError("Conflict")
        return sha(data)

    def bind(self, k, etag):
        self.rows[k]["etag"] = etag

    def fetch(self, k, etag):
        assert k != "D" and self.rows[k]["etag"] == etag
        return self.objects["quarantine", k + ".pdf"]

    def read(self):
        return self.rows

    def review(self):
        for k, r in self.rows.items():
            r.update(verdict="clean", decision="hold" if k == "D" else "approve")

    def ocr_state(self):
        return self.stage

    def reserve(self):
        assert self.stage == ("new", None)
        self.stage = ("reserved", None)

    def submit(self, body):
        assert body == self.docs["B"]
        self.calls += 1
        return "job"

    def record(self, receipt):
        self.stage = ("submitted", receipt)

    def poll(self, receipt):
        assert receipt == "job"
        return {"pages": [{}], "content": "DEMO-B"}

    def finish(self, receipt):
        self.stage = ("verified", receipt)

    def ready(self, digest, etag):
        assert digest == etag


class WorkerTests(unittest.TestCase):
    def setUp(self):
        self.lab = Lab()
        self.assertEqual(step(self.lab, "intake")["count"], 4)

    def test_replay_through_report(self):
        step(self.lab, "intake")
        self.assertEqual(len(self.lab.objects), 4)
        self.lab.review()
        self.assertEqual(step(self.lab, "publish"), {"state": "waiting"})
        with patch.object(self.lab, "poll", return_value=None):
            self.assertEqual(step(self.lab, "publish"), {"state": "waiting"})
        report = step(self.lab, "publish")
        self.assertEqual(step(self.lab, "publish"), report)
        self.assertEqual(self.lab.calls, 1)
        payload = self.lab.objects["published", "approved.jsonl"]
        self.assertEqual(payload, (ROOT / "demo/approved.jsonl").read_bytes())
        validate = runpy.run_path(
            str(ROOT / "demo/medallion.py"), run_name="_offline_validation_"
        )["validate_manifest"]
        self.assertEqual(len(validate(payload, report["manifest_sha256"])), 3)

    def test_missing_or_bad_review(self):
        for key, value in [
            ("verdict", None),
            ("verdict", "blocked"),
            ("decision", None),
            ("decision", "hold"),
        ]:
            self.lab.review()
            self.lab.rows["B"][key] = value
            with self.assertRaises(ValueError):
                step(self.lab, "publish")
        self.assertEqual(self.lab.calls, 0)

    def test_no_automatic_second_submission(self):
        self.lab.review()
        with patch.object(self.lab, "submit", side_effect=TimeoutError) as submit:
            with self.assertRaises(TimeoutError):
                step(self.lab, "publish")
            with self.assertRaises(ValueError):
                step(self.lab, "publish")
            submit.assert_called_once()

    def test_stale_preparation(self):
        self.lab.review()
        step(self.lab, "publish")
        self.lab.rows["A"]["verdict"] = "blocked"
        with self.assertRaises(ValueError):
            step(self.lab, "publish")
        self.assertEqual(len(self.lab.objects), 4)

    def test_wrong_ocr(self):
        self.lab.review()
        step(self.lab, "publish")
        with (
            patch.object(
                self.lab, "poll", return_value={"content": "DEMO-D", "pages": [{}]}
            ),
            self.assertRaises(ValueError),
        ):
            step(self.lab, "publish")

    def test_source_replaced(self):
        self.lab.meta["A"].rev = "A2"
        with self.assertRaises(ValueError):
            step(self.lab, "intake")

    def test_bad_download(self):
        self.lab.meta["A"].content_hash = "0" * 64
        with self.assertRaises(ValueError):
            step(self.lab, "intake")

    def test_unexpected_extra_file(self):
        self.lab.meta["X"] = NS(name="other.pdf")
        with self.assertRaises(ValueError):
            step(self.lab, "intake")

    def test_quarantine_corruption(self):
        self.lab.review()
        self.lab.objects["quarantine", "A.pdf"] = b"altered"
        with self.assertRaises(ValueError):
            step(self.lab, "publish")
        self.assertEqual(self.lab.calls, 0)

    def test_scan_boundary(self):
        event = {
            "topic": "lab",
            "eventType": "Microsoft.Security.MalwareScanningResult",
            "data": {
                "blobUri": "https://sandbox.blob.core.windows.net/quarantine/batch-001/B.pdf",
                "eTag": "old",
                "scanResultType": "No threats found",
            },
        }
        self.assertEqual(scan_record(event, "sandbox", "lab"), ("B", "old", "clean"))
        with self.assertRaises(ValueError):
            scan_record(event, "other", "lab")
        with self.assertRaises(ValueError):
            scan_record(event, "sandbox", "other")
        event["data"]["scanResultType"] = "Error"
        self.assertEqual(scan_record(event, "sandbox", "lab")[2], "blocked")

    def test_stale_etag_uses_if_match(self):
        api = Azure()
        blob = Mock()
        blob.download_blob.side_effect = ValueError("stale")
        with patch.object(api, "blob") as b:
            b.return_value.__enter__.return_value = blob
            with self.assertRaises(ValueError):
                api.fetch("B", "old")
            self.assertEqual(blob.download_blob.call_args.kwargs["etag"], '"old"')
            self.assertEqual(
                blob.download_blob.call_args.kwargs["match_condition"].name,
                "IfNotModified",
            )
