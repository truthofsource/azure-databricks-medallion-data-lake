# From four uploads to two documents

[Overview](../README.md) | [Reproduce the hosted test](../guides/managed-volume.md) | [Access troubleshooting](databricks-progress.md)

These checks used fictional records in disposable environments. The count check and the notebook submission ran as separate pipelines.

## 1. Check the review decisions

[CheckCounts](../adf/CheckCounts.json) filters ready and held rows. The [baseline](../adf/fixtures/baseline.json) passed with three ready and one held. The [pending example](../adf/fixtures/pending.json) left only two ready and took the Stop branch. These inputs simulate scan decisions.

## 2. Diagnose the failed submission

The factory received HTTP 403. Its identity had job permissions but lacked the workspace access entitlement. The run list was empty. After correcting that entitlement, the operator reused the original request token and verified that only one job ran.

## 3. Verify the notebook separately

A successful Web activity confirms submission. In a follow-up sandbox, Data Factory finished in 23 seconds while the task was still pending five minutes after submission. Check the Databricks run before releasing the report.

The notebook verified the input checksum. Bronze retained three revisions. Silver grouped A and C into one policy and kept B as one training document. Gold returned two categories. Checking the same writes again within the task added no Delta commits.

## 4. Rehearse interruption locally

The [local recovery test](../demo/delta_rehearsal.py) stops after Bronze, resumes Silver and Gold, then rejects a conflicting revision. Hosted interruption recovery remains untested.

## 5. Confirm cleanup

The operator checked the catalog inventory, removed temporary access and verified both Azure resource groups were absent. Billing can lag behind deletion. Check actual charges separately.
