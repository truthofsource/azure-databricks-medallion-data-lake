import json
from pathlib import Path
import runpy
import unittest

render = runpy.run_path(str(Path(__file__).resolve().parents[1] / "demo/render_sandbox.py"))["render"]


class SandboxTest(unittest.TestCase):
    def test_definition(self):
        code, template = render("demo_workspace", "adb-123.4.azuredatabricks.net", 7, "1" * 32)
        compile(code, "sandbox", "exec")
        self.assertIn("/Volumes/demo_workspace/default/published", code)
        self.assertIn("versions==[0,0,0]", code)
        self.assertNotIn("portfolio.docs.", code)
        activity, = template["properties"]["activities"]
        self.assertEqual(activity["policy"]["retry"], 0)
        properties = activity["typeProperties"]
        self.assertEqual(properties["authentication"]["type"], "MSI")
        self.assertEqual(json.loads(properties["body"]), {"job_id": 7, "idempotency_token": "1" * 32})

    def test_bad_target(self):
        for arg in [("bad/name", "adb-1.2.azuredatabricks.net", 1),
                    ("demo", "example.invalid", 1),
                    ("demo", "adb-1.2.azuredatabricks.net", 0)]:
            with self.assertRaises(ValueError):
                render(*arg, "2" * 32)
