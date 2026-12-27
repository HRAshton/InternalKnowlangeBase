"""Fail closed on missing/malformed Trivy results, critical or fixable high CVEs."""
import argparse
import json
from pathlib import Path


def blocking_vulnerabilities(report):
    results = report.get("Results")
    if not isinstance(results, list) or not results:
        raise ValueError("Missing Trivy results")
    blockers = []
    for result in results:
        vulnerabilities = result.get("Vulnerabilities") or []
        if not isinstance(vulnerabilities, list):
            raise ValueError("Invalid vulnerability list")
        for vuln in vulnerabilities:
            severity = vuln["Severity"]
            if severity == "CRITICAL" or (severity == "HIGH" and vuln.get("FixedVersion")):
                blockers.append((vuln["VulnerabilityID"], vuln["PkgName"], severity))
    return blockers


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("report", type=Path)
    args = parser.parse_args()
    blockers = blocking_vulnerabilities(json.loads(args.report.read_text()))
    for ident, package, severity in blockers:
        print(f"{severity}: {ident} ({package})")
    if blockers:
        raise SystemExit(1)
    print("Image vulnerability gate passed; full report includes non-blocking findings.")


if __name__ == "__main__":
    main()
