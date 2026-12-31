"""Read only the account policy and binding. Return no credentials or policy bodies."""
import ipaddress
import json
import shutil
import subprocess
import sys
import uuid


def validate(query, baseline, binding):
    if str(binding["workspace_id"]) != query["workspace_id"]:
        raise ValueError("Unexpected workspace")
    allowed = {"default-policy"}
    if query["mode"] != "remove":
        allowed.add(query["policy"])
    if binding["network_policy_id"] not in allowed:
        raise ValueError("Unexpected assignment. Restore the original binding before removing the policy.")
    if query["mode"] == "attach":
        address = ipaddress.IPv4Address(query["ipv4"])
        if not address.is_global or address.is_multicast:
            raise ValueError("Expected one public IPv4 address")
        public = baseline["ingress"]["public_access"]
        rules = public.get("allow_rules", [])
        if (baseline["network_policy_id"] != "default-policy"
                or baseline["account_id"].lower() != query["account_id"].lower()
                or public["restriction_mode"] != "RESTRICTED_ACCESS"
                or len(rules) != 1
                or rules[0].get("origin") != {"all_ip_ranges": True}
                or rules[0].get("destination") != {"workspace_ui": {"all_destinations": True}}
                or set(rules[0]) - {"origin", "destination", "label"}):
            raise ValueError("Default differs from the tested UI-only policy. Review it first.")
    return {"checked": "true"}


def main():
    query = json.load(sys.stdin)
    account = str(uuid.UUID(query["account_id"]))
    workspace = int(query["workspace_id"])
    if workspace < 1:
        raise ValueError("Invalid workspace ID")

    def read(path):
        endpoint = f"https://accounts.azuredatabricks.net/api/2.0/accounts/{account}/{path}"
        result = subprocess.run(
            [shutil.which("az") or "az", "rest", "--method", "get", "--resource",
             "2ff814a6-3304-4ab8-85cb-cd0e6f879c1d", "--url", endpoint,
             "--output", "json", "--only-show-errors"],
            capture_output=True, timeout=45, check=True)
        return json.loads(result.stdout)

    binding = read(f"workspaces/{workspace}/network")
    baseline = read("network-policies/default-policy") if query["mode"] == "attach" else {}
    print(json.dumps(validate(query, baseline, binding)))


if __name__ == "__main__":
    try:
        main()
    except (subprocess.SubprocessError, OSError, KeyError, TypeError, json.JSONDecodeError):
        sys.exit("Could not verify the Databricks account policy and binding. Check Azure CLI access.")
    except ValueError as exc:
        sys.exit(str(exc))
