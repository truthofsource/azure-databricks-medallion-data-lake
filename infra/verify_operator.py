"""Operator smoke test. Reads metadata only. Does not submit a notebook."""
import argparse
import json
import re
import shutil
import subprocess
import sys
import time
import uuid

RESOURCE = "2ff814a6-3304-4ab8-85cb-cd0e6f879c1d"


def get(url, resource, subscription):
    result = subprocess.run(
        [shutil.which("az") or "az", "rest", "--method", "get", "--resource", resource,
         "--url", url, "--subscription", subscription, "--only-show-errors", "-o", "json"],
        timeout=60, capture_output=True, check=True)
    return json.loads(result.stdout)


def check(subscription, prefix, upn, read=get, wait=time.sleep):
    sub = str(uuid.UUID(subscription))
    if not re.fullmatch("[a-z][a-z0-9]{6,12}", prefix):
        raise ValueError("Invalid sandbox prefix")
    arm = "https://management.azure.com/"
    path = (f"subscriptions/{sub}/resourceGroups/rg-{prefix}/providers/"
            f"Microsoft.Databricks/workspaces/{prefix}-workspace")
    workspace = read(arm + path + "?api-version=2026-01-01", arm, sub)
    if workspace["id"].lower() != "/" + path.lower():
        raise ValueError("Unexpected resource")
    w = workspace["properties"]
    host = w["workspaceUrl"]
    if (w["provisioningState"] != "Succeeded" or w.get("isUcEnabled") is not True
            or not re.fullmatch(r"adb-[0-9]+\.[0-9]+\.azuredatabricks\.net", host)
            or host.split(".")[0] != "adb-" + str(w["workspaceId"])):
        raise ValueError("Verify workspace hostname, provisioning and Unity Catalog")
    checks = [
        ("operator", "2.0/preview/scim/v2/Me",
         lambda r: r.get("id") and r["userName"].casefold() == upn.casefold()),
        ("workspace", "2.0/workspace/get-status?path=/", lambda r: r.get("object_type") == "DIRECTORY"),
        ("jobs", "2.2/jobs/list?limit=1", lambda r: isinstance(r.get("jobs", []), list)),
        ("metastore", "2.1/unity-catalog/current-metastore-assignment", lambda r: r.get("metastore_id")),
        ("catalogs", "2.1/unity-catalog/catalogs", lambda r: bool(r.get("catalogs"))),
    ]
    for turn in range(1, 4):
        print(f"Round {turn}", flush=True)
        for label, endpoint, valid in checks:
            print(f"Reading {label}", flush=True)
            result = read(f"https://{host}/api/{endpoint}", RESOURCE, sub)
            if not isinstance(result, dict) or "error_code" in result or not valid(result):
                raise ValueError("Unexpected response")
        if turn < 3:
            wait(80)
    print("All 15 operator reads passed. Verify automation and storage separately.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--subscription", required=True)
    parser.add_argument("--prefix", required=True)
    parser.add_argument("--operator", required=True)
    args = parser.parse_args()
    try:
        check(args.subscription, args.prefix, args.operator)
    except (ValueError, TypeError, KeyError, AttributeError, OSError, subprocess.SubprocessError):
        sys.exit("Hold. Check the last step, Azure CLI identity, assignment and policy propagation.")
