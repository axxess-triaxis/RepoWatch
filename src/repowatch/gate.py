"""Turns a finished report into a pass/fail CI gate.

`repowatch ... --fail-on dependabot:high,pii` exits 1 when the report holds a finding that a
rule covers, so a workflow step fails instead of only writing a report nobody reads. The gate
only reads the report: it never calls GitHub itself, so it is tested without the network.

Rules (comma-separated):
  dependabot[:low|medium|high|critical]  open alerts at or above that severity (default: any)
  pii                                    PII candidates, ignoring ones marked likely_benign
  untested_deploys                       recent commits with no passing Playwright/Vitest/pytest run
  stale_prs                              PRs open more than 10 days
  conflict_merges                        merge commits that still carry a Conflicts: marker
  sprawl                                 near-duplicate repo names, or more active repos than the threshold

A check that could not run (for example Dependabot access denied) is not a finding, and the
gate does not fail on it: the report already shows it as a warning.
"""

from __future__ import annotations

_SEVERITY_RANK = {"low": 0, "medium": 1, "moderate": 1, "high": 2, "critical": 3}

RULES = ("dependabot", "pii", "untested_deploys", "stale_prs", "conflict_merges", "sprawl")


class GateSpecError(ValueError):
    """The --fail-on value names an unknown rule or severity."""


def parse_fail_on(spec: str) -> dict[str, str | None]:
    """'dependabot:high,pii' -> {'dependabot': 'high', 'pii': None}."""
    rules: dict[str, str | None] = {}
    for raw in spec.split(","):
        item = raw.strip().lower()
        if not item:
            continue
        name, _, arg = item.partition(":")
        if name not in RULES:
            raise GateSpecError(f"unknown --fail-on rule {name!r}; expected one of {', '.join(RULES)}")
        if arg and name != "dependabot":
            raise GateSpecError(f"--fail-on rule {name!r} takes no argument")
        if arg and arg not in _SEVERITY_RANK:
            raise GateSpecError(f"unknown Dependabot severity {arg!r}; expected low, medium, high or critical")
        rules[name] = arg or None
    if not rules:
        raise GateSpecError("--fail-on is empty")
    return rules


def evaluate(report: dict, rules: dict[str, str | None]) -> list[str]:
    """Returns one line per violation; an empty list means the gate passes."""
    violations: list[str] = []
    for repo in report.get("repos", []):
        name = repo.get("repo", "?")

        if "dependabot" in rules:
            floor = _SEVERITY_RANK.get(rules["dependabot"] or "low", 0)
            hits = [
                f for f in repo.get("dependabot", {}).get("findings", [])
                if _SEVERITY_RANK.get(str(f.get("severity", "")).lower(), 0) >= floor
            ]
            if hits:
                at = f" at or above {rules['dependabot']}" if rules["dependabot"] else ""
                violations.append(f"{name}: {len(hits)} open Dependabot alert(s){at}")

        if "pii" in rules:
            hits = [f for f in repo.get("pii", {}).get("findings", []) if not f.get("likely_benign")]
            if hits:
                violations.append(f"{name}: {len(hits)} PII candidate(s)")

        if "untested_deploys" in rules:
            hits = repo.get("untested_deploys", {}).get("findings", [])
            if hits:
                violations.append(f"{name}: {len(hits)} recent commit(s) without a passing test run")

        if "stale_prs" in rules:
            hits = repo.get("stale_prs", {}).get("stale_prs", [])
            if hits:
                violations.append(f"{name}: {len(hits)} PR(s) open more than 10 days")

        if "conflict_merges" in rules:
            hits = repo.get("conflict_merges", {}).get("findings", [])
            if hits:
                violations.append(f"{name}: {len(hits)} merge(s) carrying a Conflicts: marker")

    if "sprawl" in rules:
        sprawl = report.get("sprawl", {}) or {}
        dupes = sprawl.get("near_duplicates", [])
        if dupes:
            violations.append(f"{report.get('org', '?')}: {len(dupes)} near-duplicate repo name pair(s)")
        if sprawl.get("over_threshold"):
            violations.append(f"{report.get('org', '?')}: {sprawl.get('total_active_repos')} active repos, over the sprawl threshold")

    return violations
