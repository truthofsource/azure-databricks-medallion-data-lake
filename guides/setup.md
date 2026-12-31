# Azure setup and verification

[Overview](../README.md) | [Architecture walkthrough](azure.md) | [Function entry points](../functions/function_app.py)

The repository contains application code and Data Factory definitions. Use the [Terraform sandbox guide](infra.md) to plan the isolated resources. No resource, identity, Dropbox consent or cloud job is created by these tests. Use only the four supplied PDFs. This build intentionally accepts one fixed batch.

## 1. Test before connecting

From the repository root, create and activate a Python 3.12 virtual environment. On Windows use the first activation line. On Bash use the second.

~~~sh
python -m venv .venv
.venv\Scripts\Activate.ps1
source .venv/bin/activate
~~~

~~~sh
python -m pip install -r functions/requirements.txt
python -m unittest discover -s tests -v
python -m unittest discover -s demo -v
python demo/check_sample.py
python demo/local_demo.py
~~~

The tests parse real fictional PDFs with pypdf. Dropbox, the storage service, scan delivery, SQL, paid OCR and Databricks execution are simulated or inspected locally. Test data never provides a live verdict. The exporter must match the supplied JSON lines byte for byte. The offline tests and the hosted managed-volume exercise use the fixed fictional export checksum. The full intake workflow passes the checksum of its generated export.

## 2. Prepare the two identities and SQL

Use the Azure guide to prepare storage, a dedicated database, Key Vault, Document Intelligence, Databricks and Data Factory. Use separate Function Apps for the worker and scanner, each with a system-assigned managed identity and independent host storage. Use an Azure Functions v4 Python 3.12 runtime with Microsoft ODBC Driver 18 installed. Check the driver is available before deploying. This example uses public Azure DNS suffixes and requires a permitted network path to each service.

Run [ledger.sql](../sql/ledger.sql) once in a new lab database with a client that recognizes GO. As the database administrator create contained Entra users for the two identities and a separate human reviewer group. Replace all three example display names.

~~~sql
CREATE USER [lab-worker] FROM EXTERNAL PROVIDER;
CREATE USER [lab-scanner] FROM EXTERNAL PROVIDER;
CREATE USER [lab-reviewers] FROM EXTERNAL PROVIDER;
ALTER ROLE lake_worker ADD MEMBER [lab-worker];
ALTER ROLE lake_scanner ADD MEMBER [lab-scanner];
ALTER ROLE lake_reviewer ADD MEMBER [lab-reviewers];
~~~

Do not grant direct table writes or membership in multiple roles. Test as each identity. The worker must be denied intake.review and intake.scan. The reviewer must be denied intake.advance. The scanner must be denied intake.review. Stop on any unexpected success.

## 3. Configure the Function Apps

Deploy only the contents of functions/ to each app with host.json at its root. Install dependencies by remote build or a compatible prebuilt package. Set APP_ROLE before startup. Do not put any credentials in source control.

- Both apps need SQL_SERVER (short name), SQL_DATABASE and INTAKE_ACCOUNT (storage account name).
- Worker only. Set APP_ROLE to worker, LAKE_ACCOUNT to the ADLS account name, VAULT_NAME to the vault name, DROPBOX_APP_KEY to the app client ID and DOCUMENT_RESOURCE to the custom subdomain label of the Document Intelligence resource.
- Scanner only. Set APP_ROLE to scanner, SCAN_TOPIC to the exact Event Grid topic resource ID and ScanQueue__queueServiceUri to the HTTPS queue service endpoint.
- Store the lab Dropbox app secret and offline refresh token in the vault as dropbox-secret and dropbox-refresh. Grant the worker secret read on these two secrets only.
- Give the worker read and create permissions on quarantine and published. Use dedicated containers, limit overwrite and deletion, and monitor changes. Application create-only requests alone cannot prevent another principal from replacing an object.
- Allow the worker to invoke Read on the dedicated Document Intelligence resource using managed identity. Use a custom subdomain. Only B should reach this service.
- Require authenticated, restricted ingress to the worker. The HTTP trigger also requires a function key. Keep it in a protected Data Factory linked service backed by Key Vault. Restrict callers and do not share the key with reviewers or analysts.

## 4. Route trusted scan results

