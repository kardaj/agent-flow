"""Opt-in, real pinned-scanner acceptance; never validate credentials with providers."""

from __future__ import annotations

import collections
import json
import os
import shutil
import subprocess
from pathlib import Path

import pytest

from agent_flow.gate_records import versioned_record

FIXTURES = Path(__file__).parent / "fixtures/gate-records"


def test_pinned_scanner_removes_original_false_positives_and_keeps_credential_contexts_detectable(
    tmp_path: Path,
) -> None:
    binary = os.environ.get("BETTERLEAKS_BIN")
    if not binary:
        pytest.skip("Set BETTERLEAKS_BIN to Betterleaks 1.8.1 to execute the real scanner acceptance check")
    assert subprocess.run([binary, "version"], capture_output=True, text=True, check=True).stdout.strip() == "1.8.1"
    corpus = tmp_path / "corpus"
    corpus.mkdir()
    stored = json.loads((FIXTURES / "fingerprints.json").read_bytes())
    original = {key: value for key, value in stored.items() if key != "schema_version"}
    original["workspace_files"] = {path: entry["sha256"] for path, entry in stored["workspace_files"].items()}
    (corpus / "stored-source-fixture.json").write_bytes((FIXTURES / "fingerprints.json").read_bytes())
    (corpus / "legacy.json").write_text(json.dumps(original, indent=2, sort_keys=True) + "\n")
    migrated = versioned_record(original)
    migrated["workspace_files"].update({"@head": {"git_commit": "fa1995edf303931b9097b5aad76732fb8f9d7038"}})
    (corpus / "versioned.json").write_text(json.dumps(migrated, indent=2, sort_keys=True) + "\n")
    # These control values are the same verified non-secret fingerprints, placed
    # in credential contexts. They are not provider credentials or altered hashes.
    digest = original["workspace_files"]["pipeline_ctl/api.py"]
    vendor = original["workspace_files"]["infra/newrelic.ini"]
    for name, record in (("legacy-credentials.json", original), ("versioned-credentials.json", migrated)):
        (corpus / name).write_text(
            json.dumps({**record, "api_key": digest, "newrelic_user_api_id": vendor}, indent=2, sort_keys=True) + "\n"
        )
    (corpus / "application.py").write_text(f'api_key = "{digest}"\n')
    (corpus / "application.ini").write_text(f'newrelic_user_api_id = "{vendor}"\n')
    report = tmp_path / "report.json"
    command = [
        binary,
        "dir",
        str(corpus),
        "--config",
        str(FIXTURES / "qucit-betterleaks.toml"),
        "--no-banner",
        "--redact=100",
        "--exit-code",
        "0",
        "--report-format",
        "json",
        "--report-path",
        str(report),
    ]
    result = subprocess.run(command, capture_output=True, text=True)
    assert result.returncode == 0, result.stderr
    rows = json.loads(report.read_bytes())
    counts = collections.Counter((Path(row["File"]).name, row["RuleID"]) for row in rows)
    assert counts[("legacy.json", "generic-api-key")] == 18
    assert counts[("legacy.json", "new-relic-user-api-id")] == 2
    assert not any(Path(row["File"]).name == "versioned.json" for row in rows)
    assert not any(Path(row["File"]).name == "stored-source-fixture.json" for row in rows)
    assert counts[("versioned-credentials.json", "generic-api-key")] >= 1
    assert counts[("versioned-credentials.json", "new-relic-user-api-id")] >= 1
    assert counts[("legacy-credentials.json", "generic-api-key")] >= 19
    assert counts[("legacy-credentials.json", "new-relic-user-api-id")] >= 3
    assert counts[("application.py", "generic-api-key")] >= 1
    assert counts[("application.ini", "new-relic-user-api-id")] >= 1
    if destination := os.environ.get("GATE_SCANNER_EVIDENCE"):
        evidence = Path(destination)
        evidence.mkdir(parents=True, exist_ok=True)
        shutil.copy2(report, evidence / "sanitized-report.json")
        (evidence / "summary.json").write_text(
            json.dumps(
                {
                    "scanner": "Betterleaks 1.8.1",
                    "configuration": json.loads((FIXTURES / "provenance.json").read_bytes()),
                    "command": command,
                    "provider_validation": False,
                    "findings": [
                        {"file": name, "rule": rule, "count": count} for (name, rule), count in sorted(counts.items())
                    ],
                    "legacy_false_positives": 20,
                    "versioned_false_positives": 0,
                },
                indent=2,
            )
            + "\n"
        )
