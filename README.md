# Dropbox to Azure Databricks | Medallion Document Lake

![Four fictional files enter review. One stays on hold and three approved revisions become two distinct documents.](overview.svg)

[Run locally](#run-locally) | [Azure results](docs/evidence.md) | [Editable diagram](overview.drawio)

## Business problem

A team needs a reliable count of documents ready for staff use. Four uploads include a renamed copy and a draft awaiting review. Counting all four would double the number of distinct documents available.

## The solution

Track each revision for audit, group matching content within each category and report the totals. The intake ledger explains what was held. The report shows how many distinct documents are ready.

## What was built

- **Tested in Azure.** Data Factory submitted a Databricks job using its managed identity. The job read a fictional [approved export](demo/approved.jsonl) from a managed volume and wrote three Delta tables. A separate [count check](adf/CheckCounts.json) blocked a batch with a pending scan.
- **Tested locally.** The Python demo checks duplicates and conflicting retries. A separate recovery exercise resumes after the first table is written.
- **Prepared for integration.** The [intake](adf/Intake.json) and [publication](adf/Publish.json) pipelines connect [Functions](functions/function_app.py) with a [review ledger](sql/ledger.sql). Live Dropbox collection, malware scanning, OCR, private connectivity and Power BI access still need an end-to-end test.

## Run locally

Use Python 3.10 or newer. Download the repository or clone it, then open its root folder. No cloud account or additional Python packages are required.

```sh
cd demo
python check_sample.py
python local_demo.py
python -m unittest -v
```

Use `python3` if needed. The checker deliberately rejects eleven invalid exports. The demo uses an in-memory database that disappears when the process exits.

## Proof it works

| Layer | What happens | Expected result on both runs |
| --- | --- | --- |
| Bronze | Keep each approved revision | 3 rows for A, B and C |
| Silver | Group equal content within each category | 2 documents because A and C match |
| Gold | Count documents and original rows by category | Policy 1 from 2 rows, training 1 from 1 row |

D is held in the scenario and absent from the sample export. The report cannot infer how many files were held. That count comes from the intake record.

The hosted job returned the same counts. A second check inside the task left all three tables at their first version. [See the failed permission check, the fix and the successful run](docs/evidence.md).

## Tools Used and What They Do

| Tool | Job |
| --- | --- |
| Azure Data Factory | Check sample decisions and submit the saved notebook job. |
| Azure Functions and Azure SQL | Copy files and record separate scan and review decisions in the intake design. |
| Defender for Storage and Azure AI Document Intelligence | Check file safety and extract text from scanned pages in the proposed workflow. |
| [Terraform](infra/versions.tf) | Plan Azure resources and test the deployment switches locally. |
| [Python and SQLite](demo/local_demo.py) | Rehearse the report without cloud charges. |
| [PySpark and Delta Lake](demo/medallion.py) | Write and compare the three Delta tables. |
| Unity Catalog | Limit reporting access to Gold in the proposed deployment. |
| [SQL checks](checks.sql) | Reconcile the tables after a Databricks run. |

## Rehearse Delta recovery locally

Use a separate Python 3.12 virtual environment for this optional [Delta Lake exercise](demo/delta_rehearsal.py).

~~~sh
python -m pip install -r demo/requirements-delta.txt
python demo/delta_rehearsal.py
~~~

The exercise stops after Bronze, resumes the remaining tables and rejects a conflicting revision. Each table should stay at version 0, its first commit. The tables live in a temporary folder and are removed on exit.

Both local exercises run the notebook's Silver and Gold SQL in SQLite. The recovery exercise uses the Python Delta Lake library for real table writes and reads. A separate Spark run used Unity Catalog managed storage. The external Azure storage route still needs a hosted test.

## Build on Azure

**Reproduce the hosted test.** Follow the [managed-volume guide](guides/managed-volume.md) to stage the approved export, submit one job and verify the output. Budget for compute and remove the sandbox when finished.

**Extend it to live intake.** Start with the [worker tests](guides/setup.md), review the [Terraform plan](guides/infra.md) and follow the [Azure build guide](guides/azure.md). Use only the [fictional PDFs](demo/Fictional%20PDFs). Require an independent scan verdict and reviewer approval before extraction.

## Limits and recovery

The notebook targets one isolated schema and one small batch. It can resume a partial run against the same export. If the export or existing table differs, stop and reconcile the source before retrying. The three tables commit independently.

For larger volumes, replace the small in-memory comparison with distributed validation, track revisions across batches and isolate audiences before grouping identical documents. The Azure guide includes cleanup steps and evidence to collect before claiming a live deployment.
