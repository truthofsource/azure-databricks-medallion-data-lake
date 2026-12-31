import unittest
from copy import deepcopy
from check_binding import validate
from verify_operator import check

QUERY = dict(workspace_id="123", mode="attach", policy="lab-demo-operator",
             account_id="test", ipv4="8.8.8.8")
BINDING = dict(workspace_id=123, network_policy_id="default-policy")
BASE = dict(network_policy_id="default-policy", account_id="test",
            ingress=dict(public_access=dict(restriction_mode="RESTRICTED_ACCESS",
                         allow_rules=[dict(origin=dict(all_ip_ranges=True),
                                           destination=dict(workspace_ui=dict(all_destinations=True)))])))
SUB = "11111111-1111-1111-1111-111111111111"


class OperatorTests(unittest.TestCase):
    def test_baseline(self):
        self.assertEqual(validate(QUERY, BASE, BINDING), {"checked": "true"})

    def test_custom_binding(self):
        with self.assertRaises(ValueError):
            validate(QUERY, BASE, dict(BINDING, network_policy_id="another-policy"))

    def test_remove_requires_restored_binding(self):
        with self.assertRaises(ValueError):
            validate(dict(QUERY, mode="remove"), BASE, dict(BINDING, network_policy_id=QUERY["policy"]))

    def test_no_identity_expansion(self):
        data = deepcopy(BASE)
        data["ingress"]["public_access"]["allow_rules"][0]["authentication"] = {"identity_type": "IDENTITY_TYPE_ALL_USERS"}
        with self.assertRaises(ValueError):
            validate(QUERY, data, BINDING)

    def test_reject_private_ranges(self):
        for address in ["10.1.2.3", "192.0.2.3", "1.2.3.4/16", "224.1.1.1"]:
            with self.assertRaises(ValueError):
                validate(dict(QUERY, ipv4=address), BASE, BINDING)

    def simulate(self, host="adb-123.4.azuredatabricks.net", operator="reader@example.com", fail_at=None):
        calls = []
        def read(url, resource, sub):
            calls.append(url)
            if len(calls) == fail_at:
                raise PermissionError
            if len(calls) == 1:
                return dict(id="/" + url.split(".com/")[1].split("?")[0],
                            properties=dict(provisioningState="Succeeded", isUcEnabled=True,
                                            workspaceId=123, workspaceUrl=host))
            return [dict(id=1, userName="reader@example.com"), dict(object_type="DIRECTORY"),
                    {}, dict(metastore_id=1), dict(catalogs=[{}])][(len(calls)-2) % 5]
        check(SUB, "trialdoc73", operator, read, lambda _: None)
        self.assertEqual(len(calls), 16)

    def test_three_rounds(self):
        self.simulate()

    def test_wrong_host(self):
        with self.assertRaises(ValueError):
            self.simulate(host="adb-123.4.azuredatabricks.net.example.com")

    def test_wrong_operator(self):
        with self.assertRaises(ValueError):
            self.simulate(operator="other@example.com")

    def test_intermittent_denial(self):
        with self.assertRaises(PermissionError):
            self.simulate(fail_at=14)
