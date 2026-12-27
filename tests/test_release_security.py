import unittest

from scripts.check_vulnerabilities import blocking_vulnerabilities


class VulnerabilityPolicyTests(unittest.TestCase):
    def test_critical_and_fixable_high_block(self):
        report = {"Results": [{"Vulnerabilities": [
            {"VulnerabilityID": "CVE-TEST-1", "PkgName": "pkg", "Severity": "CRITICAL"},
            {"VulnerabilityID": "CVE-TEST-2", "PkgName": "pkg", "Severity": "HIGH", "FixedVersion": "2"},
            {"VulnerabilityID": "CVE-TEST-3", "PkgName": "pkg", "Severity": "HIGH"},
            {"VulnerabilityID": "CVE-TEST-4", "PkgName": "pkg", "Severity": "MEDIUM", "FixedVersion": "2"},
        ]}]}
        self.assertEqual([r[0] for r in blocking_vulnerabilities(report)], ["CVE-TEST-1", "CVE-TEST-2"])

    def test_empty_report_fails_closed(self):
        for report in ({}, {"Results": []}, {"Results": "broken"}):
            with self.assertRaises(ValueError):
                blocking_vulnerabilities(report)
        self.assertEqual(blocking_vulnerabilities({"Results": [{"Vulnerabilities": None}]}), [])


if __name__ == "__main__":
    unittest.main()
