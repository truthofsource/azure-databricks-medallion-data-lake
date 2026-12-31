# Azure sandbox with Terraform

[Overview](../README.md) | [Application setup](setup.md) | [Mock tests](../infra/stages.tftest.hcl) | [Example inputs](../infra/sandbox.tfvars.example)

Use the local demo to see how four files become two reportable documents. Use this optional configuration to review the Azure resources behind that workflow. The tests use simulated providers. No live delivery, permission or networking result is implied.

## Check the design locally

Use Terraform 1.9 or later in the 1.x series. From the repository root run the following in order. Initialization downloads the locked providers. The tests use plan mode and mocked providers.

~~~sh
cd infra
terraform init -backend=false
terraform fmt -check
terraform validate
terraform test
python -m unittest test_operator
~~~

Expect eight passes. Four check the resource combinations below. Four reject missing scanning, a missing Dropbox client ID, starting without a runtime and importing pipelines without a runtime.

## Review the cost before any deployment

| Stage | What changes | What to check |
| --- | --- | --- |
| Base | SQL Basic, vault, Document Intelligence S0, two storage accounts, Data Factory and a Databricks access connector | SQL can cost money even with no batch. The vault, database and lake have no public data path. |
| scan_path | Defender on intake, a results topic, an event subscription and two queues in a third account | Review Defender plan charges and the 1 GB monthly scanning limit. Missing results keep files waiting. |
| runtime | Two stopped Flex apps with separate host accounts, network, DNS, 13 private endpoints and two Data Factory managed endpoint requests | Private endpoints can accrue charges while both apps are stopped. Review managed network and runtime charges too. |
| start_apps | Enables both apps, adds two worker secret grants and worker subnet outbound NAT with a public IP | NAT, IP and processing may cost money even during a short test. No ingress uses that IP. |
| publish_definitions | Imports Intake and Publish into Data Factory | Configure linked services first. This creates no schedule. |

The independent workspace switch adds a Premium Databricks workspace without a cluster. Its browser endpoint can still be public. Budget for any workspace networking, compute, warehouse, OCR, storage and logging separately. No setting caps the overall bill.

## Check provider registration

Use PowerShell 7 and an authorized Azure CLI session. From infra, set LAB_SUBSCRIPTION_ID privately to the chosen subscription GUID. The [registration check](../infra/Test-LabProviders.ps1) reads provider states without printing the account or changing CLI defaults.

~~~powershell
pwsh -NoProfile -File ./Test-LabProviders.ps1 -Stage Runtime
~~~

Base checks the foundation. Scan adds Defender and Event Grid. Runtime includes both earlier stages plus the app network and hosting providers. Exit 2 means at least one required provider is pending or unknown. Use -ReportOnly for a walkthrough, never as a deployment gate. A successful result does not confirm quotas, policies, region support or permissions.

If using a shared nonproduction subscription, use a dedicated group, isolated state and a unique prefix. Provider registrations affect the entire subscription. Review existing policy assignments and inherited Defender settings first. Never reuse production data, credentials or network routes.

## Compare regions before planning

Run the [regional check](../infra/Test-LabRegions.ps1) from infra in the same PowerShell session. It compares the subscription's SQL Basic offering and Flex Consumption list with the workspace and factory region catalogs.

~~~powershell
pwsh -NoProfile -File ./Test-LabRegions.ps1
~~~

Choose a row with four true values. South Central US is the example region. Recheck it for your subscription. These results do not guarantee quota, serverless connectivity, Document Intelligence capacity or access to Unity Catalog. If the region changes before deployment, discard earlier plan selections and review a fresh plan. Never change the region on an existing environment without checking replacements.

## Model a short test

