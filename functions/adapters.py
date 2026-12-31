"""Managed-identity adapters for the isolated public Azure lab."""

import os
import re
import struct
from contextlib import closing
from urllib.parse import urlsplit

import dropbox
import pyodbc
import requests
from azure.core import MatchConditions
from azure.core.exceptions import ResourceExistsError
from azure.identity import ManagedIdentityCredential
from azure.keyvault.secrets import SecretClient
from azure.storage.blob import BlobClient
from pipeline import BATCH, LIMIT, require

env = os.environ
OCR_PATH = "/documentintelligence/documentModels/prebuilt-read"


def account(name):
    value = env[name]
    require(re.fullmatch("[a-z0-9]{3,24}", value))
    return value


class Azure:
    def __init__(self):
        self.identity = ManagedIdentityCredential()

    def sql(self, statement, *args, rows=False):
        server = env["SQL_SERVER"]
        database = env["SQL_DATABASE"]
        require(
            re.fullmatch("[a-z0-9-]+", server)
            and re.fullmatch("[a-zA-Z0-9_-]+", database)
        )
        raw = self.identity.get_token(
            "https://database.windows.net/.default"
        ).token.encode("utf-16-le")
        token = struct.pack("<I", len(raw)) + raw
        connection = pyodbc.connect(
            f"Driver={{ODBC Driver 18 for SQL Server}};Server=tcp:{server}.database.windows.net,1433;"
            f"Database={database};Encrypt=yes;TrustServerCertificate=no;",
            attrs_before={1256: token},
            autocommit=True,
            timeout=10,
        )
        with closing(connection):
            connection.timeout = 15
            cursor = connection.cursor().execute(statement, *args)
            return cursor.fetchall() if rows else None

    def source(self):
        vault = env["VAULT_NAME"]
        require(re.fullmatch("[a-zA-Z0-9-]+", vault))
        kv = SecretClient(f"https://{vault}.vault.azure.net", self.identity)
        return dropbox.Dropbox(
            oauth2_refresh_token=kv.get_secret("dropbox-refresh").value,
            app_key=env["DROPBOX_APP_KEY"],
            app_secret=kv.get_secret("dropbox-secret").value,
            timeout=12,
            max_retries_on_error=1,
            max_retries_on_rate_limit=0,
        )

    def pin(self, *args):
        self.sql("EXEC intake.pin ?,?,?,?", *args)

    def bind(self, *args):
        self.sql("EXEC intake.bind_blob ?,?", *args)

    def scan(self, *args):
        self.sql("EXEC intake.scan ?,?,?", *args)

    def read(self):
        return {
            r.alias: {
                "digest": r.digest,
                "etag": r.etag,
                "verdict": r.verdict,
                "decision": r.decision,
            }
            for r in self.sql("SELECT * FROM intake.status", rows=True)
        }

    def ocr_state(self):
        return tuple(self.sql("SELECT ocr,receipt FROM intake.progress", rows=True)[0])

    def reserve(self):
        self.sql("EXEC intake.advance 'reserve'")

    def record(self, receipt):
        self.sql("EXEC intake.advance 'record',?", receipt)

    def finish(self, receipt):
        self.sql("EXEC intake.advance 'finish',?", receipt)

    def ready(self, digest, etag):
        self.sql("EXEC intake.advance 'ready',?,?", digest, etag)

    def blob(self, container, filename):
        name = account(
            "INTAKE_ACCOUNT" if container == "quarantine" else "LAKE_ACCOUNT"
        )
        return BlobClient(
            f"https://{name}.blob.core.windows.net",
            container,
            f"{BATCH}/{filename}",
            credential=self.identity,
        )

    def write_once(self, container, filename, data):
        with self.blob(container, filename) as blob:
            try:
                blob.upload_blob(data, overwrite=False)
            except ResourceExistsError:
                pass
            props = blob.get_blob_properties()
            require(props.size == len(data))
            stored = blob.download_blob(
                etag=props.etag, match_condition=MatchConditions.IfNotModified
            ).readall()
            require(stored == data)
            return props.etag.strip('"')

    def fetch(self, key, etag):
        with self.blob("quarantine", key + ".pdf") as blob:
            return blob.download_blob(
                etag='"' + etag + '"',
                match_condition=MatchConditions.IfNotModified,
                offset=0,
                length=LIMIT + 1,
            ).readall()

    def ocr_url(self):
        name = env["DOCUMENT_RESOURCE"]
        require(re.fullmatch("[a-zA-Z0-9-]+", name))
        return f"https://{name}.cognitiveservices.azure.com" + OCR_PATH

    def headers(self):
        token = self.identity.get_token(
            "https://cognitiveservices.azure.com/.default"
        ).token
        return {"Authorization": "Bearer " + token}

    def submit(self, data):
        url = self.ocr_url()
        response = requests.post(
            url + ":analyze?api-version=2024-11-30",
            data=data,
            headers={**self.headers(), "Content-Type": "application/pdf"},
            timeout=20,
            allow_redirects=False,
        )
        require(response.status_code == 202)
        location = urlsplit(response.headers["Operation-Location"])
        require(location.scheme == "https" and location.netloc == urlsplit(url).netloc)
        receipt = location.path.rsplit("/", 1)[-1]
        require(re.fullmatch("[a-zA-Z0-9-]{1,128}", receipt))
        return receipt

    def poll(self, receipt):
        require(re.fullmatch("[a-zA-Z0-9-]{1,128}", receipt))
        url = self.ocr_url() + "/analyzeResults/" + receipt + "?api-version=2024-11-30"
        response = requests.get(
            url, headers=self.headers(), timeout=15, allow_redirects=False
        )
        require(response.status_code == 200)
        body = response.json()
        if body["status"] in ("notStarted", "running"):
            return None
        require(body["status"] == "succeeded")
        return body["analyzeResult"]
