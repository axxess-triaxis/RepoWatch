"""RepoWatch CLI entry point."""

from __future__ import annotations

import argparse
from pathlib import Path

from .gate import GateSpecError, evaluate, parse_fail_on
from .report import run_audit, write_html, write_json


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="repowatch",
        description="Audit an org's repos for the failure modes AI-assisted teams actually hit.",
    )
    parser.add_argument("org", help="GitHub org or user to audit, e.g. axxess-triaxis")
    parser.add_argument(
        "--repos", nargs="*", default=None,
        help="Specific repo names to audit (default: every active, non-fork repo in the org)",
    )
    parser.add_argument("--out", default="repowatch_report", help="Output file prefix")
    parser.add_argument(
        "--fail-on", default=None, metavar="RULES",
        help="Exit 1 when the report has findings for these comma-separated rules, for CI gates: "
        "dependabot[:low|medium|high|critical], pii, untested_deploys, stale_prs, "
        "conflict_merges, sprawl. Without it RepoWatch only reports and exits 0.",
    )
    args = parser.parse_args(argv)

    # Checked before the audit, so a typo fails in a second, not after a full scan.
    rules = None
    if args.fail_on is not None:
        try:
            rules = parse_fail_on(args.fail_on)
        except GateSpecError as e:
            parser.error(str(e))

    print(f"Auditing {args.org} ...")
    report = run_audit(args.org, args.repos)

    json_path = Path(f"{args.out}.json")
    html_path = Path(f"{args.out}.html")
    json_path.parent.mkdir(parents=True, exist_ok=True)
    write_json(report, json_path)
    write_html(report, html_path)

    print(f"Scanned {report['repos_scanned']} repos.")
    print(f"JSON: {json_path}")
    print(f"HTML: {html_path}")

    if rules is None:
        return 0
    violations = evaluate(report, rules)
    if not violations:
        print(f"Gate passed ({args.fail_on}).")
        return 0
    print(f"Gate failed ({args.fail_on}):")
    for line in violations:
        print(f"  - {line}")
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
