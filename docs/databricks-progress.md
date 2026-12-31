# Azure document lake | Progress and next checks

[Project overview](../README.md) · [Infrastructure checks](../guides/infra.md) · [Data Factory check](../adf/CheckCounts.json)

## Why four files become two documents

**What the report should count**

A team wants to know how many different documents are ready to use. Counting uploads inflates the total when someone renames a file or submits the same content twice. This exercise uses four fictional PDFs.

**Intake and review**

In the proposed Azure workflow, Data Factory coordinates the steps. A Function copies Dropbox files into Azure Data Lake Storage Gen2. Defender for Storage checks for malware. A SQL ledger records each scan and review decision. A clean scan alone does not grant approval.

**A, B and C pass review. D stays on hold.**

The baseline marks all four files clean. The reviewer holds D, so only three revisions reach the export. Extract embedded text first. Use Azure AI Document Intelligence for pages that require optical character recognition (OCR).

**Bronze   /   3 revisions**

Keep one row per approved revision. The original files and held items remain outside this table. Use the intake ledger to count holds.

**Silver   /   2 distinct documents**

A and C contain the same policy. Group matching content within the same category. B is a training document. Keep the link to each original revision for audit.

**Gold   /   2 reporting rows**

Policy has one document from two revisions. Training has one from one. A report reader should see these counts without access to the original files.

**Practice question**

If D remains clean but on hold, should it appear in Bronze? No. Scanning checks file safety. Review determines whether it can enter the report.

## What the sandbox proved

The checks below used separate temporary environments. [Review the results](evidence.md).

**Local exercise   /   Passed**

The local rehearsal used SQLite for the reporting logic and a Python Delta Lake library for table writes. It exercised recovery after Bronze and conflicting input. The later managed-volume exercise tested Spark separately.

**Azure Data Factory   /   Passed with sample records**

CheckCounts accepted a prepared baseline and blocked a pending scan result. It tested the decision logic with supplied values. No actual malware verdict or live Dropbox download was required.

**Azure deployment   /   Succeeded**

Azure reported that the temporary South Central US workspace was provisioned. This confirms the resource existed. Account setup and permission to use its APIs are separate checks.

**Browser   /   Home verified**

Entra recorded successful sign-ins. After the portal launch looped back to sign-in, opening the workspace address from Azure in regular Edge showed the expected workspace name and Home. The cause of the loop remains unconfirmed.

**API   /   Three complete passes**

An earlier workspace returned HTTP 403. A fresh sandbox had mixed results until its temporary rule settled. One user at one public IPv4 address could make read requests. The same five checks succeeded in three consecutive rounds.

**Unity Catalog   /   Read checks passed**

Azure reported Unity Catalog enabled on the new workspace. We verified the current user, workspace root, jobs list, metastore assignment and catalog list. The metastore holds catalog metadata and permissions. Job execution was outside this test.

**Cleanup   /   Verified**

The default binding was restored. The temporary rule, workspace group and managed group were verified absent. No notebook ran during that access check. This walkthrough covers the portfolio sandbox only.

## Where to check access next

**1   Locate the right workspace**

In the next authorized sandbox, open the Azure portal. Check the tenant, subscription and workspace name. Use the workspace URL shown on that resource. A deleted workspace address is historical evidence.

**2   Separate sign-in from API access**

Verify Home in the browser. Then run the read-only workspace check from the network intended for automation. A successful Entra sign-in confirms identity. The workspace can still restrict the API.

**3   Find the policy**

An existing Databricks account admin can open accounts.azuredatabricks.net and choose Security → Networking → Policies → Context-based ingress & egress control. First-time Global Administrator sign-in can grant a lasting Databricks admin role.

**4   Check which rule applies**

The default public rule covered the browser only. The temporary policy added read access for one operator from one IPv4 address. Keep shared defaults intact. Check the assignment and repeat all five reads after the policy takes effect.

**5   Verify readiness before running**

Check the current user, workspace root, jobs list, regional metastore assignment and catalog list. Stop on a denial. After access works, verify storage permissions and connectivity under the intended job identity.

**6   Prove the full pipeline**

In a separately approved test, verify actual intake, scanning, review, text extraction and hosted processing. Check the 3 → 2 → 2 results. Replay the same batch and confirm no extra rows. Verify that a report reader can read Gold only.

**7   Preserve evidence and close**

Record results and costs privately. Remove only test resources, confirm both groups are gone and check for retained catalog storage. Keep shared governance resources intact.

## Terraform rehearsal

A separate live Terraform rehearsal confirmed the Data Factory system identity and the operator binding. All 15 operator reads passed on the first run. Restore and removal were verified separately. The [next connection](../guides/infra.md#optional-data-factory-notebook-connection) needs an approved endpoint and a compatible cluster. The factory did not submit a job during that rehearsal.

## Hosted job through Data Factory

A Web activity used the factory managed identity to call the Jobs API over restricted public ingress. Its first request failed with HTTP 403. Workspace membership and job permission were present, but the factory lacked a workspace entitlement. The run list was empty. After granting workspace access to that temporary identity, we reused the same request token. One job ran on a single node.

The saved job used its configured owner to read a fictional manifest in a managed volume. Bronze kept three revisions. Silver grouped them into two documents. Gold showed one policy from two revisions and one training document from one revision. The matching replay inside the same task left each managed Delta table at version zero. We compared the exported notebook and submitted request with the [offline renderer](../demo/render_sandbox.py).

The factory only requested a run. Separate checks verified task success and table results. The [managed-volume walkthrough](../guides/managed-volume.md) covers this path. The private linked service, external storage, live intake and Gold-only reader permissions still need verification.

## Independent Studio check

A fresh factory submitted one job. The Web activity took 15 seconds and the pipeline took 23 seconds. The notebook was still pending after five minutes and later succeeded. The three tables again held 3, 2 and 2 rows. The operator verified removal of the temporary principal, ingress policy and both resource groups.

## Microsoft guidance

[Policy propagation](https://learn.microsoft.com/en-us/azure/databricks/security/network/front-end/manage-ingress-workspace#policy-propagation) · [Ingress defaults](https://learn.microsoft.com/en-us/azure/databricks/security/network/front-end/context-based-ingress) · [First workspace](https://learn.microsoft.com/en-us/azure/databricks/admin/workspace/create-workspace) · [Workspace ingress rules](https://learn.microsoft.com/en-us/azure/databricks/security/network/front-end/manage-ingress-workspace) · [First account administrator](https://learn.microsoft.com/en-us/azure/databricks/admin/admin-concepts#establish-your-first-account-admin) · [Cleanup and retention](https://learn.microsoft.com/en-us/azure/databricks/admin/workspace/delete-workspace)