Enable on-upload malware scanning for the intake account. Route only Microsoft.Security.MalwareScanningResult events for that account through a dedicated Event Grid topic to a separate Storage queue named scan-results. Use Event Grid schema, one JSON object per message and no base64 wrapping to match host.json. Confirm the actual delivery encoding with a harmless test before proceeding.

Restrict publishing to the scan service and queue sending to Event Grid. The scanner identity needs queue read/process access and permission for its poison queue. Neither the worker nor a reviewer may send messages. The topic field checks routing and cannot authenticate a sender by itself.

The scanner compares the URI and ETag to the pinned upload. A result arriving before the SQL binding may need a queue retry. Investigate scan-results-poison, mismatched ETags and missing verdicts. Never manufacture a clean event. The ledger keeps a blocked result sticky. A late block after publication requires a manual stop, access review and withdrawal of the affected output.

## 5. Connect Data Factory

Create the Azure Function linked service LabWorker. For LabDatabricks, choose either the [optional Terraform connection](infra.md#optional-data-factory-notebook-connection) or a manually managed linked service. Configure authorized connectivity and compute separately. Use Terraform to publish the definitions or manually import the [Intake](../adf/Intake.json) and [Publish](../adf/Publish.json) definitions in Data Factory authoring and validate all references before publishing in your sandbox. They are individual pipeline definitions, not an ARM deployment.

Import [medallion.py](../demo/medallion.py) to /Shared/document-lab/medallion in a restricted workspace. In that private copy set ROOT to the published container URI from the Azure guide. Check permissions on the notebook, job identity and empty portfolio.docs schema. No schedule is required.

## Optional Data Factory rehearsal

The [CheckCounts pipeline](../adf/CheckCounts.json) can run in a separate sandbox factory without linked services. Create a pipeline named CheckCounts using its properties, publish only this pipeline and run it manually twice. Use the rows array from each parameter file. No trigger is needed.

- [Baseline](../adf/fixtures/baseline.json) should produce three ready rows and one hold. The pipeline succeeds.
- [One pending scan](../adf/fixtures/pending.json) should produce two ready rows and one hold. Require a failed Stop activity with BatchMismatch. A different failure needs investigation.

The exercise checks aggregate counts on fictional inputs. It cannot prove the identity of a file, enforce a real scan, authenticate a reviewer or launch a notebook. Never use its parameters as an approval record. The main Terraform switch imports Intake and Publish only.

## 6. Run a supervised batch

1. Manually start Intake. Expect an uploaded response for four files. This small HTTP operation must finish within the configured timeout. After a timeout inspect the ledger before replay. The worker lists the entire fixed folder again and rejects changed revisions.
2. As the reviewer, run `SELECT alias, digest, etag, verdict, decision FROM intake.status ORDER BY alias`. Verify four aliases, the expected file hashes, matching ETags and clean verdicts. Use the parameterized procedure below once per file. Approve the two policies and training guide (A, B and C). Hold the draft (D). Supply a reason and confirm each decision in the view. The source revision and review reason are stored in the underlying table and are unavailable through this view. Escalate any discrepancy to the database administrator.
3. Start Publish. The first successful call reserves B and saves an OCR operation ID. Data Factory waits between calls and stops on failure or timeout. Only a ready response with a digest can reach the notebook. An outstanding reserved state requires manual reconciliation. There is no automatic second paid submission.
4. Compare [checks.sql](../checks.sql) with the recorded counts. Confirm the report reader can query only Gold. Replay Publish against unchanged data and verify no duplicate rows or second OCR submission. Save redacted evidence.

~~~sql
EXEC intake.review @k=@alias, @etag=@inspected_etag,
  @digest=@inspected_digest, @decision=@choice, @reason=@review_note;
~~~

## 7. Investigate and clean up

A generic HTTP 409 protects private details. Inspect the last successful stage and UTC timestamps in the restricted ledger and the Function and pipeline run IDs. Never attach raw source data to an issue. If OCR was submitted but the receipt was lost, stop. Verify the provider operation with an authorized operator before any further attempt.

This is a single supervised exercise. It has no automated response to a late verdict, multi-batch scheduler or distributed transaction across SQL, storage and Delta. Stop runs first, check for pending scans and outstanding OCR, then follow the cleanup section of the Azure guide. Verify remaining storage, network and workspace costs.
