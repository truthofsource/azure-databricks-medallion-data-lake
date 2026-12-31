# Test a single document batch on Azure Databricks

Use a disposable workspace and a dedicated, empty workspace catalog. This exercise starts at the approved export. It skips Dropbox, scanning, OCR and external storage. The factory submits a saved job through the Jobs API. The [private linked service](../infra/notebook.tf) is a different deployment option.

## Prepare the input

1. Verify the workspace host against its Azure resource and confirm that Unity Catalog is available. In the sandbox catalog's default schema, create a managed volume named `published`. Stop if any target table or volume already exists.
2. Upload [approved.jsonl](../demo/approved.jsonl) unchanged to `/Volumes/<catalog>/default/published/batch-001/approved.jsonl`. Keep LF line endings. The notebook verifies the file hash and each fictional row.
3. Choose a private folder outside this project for generated files. Run the [offline renderer](../demo/render_sandbox.py) with your sandbox catalog and hostname. Use 1 as a temporary job ID until the job exists. Import only the notebook from this first pass. Discard the first pipeline definition. Use a new UUID for this batch and preserve it for retries. The example hostname and job ID are placeholders.

```powershell
$batch = [guid]::NewGuid().ToString()
python demo/render_sandbox.py demo_workspace adb-1234.5.azuredatabricks.net 1 $batch "$env:TEMP/doc-lake-prep"
```

## Configure the job and factory

1. Import the generated Python notebook. Make a manual notebook job with a single-node job cluster, a 15-minute job timeout, zero task retries and one concurrent run. Use dedicated access mode, a supported LTS runtime and a small regionally available VM. Check pricing and quota first. The run identity needs access to the input volume and permission to create and read managed tables in the dedicated schema.
2. Set `batch_id` to `batch-001` and `manifest_sha256` to `96d9407b7ee4ed785051eadf0f6461a44ef6bf27c491b3f9a81811516041cb57`. Confirm the task points to the right notebook. Run the renderer again with the saved job ID, same catalog, hostname and UUID, and a fresh output folder.
3. Match the system-assigned factory identity to its application ID. Check workspace membership, the [workspace access entitlement](https://learn.microsoft.com/azure/databricks/security/auth/entitlements), Jobs API ingress for that identity from the factory region and **Can Manage Run** on this job. Keep the job owner separate. Treat the ability to trigger work as privileged.
4. Using the second output folder, review the generated `MedallionProof.json` as a Data Factory pipeline resource body. Verify the URL and job ID before creating the pipeline. Trigger once. A successful Web activity confirms only that the request succeeded. Inspect the Databricks task separately. If submission is uncertain, reconcile the run list before retrying with the same token.

## Read the result

Wait for the Databricks task to succeed. Check the run identity and catalog before querying. The [external-storage SQL](../checks.sql) targets `portfolio.docs`. Here the renderer writes to the `default` schema of your selected catalog. Replace `demo_workspace` with that catalog in this read-only query.

```sql
SELECT 'bronze' AS layer, COUNT(*) AS rows_seen FROM demo_workspace.default.bronze
UNION ALL SELECT 'silver', COUNT(*) FROM demo_workspace.default.silver
UNION ALL SELECT 'gold', COUNT(*) FROM demo_workspace.default.gold;

SELECT category, documents, source_rows
FROM demo_workspace.default.gold
WHERE batch_id = 'batch-001'
ORDER BY category;
```

A SQL warehouse can incur separate charges. Stop any dedicated warehouse after verification.

Expect three Bronze revisions, two Silver documents and two Gold categories. Policy has two source rows. Training has one. The notebook rechecks the same writes in the same run and expects all three Delta versions to remain zero. This tests matching replay within one task. Reusing the same request token can return the existing run. A deliberate second run against the same tables, a hosted restart after interruption and reader isolation require separate checks.

## Close the sandbox

Confirm compute has stopped. Remove the temporary job, notebook, tables, volume, factory access and identity mapping. Verify the catalog inventory before deleting the workspace. Restore its original network binding before removing the custom policy. Confirm removal of both resource groups and review delayed charges.
