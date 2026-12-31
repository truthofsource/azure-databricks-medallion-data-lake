# Azure | Dropbox to Databricks

[Project overview](../README.md) | [Notebook](../demo/medallion.py) | [SQL checks](../checks.sql)

**Full integration path.** This guide uses external lake storage and a private Databricks linked service. For the shorter path that ran in Azure, use the [managed-volume walkthrough](managed-volume.md).

Start with the [worker and SQL setup](setup.md). Use the [four fictional PDFs](../demo/Fictional%20PDFs) in an isolated sandbox. Configure diagnostic collection separately.

## Input contract

Use A and C as two policy files with identical contents, B as the image-only training PDF and D as the held draft. Compare your exporter with the [example manifest](../demo/approved.jsonl). Sample data cannot authorize a real processing decision.

## Prepare the Azure sandbox

### Check prerequisites

Use an authorized sandbox, a Unity Catalog enabled Databricks workspace, a compatible region and a short-lived cloud login. Confirm workspace access, network paths, storage permissions and the cost of compute before starting. Pick one region for storage, OCR and compute where possible.

### Create storage

Use a dedicated resource group. Create separate storage accounts for intake and the lake. Enable hierarchical namespace on the lake, require secure transfer and disable anonymous access. Create quarantine in intake and published and analytics in the lake. The [Terraform sandbox](infra.md) creates these containers for you. Account names must be globally unique.

### Separate identities

Use separate system-assigned managed identities for the worker and the scanner. Scope Key Vault secret read to the lab connection, Blob access to its containers and database rights to the intake procedures. Restrict Data Factory to its linked services and approved notebook. Use a separate Azure Databricks access connector for published and analytics.

### Set up Dropbox

Create a scoped Dropbox app using App Folder access. Enable files.metadata.read and files.content.read. Use an approved OAuth redirect and grant offline access only if needed. For this worker, obtain offline consent and save the refresh credential in Azure Key Vault. Keep access tokens and callback details out of the repository.

### Prepare the folder

Upload only the four supplied PDFs to the app folder under /batch-001. Use manual upload so the worker needs no write scope. Verify the listing returns exactly A.pdf, B.pdf, C.pdf and D.pdf. Do not use real records.

> Create a reporting identity without access to Dropbox, quarantine, secrets or extracted text. Test an actual denied read after the fictional objects exist. A missing object is not proof of denied access.

## Record what arrived

### Create a batch ledger

Apply the [ledger schema](../sql/ledger.sql) once in a dedicated database. It tracks four fixed aliases and pins a unique source ID, revision and checksum to each. One batch row tracks OCR and publication. The worker fixes the batch name to `batch-001`. Multiple batches require a different key design and a durable change cursor.

### Build the Python worker

The [Python worker](../functions/pipeline.py) lists every page in /batch-001 and pins all four IDs and revisions in SQL before upload. It relists the small folder on retry. A continuous feed would require durable cursor management.

### Verify and store

Verify the Dropbox content hash and calculate SHA-256 over the file bytes. Create each quarantine object once. Save its ETag for conditional reads and matching scan results. An ETag identifies a particular state of the object. It is distinct from a Blob version ID.

### Connect the scanner

Enable Defender for Storage on-upload scanning for intake and subscribe to scan results through Event Grid. Match the blob URI and ETag to the saved object. Only the explicit No threats found result for those bytes can enter the approval queue. If the object changed, require a fresh verdict.

### Apply a separate review decision

