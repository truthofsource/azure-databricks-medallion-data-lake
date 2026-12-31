"""Deploy twice with distinct system identities and a different APP_ROLE."""

import json
import os

import azure.functions as func
from adapters import Azure, account
from pipeline import BATCH, require, scan_record, step

app = func.FunctionApp()
role = os.environ["APP_ROLE"]

if role == "worker":

    @app.route(route="batch", methods=["POST"], auth_level=func.AuthLevel.FUNCTION)
    def batch(req: func.HttpRequest) -> func.HttpResponse:
        try:
            body = req.get_json()
            require(
                body
                in (
                    {"batch_id": BATCH, "mode": "intake"},
                    {"batch_id": BATCH, "mode": "publish"},
                )
            )
        except (ValueError, TypeError):
            return func.HttpResponse(
                '{"state":"invalid"}', status_code=400, mimetype="application/json"
            )
        try:
            answer = step(Azure(), body["mode"])
            answer.setdefault("manifest_sha256", "")
            return func.HttpResponse(json.dumps(answer), mimetype="application/json")
        except Exception:
            return func.HttpResponse(
                '{"state":"stopped"}', status_code=409, mimetype="application/json"
            )
elif role == "scanner":

    @app.queue_trigger(
        arg_name="message", queue_name="scan-results", connection="ScanQueue"
    )
    def scan(message: func.QueueMessage):
        try:
            values = scan_record(
                json.loads(message.get_body()),
                account("INTAKE_ACCOUNT"),
                os.environ["SCAN_TOPIC"],
            )
            Azure().scan(*values)
        except Exception:
            raise RuntimeError("Scan event not reconciled") from None
else:
    raise RuntimeError("Unknown APP_ROLE")
