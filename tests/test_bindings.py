"""Check trigger separation, safe responses and ADF/worker contracts offline."""

import importlib
import json
import os
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

import azure.functions as func

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "functions"))


class EdgeTests(unittest.TestCase):
    def app(self, role):
        with patch.dict(os.environ, {"APP_ROLE": role}):
            sys.modules.pop("function_app", None)
            return importlib.import_module("function_app")

    def test_separate_entrypoints(self):
        for role, name in [("worker", "batch"), ("scanner", "scan")]:
            module = self.app(role)
            self.assertEqual(
                [f.get_function_name() for f in module.app.get_functions()], [name]
            )

    def test_no_role_fails(self):
        with self.assertRaises(RuntimeError):
            self.app("invalid")

    def test_invalid_batch(self):
        module = self.app("worker")
        with patch.object(module, "Azure") as api:
            result = module.batch(
                func.HttpRequest("POST", "https://example.invalid", body=b"{}")
            )
            self.assertEqual(result.status_code, 400)
            api.assert_not_called()

    def test_cloud_failure_redacted(self):
        module = self.app("worker")
        request = func.HttpRequest(
            "POST",
            "https://example.invalid",
            body=b'{"mode":"publish","batch_id":"batch-001"}',
        )
        with patch.object(module, "Azure", side_effect=RuntimeError("private detail")):
            result = module.batch(request)
            self.assertEqual(result.status_code, 409)
            self.assertEqual(json.loads(result.get_body()), {"state": "stopped"})

    def test_adf_requests(self):
        module = self.app("worker")
        for mode in ("intake", "publish"):
            doc = json.loads((ROOT / "adf" / (mode.title() + ".json")).read_text())
            activities = doc["properties"]["activities"]
            if mode == "publish":
                self.assertEqual(activities[0]["type"], "Until")
                gate = activities[1]["typeProperties"]
                self.assertIn("ready", gate["expression"]["value"])
                self.assertEqual(gate["ifFalseActivities"][0]["type"], "Fail")
                params = gate["ifTrueActivities"][0]["typeProperties"]["baseParameters"]
                self.assertEqual(set(params), {"batch_id", "manifest_sha256"})
                step = activities[0]["typeProperties"]["activities"][1]
            else:
                step = activities[0]
            self.assertEqual(step["policy"]["retry"], 0)
            body = step["typeProperties"]["body"].encode()
            with (
                patch.object(module, "Azure"),
                patch.object(module, "step", return_value={"state": "waiting"}) as task,
            ):
                result = module.batch(
                    func.HttpRequest("POST", "https://example.invalid", body=body)
                )
                self.assertEqual(result.status_code, 200)
                self.assertEqual(task.call_args.args[1], mode)
                self.assertEqual(json.loads(result.get_body())["manifest_sha256"], "")