These illustrative USD rates come from the [Azure Retail Prices API](https://learn.microsoft.com/en-us/rest/api/cost-management/retail-prices/azure-retail-prices). Refresh them before a run. The example assumes two hours in South Central US with the full runtime active.

| Meter | Assumption | Subtotal |
| --- | --- | --- |
| Standard private endpoints | 13 at $0.01 per hour | $0.26 |
| Standard NAT and one static IPv4 address | $0.045 plus $0.005 per hour | $0.10 |
| SQL Basic | $0.161 per day, prorated for illustration | $0.013 |
| Defender for Storage | One standard node at $0.0134 per hour | $0.027 |
| Malware scan | Example volume of 1 GB at $0.15 per GB | $0.15 |
| Automated serverless compute | Example of 2 or 8 billable Databricks units at $0.50 each | $1 or $4 |

The two examples total about **$1.55 or $4.55 for the listed meters**. These are sensitivity examples. Neither predicts actual compute consumption. They assume an automated serverless job with an approved private lake route. If the linked service uses classic compute, price its virtual machines and Databricks units separately instead.

Add managed networking for the workspace and Data Factory, private DNS, integration runtime, orchestration, functions, storage, vault operations, data processing, logs, OCR and any reporting compute. Check billing increments and existing protection policies. Keep the run supervised and confirm teardown before treating spend as final. An idle set of 13 standard private endpoints alone costs about $94.90 over 730 hours at this rate.

## Prepare a private plan

Use an approved sandbox with the required providers already registered. Check regional service availability, quota, role assignment permissions and address overlap with 10.82.0.0/20. Review the [resource definitions](../infra/core.tf). Copy sandbox.tfvars.example to sandbox.tfvars and replace the example values. Use an existing Entra group for SQL administration. Sign in to the intended sandbox and verify the active subscription.

~~~sh
terraform plan -var-file=sandbox.tfvars
~~~

A real plan contacts Azure. Inspect the resource group, targets, changes and expected charges before applying any stage. Keep state, plans and variable files private. Use protected remote state with locking before sharing an environment. Keep the same prefix and state throughout. Retain earlier switches as you enable each stage. Turning a switch off can delete resources.

## Connect the pieces in order

1. **Review the scan route.** Use only a dedicated fictional intake account. The [Defender override](../infra/scan.tf) sets sensitive data discovery off for that account. Stop if that conflicts with policy. Intake and event storage use default deny with a trusted Azure services exception. The [scan topic](https://learn.microsoft.com/en-us/azure/defender-for-cloud/advanced-configurations-for-malware-scanning) accepts public network connections with local keys disabled. Verify Defender has permission to publish and only the intended identity can send to the queue.
2. **Prepare the runtime.** Supply the public Dropbox client ID and enable runtime with scan_path. Arrange an approved private administration and deployment path to this VNet. The template supplies no jump host or peering. Check private DNS for SQL, storage, vault, OCR and deployment endpoints. Approve the two Data Factory requests on the worker and vault after checking their origin.
3. **Prepare data access.** Follow [application setup](setup.md) for the SQL ledger, database users, Dropbox secrets and package. The worker gets container-scoped Blob Data Contributor, which includes overwrite and delete. Its create-only code does not enforce immutability. Use narrower permissions or retention controls before handling real records. Keep the scanner out of the vault.
4. **Connect Databricks.** Provide a Unity Catalog workspace, a private route to lake Blob and DFS endpoints, storage credential, external locations and grants. The connector supplies identity only. Configure the notebook and compute separately. Confirm analysts can read only the Gold report.
5. **Start under supervision.** Check both queues before enabling start_apps. A scanner can consume existing messages immediately. Confirm package deployment, the ODBC driver, role propagation, DNS and Dropbox connectivity before submitting data. NAT supplies a route, with no destination filtering. Verify the actual exit IP. If the host must run to deploy, keep queues empty and the pipelines unpublished until both packages are verified.
6. **Wire Data Factory.** Store the worker function key separately in Key Vault. Grant the factory identity read access only to that key. Configure the vault and LabWorker linked services through PrivateAzureIR and test LabDatabricks separately. Enable publish_definitions only after both application links are ready. Use one owner for the two pipelines to avoid conflicting manual imports.
7. **Prove the handoff.** Verify an authentic clean event on a harmless fictional PDF, including the queue encoding and ETag. Stop if the event never arrives or the scanner cannot process it. Follow the supervised batch in the setup guide. Confirm three Bronze rows, two Silver documents and one document in each Gold category. Replay and compare counts.

## Complete first-workspace setup

Check whether the organization already has an Azure Databricks account. A tenant without one needs an active workspace to finish [first-workspace setup](https://learn.microsoft.com/en-us/azure/databricks/admin/workspace/create-workspace#complete-account-setup-for-your-first-workspace). Azure can report a successful deployment before the workspace accepts API calls. That also applies to workspaces created by Terraform.

1. Sign in to Azure in the intended tenant as a user with write access to the workspace. Prefer the workspace creator when possible.
2. Open the resource and choose Launch Workspace. An authorized person should review the account prompts. Do not automate enrollment or acceptance of terms.
3. Wait for provisioning to finish. Launch again from Azure if the page times out. Verify the workspace opens and use a read-only API request before deploying any notebook automation.
4. If the organization needs to establish its first account administrator, follow [Microsoft's account administration instructions](https://learn.microsoft.com/en-us/azure/databricks/admin/admin-concepts#establish-your-first-account-admin). This step can grant persistent account-wide privileges. It is separate from workspace sign-in.

**If sign-in loops after setup**, open the workspace URL shown on the Azure resource in the same browser. Check the workspace name on Home. This confirms browser access only.

**If the API returns 403**, read the error before retrying. If it names an ingress network policy, ask the Databricks account administrator to check the [workspace and account rules](https://learn.microsoft.com/en-us/azure/databricks/security/network/front-end/manage-ingress-workspace) for the intended identity, network and API. Browser and API access can differ. Keep jobs stopped until the read-only check passes from the intended network.

Before teardown, check for account-level objects and retention of the default workspace catalog. Document what will remain. Never delete a shared metastore to clean up a test workspace.

## Verify the workspace before starting a job

With the subscription ID set as above, run the [workspace check](../infra/Test-LabWorkspace.ps1) from infra. Replace the example prefix with the one used for your sandbox.

~~~powershell
pwsh -NoProfile -File ./Test-LabWorkspace.ps1 -Prefix trialdoc73
~~~

Stop if provisioning is incomplete or Unity Catalog is absent. Independently verify the workspace URL, a read-only workspace API call, the intended metastore assignment and permission to use an isolated schema. Test a private read from published storage before starting the notebook.

An earlier sandbox returned HTTP 400 for an unresolved workspace ID. In a second setup run, Home opened through the direct workspace URL. All five API checks returned HTTP 403. The current-user response cited ingress policy. Azure reported the Unity Catalog flag as false, but that does not explain the denial. A fresh sandbox showed Unity Catalog enabled. After attaching a temporary read-only policy for one user and one IPv4 address, results initially varied. All five reads then passed in three consecutive rounds. The default binding was restored, the temporary policy removed and the sandbox groups verified absent. Repeat checks for the actual automation identity before relying on this path. [Review the evidence and retry sequence](../docs/databricks-progress.md).

## Optional operator API access

Use [operator.tf](../infra/operator.tf) only for this disposable workspace. Leaving `operator_access` unset makes no Databricks account changes. A targeted Azure apply created the resource group, Data Factory identity, workspace, policy and assignment. The three-round operator check passed. Terraform restored the original binding and removed the temporary policy. This exercise did not deploy the full application stack.

1. **Check the starting point.** Use Python 3.10 or later on PATH as `python`, Terraform and the Azure CLI signed in to the correct tenant and subscription. The account administrator needs permission to read users and manage workspace network policies. Keep the account ID, UPN, public IPv4, state and saved plans private. Use an isolated state and unique prefix. Do not adopt another workspace or policy.
2. **Prepare the workspace.** Set `workspace = true` in the private sandbox inputs. Complete first-time account setup before using the policy. Confirm the workspace uses `default-policy` and the lab policy name is unused. The helper checks the current binding and rejects a different custom policy. It accepts the lab policy on repeat plans. Review the default and any deny rules before proceeding.
3. **Plan the rule.** Copy the commented block in [the example](../infra/sandbox.tfvars.example) into your private file. Set the Databricks account ID, the operator's exact Databricks username and one verified public IPv4 address without a prefix. The example IP is reserved for documentation and will fail the live check. Use `mode = "attach"`. Review a fresh plan for just the lab policy and assignment. Apply only after confirming the workspace ID and the approved network. Never reuse an old plan after a policy change.
4. **Verify.** The shared policy remains untouched. The lab policy preserves the checked UI access and adds GET and HEAD access across workspace APIs for one user at one /32. Existing data permissions still apply. [Propagation can take time](https://learn.microsoft.com/en-us/azure/databricks/security/network/front-end/manage-ingress-workspace#policy-propagation). Sign in to the Azure CLI as the named operator and run the following from `infra` in PowerShell. The script makes five metadata reads per round, waits 80 seconds between rounds, and stops on a denial. Investigate failures before retrying.

~~~powershell
python ./verify_operator.py --subscription $env:LAB_SUBSCRIPTION_ID --prefix trialdoc73 --operator $env:LAB_OPERATOR_UPN
~~~

Replace the prefix with your own. Confirm the metastore and intended catalog separately. Passing the test shows operator access only. The Data Factory linked service must use a separately authorized identity and approved network path. Job submission requires write access. Do not widen this operator rule for the pipeline.

### Restore before removing

Keep the workspace, account credentials and operator inputs in place. Return to the account administrator's CLI session. Use a fresh reviewed plan at each step.

1. Set `mode = "restore"`. Apply the assignment back to `default-policy` while retaining the custom policy. Verify the saved assignment in Databricks.
2. Set `mode = "remove"`. The helper requires the default assignment. Check that the plan removes only the custom policy and the assignment's Terraform record. Apply and confirm the custom policy is absent.
3. Remove the optional input only after both resources are out of state. Confirm the baseline still applies before wider teardown.

The [assignment resource](https://registry.terraform.io/providers/databricks/databricks/latest/docs/resources/workspace_network_option) leaves the live binding unchanged on destroy. Do not skip directly to destroy or disable the workspace while the policy is attached. If the user no longer exists or a plan fails, have the account administrator verify the exact binding and restore the default in Databricks before reconciling Terraform. No automatic expiry is provided.

## Optional Data Factory notebook connection

The manual Publish pipeline calls the [BuildLayers notebook activity](../adf/Publish.json) through a linked service named `LabDatabricks`. The [optional Terraform configuration](../infra/notebook.tf) uses the factory's system-assigned identity and the existing private Azure integration runtime. It creates a managed private endpoint request and a linked service. It does not approve the endpoint, grant roles, create a cluster or run a notebook.

1. **Choose one connection owner.** Keep `notebook_cluster_id = null` when managing the linked service yourself. If a service with this name exists, reconcile ownership first. The optional path needs both `runtime` and `workspace`. Review the full plan because enabling the runtime also provisions the broader intake infrastructure.
2. **Prepare compute.** Use a dedicated cluster in the same workspace, compatible with Unity Catalog and the identity that will execute the notebook. Verify the compute policy, access mode, idle shutdown and budget. Pass the existing cluster ID only in private inputs. Running the pipeline may start that cluster and incur charges.
3. **Review connectivity.** Inspect the request from PrivateAzureIR to the workspace's `databricks_ui_api` subresource. Confirm the workspace supports inbound Private Link and approve only the expected connection. Verify resolution and access through the actual runtime. This endpoint does not give Spark access to storage.
4. **Verify the caller.** Match the factory's system-assigned identity to its Databricks service principal. Confirm the applicable private ingress rules, workspace access, notebook execution and cluster attachment rights. Deny unrelated resources. The operator's public read rule and workstation IP do not authorize the factory. Do not use a personal access token.
5. **Verify the data path.** Scope the access connector to the intended storage containers. Validate network reachability and Unity Catalog grants for the executing principal. Confirm that it can read the fictional manifest and write only the isolated output schema. A successful linked-service test does not prove either action.
6. **Run deliberately.** Leave publication off until both LabWorker and LabDatabricks are ready. Check that the notebook path and parameters match Publish, validate the ready digest and verify 3 Bronze revisions, 2 Silver documents and 2 Gold category rows. Rerun the same input and confirm no extra rows. Stop compute and account for retained storage.

The factory identity was created and verified in the isolated Terraform rehearsal. The private connection and linked service have only passed mocked plans. A separate [hosted run](managed-volume.md) used a managed volume and a Web activity over restricted public ingress. See [managed identity authentication](https://learn.microsoft.com/en-us/azure/data-factory/compute-linked-services) and [Data Factory managed private endpoints](https://learn.microsoft.com/en-us/azure/data-factory/managed-virtual-network-private-endpoint).

## Close the sandbox

Stop new runs, reconcile pending scans and OCR, and stop Databricks compute. Save redacted evidence. Revoke Dropbox consent, remove lab grants and clean up externally managed objects. Review a destroy plan using the same state and inputs before removing the dedicated sandbox.

~~~sh
terraform plan -destroy -var-file=sandbox.tfvars
~~~

This command previews deletion. After an authorized teardown verify the managed resource group, private endpoints, NAT, storage, SQL and Defender billing separately. The vault uses seven-day soft deletion. A retained name can delay rebuilding with the same prefix.