Review the file hash, ETag and verdict using [the reviewer procedure](setup.md#6-run-a-supervised-batch). Approve the two policy copies and training guide. Hold the unclassified draft. The worker requires all four verdicts to be clean and all four decisions to match before extraction.

> Checkpoint. Reconcile four ledger entries against four quarantine objects. Repeat discovery and verify that no extra object was written. A successful upload does not establish that a scan passed.

## Publish only approved metadata

### Extract selectively

Use a PDF parser on clean approved revisions. A and C have selectable text. B is image-only. Check the expected identifier printed on the page. Keep D out of the parser. Do not send a document to OCR merely because the parser raised an error.

### Request OCR once

Create a Document Intelligence resource. Authorize the worker identity for the approved Read operation. Send the clean PDF bytes to prebuilt-read. Save the operation reference before polling. Read the identifier from the result in memory, then discard the returned text.

### Control retries

The worker reserves the OCR operation before submitting the scanned guide. It checks for one page and the expected text marker. SQL stores the receipt and state. Record page usage separately. Investigate an unresolved reservation before another submission.

### Build the export

Use the six keys in approved.jsonl. Privately map verified Dropbox IDs to A, B and C. Assign revision alias v1 to each pinned revision. A and C use policy and native. B uses training and ocr. Use the actual file SHA-256 for each. Exclude text, paths, real IDs and D.

### Commit the batch

Write three UTF-8 JSON lines, at most 8 KiB total, once at the path below. Replace the storage placeholder. The ledger stores the export checksum and ETag. The worker returns the row count in its ready response. Verify the count against the published file.

~~~text
abfss://published@LAKE.dfs.core.windows.net/batch-001/approved.jsonl
~~~

> Expected handoff. The ledger shows four arrivals and one hold. The exported file contains three approved rows. A and C have different source IDs and the same digest. Use the sample only for an isolated rehearsal.

## Build three Delta tables

### Connect storage

In Catalog Explorer create a storage credential for the access connector managed identity. Grant read access to published and write access to analytics using container-scoped data roles. Register the published path as a read-only external location. Give the notebook identity READ FILES there.

### Set the destination

Use an empty `docs` schema in a dedicated `portfolio` catalog with managed storage. The job needs USE CATALOG, USE SCHEMA and CREATE TABLE. It will own the three tables.

### Configure Bronze

Import [medallion.py](../demo/medallion.py) and set ROOT in the private copy to the published storage URI before `/batch-001/`. Publish passes the fixed batch name and the checksum from the worker response.

### Silver checks identity

The batch, source ID and revision distinguish a replay from a new record. Deduplicate equal content within the same category and audience. For this single-audience exercise, group on category and SHA-256 within the batch. Keep an occurrence count.

### Gold answers the business question

Group Silver by batch and category. Count unique documents and sum source occurrences. Publish only those counts. Grant readers USE CATALOG, USE SCHEMA and SELECT on Gold, with no inherited access to the other tables.

~~~sql
SELECT category, documents, source_rows
FROM portfolio.docs.gold
WHERE batch_id = 'batch-001' ORDER BY category;
~~~

> Expect policy = 1 document from 2 rows and training = 1 from 1. The held count belongs to the intake ledger. A dashboard based only on Gold cannot infer it.

## Run the workflow under supervision

### Wire the intake stage

Start [Intake](../adf/Intake.json) manually. It calls the worker once for this small folder. Check scanner results and complete the separate human review in SQL.

### Wire the publish stage

Start [Publish](../adf/Publish.json) separately. The Until loop waits between worker calls. The final gate passes only a ready response with a 64-character digest. Notebook validation checks the actual file bytes before writing Bronze.

### Check the run

Allow one active run. Confirm the worker returned `ready` and compare its checksum with `intake.progress.export_digest` using the worker identity. The pipeline reads the worker response directly. Verify terminal success and reconcile [the external-storage tables](../checks.sql) before refreshing Power BI.

### Test a replay

Start a new intentional run against the same export. Expect 3 Bronze rows, 2 Silver rows and 2 Gold rows. The notebook refuses changed inputs or different table contents. It supports only batch-001 in an isolated schema.

### Build the report

Use Power BI Desktop with the Azure Databricks connector and the SQL warehouse connection details. Import only the Gold table with a reader identity. Refresh once and stop the warehouse.

### Record the failure path

Data Factory Monitor shows activity order. Compare its run ID to the Function logs, SQL ledger and Databricks run. In Azure Monitor check failed pipeline runs and alert when an approved batch misses its deadline.

> Run the Gold query in the preceding section after the job succeeds. Verify a reader can see Gold and is denied Bronze, Silver and an existing quarantine object. Capture the denial without exposing paths or account details.

## Test the failure paths

### Missing approval

In a separate test run, withhold B. Expect the workflow to stop before OCR or export. This exercise requires exactly A, B and C. A three-row report generated from substituted files is a failure.

### Repeated or delayed events

In a mock exercise, repeat the same clean event and verify that the decision stays unchanged. A stale ETag must fail. A blocked verdict stays blocked. If a block arrives after publication, stop processing and withdraw affected reports manually.

### Timeout during processing

Record the provider operation or job run ID. On a timeout, inspect that operation first. Reuse the same submission token for a transport retry when supported. Use a fresh token for a deliberate replay. Cap polling time and route uncertain outcomes to review.

### Partial table write

Each table commits separately. If the job stops after Bronze, replay the identical export after investigating the cause. Existing tables must match before the next layer is written. Never clear shared tables to force a pass. Preserve the previous report until reconciliation succeeds.

### What to measure

Record UTC start and end times, held files, eligible rows, unique documents, OCR pages, retries and compute usage. Confirm 4 arrivals = 3 eligible + 1 held. One excess copy leaves 2 distinct contents. Missing logs do not prove success.

### When volume grows

The kit reads one tiny export on the driver. At larger scale, use distributed reads, validation by audience, checkpoints and versioned output paths. Publish each verified batch atomically to readers. Measure cost per completed batch before expanding.

> Choose a tradeoff. A supervised batch simplifies recovery and limits idle compute. A continuous service reduces delay but requires monitoring for stale inputs, failed checkpoints and unbounded retries.

## Prove the outcome and stop spending

### Reconcile usage and cost

| Cost area | What to check |
| --- | --- |
| Processing | Data Factory activities, job compute time including startup, SQL compute and any running warehouse |
| File handling | Storage capacity, transactions, malware scanning volume and OCR pages |
| Ongoing services | Retained backups, private endpoints, logging and any provisioned services left running |

Record the run IDs and UTC window privately. Compare Cost Management charges for the dedicated resource group and the Databricks managed group after billing catches up. Track shared charges separately. An empty cost query leaves the amount unknown.

### Shut down safely

Wait until processing and validation are complete. Stop scheduling. Retain only approved evidence. Drop the three dedicated managed tables if discarding the lab, then release grants and external locations. Revoke the Dropbox connection and remove disposable credentials.

### Verify the cloud bill

Stop the SQL warehouse and verify job compute has ended. Disable triggers, disconnect Event Grid and review private endpoints, storage, Defender, database and logging charges. Delete the dedicated resource group only after inspecting its members. Check managed resources separately.

## References

[Workflow](https://learn.microsoft.com/en-us/azure/data-factory/transform-data-databricks-notebook) | [Scanning](https://learn.microsoft.com/en-us/Azure/defender-for-cloud/introduction-malware-scanning) | [OCR](https://learn.microsoft.com/en-us/azure/ai-services/document-intelligence/prebuilt/read?view=doc-intel-4.0.0) | [Storage](https://learn.microsoft.com/en-us/azure/databricks/connect/unity-catalog/cloud-storage/azure-managed-identities) | [Dropbox](https://developers.dropbox.com/dbx-file-access-guide) | [Jobs API](https://docs.databricks.com/api/jobs/v2/run-now)

> A stopped job does not erase stored data or end every charge. Check the resource inventory and billing after usage posts. No production data or public release is required to complete this exercise.
