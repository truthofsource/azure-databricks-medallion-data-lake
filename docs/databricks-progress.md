# Data Pipelines and Analytics | Azure document lake

[Overview](../README.md) · [Observed results](evidence.md) · [Infrastructure](../guides/infra.md)

## Follow one document through the system

![Intake on the left and Databricks reporting on the right](../overview.svg)

A team receives four PDFs. Two are identical copies of one policy, one is a scanned training guide and one is an unclassified draft. The intake team needs to account for all four. Management needs to know how many distinct documents are ready.

| Stage | Question | Answer for the sample |
| --- | --- | --- |
| Intake ledger | What arrived and what was held? | Four arrivals, one draft held |
| Bronze | Which revisions passed review? | Three revisions, including both policy copies |
| Silver | Which documents have distinct content within their category? | One policy and one training guide |
| Gold | What should each category report? | Policy has one document from two rows. Training has one from one row. |

Gold cannot explain why the draft was held. The reviewer records that decision in SQL. The notebook receives metadata only. File text, source paths and reviewer comments stay outside the report.

## Choose the right walkthrough

| Path | Starting point | What it demonstrates |
| --- | --- | --- |
| [Local demo](../README.md#run-locally) | Fictional PDFs and prepared export | SQLite totals, repeat processing and rejected conflicts |
| [Count check](../guides/setup.md) | Four sample decisions supplied to CheckCounts | A pending scan on an approved file stops the sample. Counts alone cannot authenticate a decision. |
| [Hosted notebook](../guides/managed-volume.md) | Manually stage approved.jsonl in a Unity Catalog volume | Data Factory requests a saved job through restricted public access. Spark writes three Delta tables. |
| [Full integration](../guides/azure.md) | Start with a dedicated Dropbox app folder | Connect scanning, human review, OCR, external storage, a private linked service and a Power BI reader. End-to-end verification remains open. |

The diagram connects the two flows at the approved export. In the hosted exercise an operator supplied that file. The full integration instead writes it to Azure Data Lake Storage Gen2. No automatic copy between these storage routes is configured.

## Troubleshoot access in order

1. **Browser sign-in.** Verify the tenant and workspace URL. When the portal launch returned to sign-in, the direct workspace address opened Home. The cause of the loop was never confirmed.
2. **Operator API access.** The sandbox default policy allowed the browser but restricted API requests. Check the workspace policy assignment and the permitted source address. Wait for changes to settle. Five reads passed in three consecutive rounds for one operator.
3. **Factory identity.** Check workspace membership, the workspace access entitlement, the regional network rule and Can Manage Run on the specific job. The [403 investigation](evidence.md) explains why the first submission failed.
4. **Job identity.** The saved job runs under its configured identity. Verify access to the input volume and destination schema independently of the factory.
5. **Reader identity.** Use an existing table to verify that a report reader can query Gold and is denied Bronze and Silver. Check inherited privileges. This check is still outstanding.

## Decide when the report is ready

In the follow-up run, the Web activity took 15 seconds and the whole Data Factory pipeline took 23 seconds. The notebook was still pending after five minutes. Wait for the Databricks task to succeed, reconcile all three tables and verify the two category totals before refreshing a report.

A repeated write inside the same task left each table at version zero. The [local recovery exercise](../README.md#rehearse-delta-recovery-locally) also resumed after Bronze. A hosted interruption and restart still needs its own evidence.

## Close the exercise

The sandbox operator removed the temporary factory principal, verified the empty catalog, restored the original policy and confirmed that both Azure groups were gone. Resource deletion and billing are separate checks. [Review costs and cleanup](../guides/azure.md#prove-the-outcome-and-stop-spending) before reporting a final figure.

## Microsoft guidance


[Policy propagation](https://learn.microsoft.com/en-us/azure/databricks/security/network/front-end/manage-ingress-workspace#policy-propagation) · [Ingress defaults](https://learn.microsoft.com/en-us/azure/databricks/security/network/front-end/context-based-ingress) · [First workspace](https://learn.microsoft.com/en-us/azure/databricks/admin/workspace/create-workspace) · [Workspace ingress rules](https://learn.microsoft.com/en-us/azure/databricks/security/network/front-end/manage-ingress-workspace) · [First account administrator](https://learn.microsoft.com/en-us/azure/databricks/admin/admin-concepts#establish-your-first-account-admin) · [Cleanup and retention](https://learn.microsoft.com/en-us/azure/databricks/admin/workspace/delete-workspace)
