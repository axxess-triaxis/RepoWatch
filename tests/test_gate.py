"""The CI gate (--fail-on) and the pytest test marker. No network: the audit is patched out."""

from __future__ import annotations

from unittest.mock import patch

import pytest

from repowatch import cli
from repowatch.checks import untested_deploys
from repowatch.gate import GateSpecError, evaluate, parse_fail_on


def _repo(name="svc", **overrides):
    repo = {
        "repo": name,
        "dependabot": {"findings": [], "access_denied": False, "dependabot_disabled": False},
        "stale_prs": {"stale_prs": []},
        "conflict_merges": {"findings": []},
        "untested_deploys": {"findings": []},
        "pii": {"findings": []},
    }
    repo.update(overrides)
    return repo


def _report(*repos, sprawl=None):
    return {
        "org": "org",
        "generated_at": "2026-12-05T00:00:00+00:00",
        "repos_scanned": len(repos),
        "repos": list(repos),
        "sprawl": sprawl or {"near_duplicates": [], "over_threshold": False, "total_active_repos": 3},
    }


def test_parse_fail_on_reads_rules_and_severity():
    assert parse_fail_on("dependabot:High, pii") == {"dependabot": "high", "pii": None}


@pytest.mark.parametrize("spec", ["", "secrets", "pii:high", "dependabot:urgent"])
def test_parse_fail_on_refuses_bad_specs(spec):
    with pytest.raises(GateSpecError):
        parse_fail_on(spec)


def test_dependabot_rule_respects_the_severity_floor():
    alerts = {"findings": [{"severity": "medium"}, {"severity": "low"}]}
    report = _report(_repo(dependabot=alerts))
    assert evaluate(report, {"dependabot": "high"}) == []
    assert evaluate(report, {"dependabot": "medium"}) == ["svc: 1 open Dependabot alert(s) at or above medium"]
    assert evaluate(report, {"dependabot": None}) == ["svc: 2 open Dependabot alert(s)"]


def test_dependabot_access_denied_is_not_a_violation():
    report = _report(_repo(dependabot={"findings": [], "access_denied": True}))
    assert evaluate(report, {"dependabot": None}) == []


def test_pii_rule_ignores_likely_benign_matches():
    pii = {"findings": [{"likely_benign": True}, {"likely_benign": False}]}
    assert evaluate(_report(_repo(pii=pii)), {"pii": None}) == ["svc: 1 PII candidate(s)"]


def test_only_selected_rules_fail_the_gate():
    report = _report(_repo(stale_prs={"stale_prs": [{"number": 1}]}, untested_deploys={"findings": [{"sha": "a"}]}))
    assert evaluate(report, {"pii": None}) == []
    assert evaluate(report, {"stale_prs": None, "untested_deploys": None}) == [
        "svc: 1 recent commit(s) without a passing test run",
        "svc: 1 PR(s) open more than 10 days",
    ]


def test_sprawl_rule_is_org_level():
    report = _report(_repo(), sprawl={"near_duplicates": [{"repo_a": "a", "repo_b": "a2"}],
                                      "over_threshold": True, "total_active_repos": 20})
    assert evaluate(report, {"sprawl": None}) == [
        "org: 1 near-duplicate repo name pair(s)",
        "org: 20 active repos, over the sprawl threshold",
    ]


def test_cli_exits_1_when_the_gate_fails_and_0_without_it(tmp_path, capsys):
    report = _report(_repo(pii={"findings": [{"likely_benign": False}]}))
    out = str(tmp_path / "r")
    with patch("repowatch.cli.run_audit", return_value=report):
        assert cli.main(["org", "--out", out]) == 0
        assert cli.main(["org", "--out", out, "--fail-on", "pii"]) == 1
        assert cli.main(["org", "--out", out, "--fail-on", "dependabot"]) == 0
    assert "Gate failed (pii):" in capsys.readouterr().out
    assert (tmp_path / "r.json").exists() and (tmp_path / "r.html").exists()


def test_cli_rejects_a_bad_spec_before_auditing():
    with patch("repowatch.cli.run_audit") as audit, pytest.raises(SystemExit) as exit_info:
        cli.main(["org", "--fail-on", "nope"])
    assert exit_info.value.code == 2
    audit.assert_not_called()


def test_a_pytest_job_counts_as_a_test_run():
    commit = {"sha": "4" * 40, "commit": {"message": "python service"}, "html_url": "u"}

    def fake_gh_json(args):
        if args[1].endswith("/check-runs"):
            return {"check_runs": [{"name": "pytest", "conclusion": "success"}]}
        return [commit]

    with patch("repowatch.checks.untested_deploys.gh_json", side_effect=fake_gh_json):
        result = untested_deploys.check("org", "svc")
    assert result.findings == []
