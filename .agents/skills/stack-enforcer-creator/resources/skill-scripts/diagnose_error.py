#!/usr/bin/env python3
"""
diagnose_error.py — Analyze errors and suggest fixes for stack issues.

Reads an error message and scans the project's stack configuration to
identify the most likely root cause and suggest a specific fix.

Usage:
    python diagnose_error.py --error-type build --root . --message "make: *** No rule to make target 'lint'"
    python diagnose_error.py --error-type ci --root . --message "Process completed with exit code 1"
    python diagnose_error.py --error-type hook --root . --message "lefthook: command failed"
    python diagnose_error.py --help

Exit codes:
    0  Diagnosis complete (fix suggested)
    1  Could not diagnose (insufficient information)
    2  Fatal error
"""

import argparse
import json
import re
import sys
from pathlib import Path


# ── Error pattern database ───────────────────────────────────────
# Each pattern has: regex to match, root cause description, fix suggestion.

BUILD_PATTERNS = [
    {
        "pattern": r"No rule to make target ['\"]?([a-zA-Z0-9_./-]+)['\"]?",
        "cause": "Makefile target '{0}' does not exist",
        "fix": "Add target '{0}' to the Makefile, or check if it was renamed. "
               "Search for the old name: grep -rn '{0}' .github/ lefthook.yml",
        "extract": 1,
    },
    {
        "pattern": r"command not found:\s*(\S+)",
        "cause": "Tool '{0}' is not installed or not in PATH",
        "fix": "Install '{0}' or add it to the project's dev dependencies. "
               "Check if it's listed in go.mod, package.json, or Brewfile.",
        "extract": 1,
    },
    {
        "pattern": r"no such file or directory:\s*(\S+)",
        "cause": "File or directory '{0}' does not exist",
        "fix": "Check if the path was changed. The file may have been moved "
               "or renamed. Update the Makefile to use the correct path.",
        "extract": 1,
    },
    {
        "pattern": r"undefined variable ['\"]?(\S+)['\"]?",
        "cause": "Makefile variable '{0}' is not defined",
        "fix": "Add '{0} ?= <default-value>' at the top of the Makefile.",
        "extract": 1,
    },
    {
        "pattern": r"recipe for target ['\"]?(\S+)['\"]? failed",
        "cause": "The recipe for target '{0}' exited with an error",
        "fix": "Check the commands in the '{0}' target. The error is in "
               "the commands, not the Makefile structure itself.",
        "extract": 1,
    },
]

CI_PATTERNS = [
    {
        "pattern": r"Unable to resolve action `(\S+)`",
        "cause": "GitHub Action '{0}' cannot be found or accessed",
        "fix": "Check if the action name is correct and the version tag exists. "
               "Try pinning to a specific version like '@v4'.",
        "extract": 1,
    },
    {
        "pattern": r"Resource not accessible by integration",
        "cause": "The workflow lacks permissions to access a repository resource",
        "fix": "Add the required permission to the workflow's 'permissions:' block. "
               "Common needs: 'contents: read', 'pull-requests: write', 'issues: write'.",
        "extract": 0,
    },
    {
        "pattern": r"secret .* is not set|secrets\.\S+ is empty",
        "cause": "A required secret is not configured in the repository",
        "fix": "Add the secret in GitHub → Settings → Secrets and variables → Actions. "
               "Document all required secrets in the project README.",
        "extract": 0,
    },
    {
        "pattern": r"make:\s*\*\*\*.*Error",
        "cause": "A Makefile target called by CI failed",
        "fix": "The CI workflow calls a make target that failed. Check the Makefile "
               "target's commands for errors. Run the same target locally to reproduce.",
        "extract": 0,
    },
    {
        "pattern": r"Process completed with exit code ([0-9]+)",
        "cause": "A CI step exited with code {0}",
        "fix": "Check the step's output above this line for the actual error. "
               "Exit code 1 usually means a test or lint failure. Exit code 127 "
               "means a command was not found.",
        "extract": 1,
    },
]

HOOK_PATTERNS = [
    {
        "pattern": r"lefthook.*command.*failed|FAILED.*hook",
        "cause": "A lefthook command failed during the git hook",
        "fix": "Check which command failed in the lefthook output. Common causes: "
               "the tool isn't installed, the glob doesn't match staged files, "
               "or a Makefile target was renamed.",
        "extract": 0,
    },
    {
        "pattern": r"commitlint.*found.*problems?",
        "cause": "The commit message does not follow Conventional Commits format",
        "fix": "Format the commit as: <type>(<scope>): <description>. "
               "Allowed types: feat, fix, docs, style, refactor, test, chore, ci.",
        "extract": 0,
    },
    {
        "pattern": r"command not found:\s*(\S+)",
        "cause": "Hook tool '{0}' is not installed locally",
        "fix": "Install '{0}' before committing. Check the project README or "
               "run 'just setup' / 'make setup' if a setup recipe exists.",
        "extract": 1,
    },
]

LINT_PATTERNS = [
    {
        "pattern": r"File is not.*`goimports`|could not load.*config",
        "cause": "The linter configuration file has errors or is missing",
        "fix": "Validate the linter config syntax (e.g., yamllint .golangci.yml). "
               "Check for YAML indentation issues or invalid field names.",
        "extract": 0,
    },
    {
        "pattern": r"(\d+) issues?.*found",
        "cause": "The linter found {0} violation(s) in the code",
        "fix": "Run the linter with --fix flag if available (e.g., "
               "'golangci-lint run --fix ./...'). For new rules causing many "
               "violations, consider setting severity to 'warning' temporarily.",
        "extract": 1,
    },
]

PATTERN_DB = {
    "build": BUILD_PATTERNS,
    "ci": CI_PATTERNS,
    "hook": HOOK_PATTERNS,
    "lint": LINT_PATTERNS,
}


# ── Cross-reference analysis ────────────────────────────────────


def check_crossref_breaks(root: Path) -> list[str]:
    """Quick scan for obvious cross-reference breaks."""
    issues = []

    # Extract Makefile targets
    makefile = root / "Makefile"
    if not makefile.exists():
        makefile = root / "makefile"
    make_targets = set()
    if makefile.exists():
        content = makefile.read_text(encoding="utf-8", errors="replace")
        for m in re.finditer(r"^([a-zA-Z_]\S*)\s*:", content, re.MULTILINE):
            name = m.group(1)
            if not name.startswith("."):
                make_targets.add(name)

    # Check CI workflows
    wf_dir = root / ".github" / "workflows"
    if wf_dir.is_dir() and make_targets:
        for wf in wf_dir.iterdir():
            if wf.suffix in (".yml", ".yaml"):
                content = wf.read_text(encoding="utf-8", errors="replace")
                for m in re.finditer(r"run:\s*make\s+(\S+)", content):
                    target = m.group(1)
                    if target not in make_targets and not target.startswith("$"):
                        issues.append(
                            f"CI ({wf.name}) calls 'make {target}' "
                            f"but no such Makefile target exists"
                        )

    # Check lefthook
    for hook_name in ("lefthook.yml", "lefthook.yaml", ".lefthook.yml"):
        hook_file = root / hook_name
        if hook_file.exists() and make_targets:
            content = hook_file.read_text(encoding="utf-8", errors="replace")
            for m in re.finditer(r"run:\s*make\s+(\S+)", content):
                target = m.group(1)
                if target not in make_targets and not target.startswith("$"):
                    issues.append(
                        f"Hook ({hook_name}) calls 'make {target}' "
                        f"but no such Makefile target exists"
                    )

    return issues


# ── Diagnosis engine ─────────────────────────────────────────────


def diagnose(error_type: str, message: str, root: Path) -> dict:
    """Diagnose an error and suggest a fix."""
    patterns = PATTERN_DB.get(error_type, [])
    # Also check a generic "crossref" type
    if error_type == "crossref":
        patterns = BUILD_PATTERNS + CI_PATTERNS + HOOK_PATTERNS

    result = {
        "error_type": error_type,
        "message_snippet": message[:200],
        "diagnosis": None,
        "cause": None,
        "fix": None,
        "crossref_issues": [],
    }

    # Match against pattern database
    for pat in patterns:
        m = re.search(pat["pattern"], message, re.IGNORECASE)
        if m:
            extracted = m.group(pat["extract"]) if pat["extract"] else ""
            result["diagnosis"] = "pattern_match"
            result["cause"] = pat["cause"].format(extracted)
            result["fix"] = pat["fix"].format(extracted)
            break

    # If no pattern matched, do a cross-reference scan
    if not result["diagnosis"]:
        result["diagnosis"] = "no_pattern_match"
        result["cause"] = (
            f"Could not match the error to a known pattern. "
            f"The error type is '{error_type}' but the message "
            f"doesn't match any known failure signatures."
        )
        result["fix"] = (
            "Read the full error output carefully. Check: "
            "(1) Was a file or target recently renamed? "
            "(2) Is a required tool installed? "
            "(3) Did a config file change that affects this step?"
        )

    # Always run cross-reference check for additional context
    result["crossref_issues"] = check_crossref_breaks(root)

    return result


def main():
    parser = argparse.ArgumentParser(
        description="Diagnose stack configuration errors",
    )
    parser.add_argument(
        "--error-type",
        choices=["build", "ci", "hook", "lint", "crossref"],
        required=True,
        help="Category of the error",
    )
    parser.add_argument("--root", type=Path, default=".", help="Project root")
    parser.add_argument(
        "--message",
        required=True,
        help="The error message to diagnose (paste the relevant output)",
    )
    parser.add_argument("--json", action="store_true", help="Output as JSON")
    args = parser.parse_args()

    root = args.root.resolve()
    result = diagnose(args.error_type, args.message, root)

    if args.json:
        print(json.dumps(result, indent=2))
    else:
        print(f"Error type: {result['error_type']}")
        print(f"Diagnosis: {result['diagnosis']}")
        print(f"\nCause: {result['cause']}")
        print(f"\nSuggested fix: {result['fix']}")

        if result["crossref_issues"]:
            print(f"\nCross-reference issues detected:")
            for issue in result["crossref_issues"]:
                print(f"  - {issue}")

    sys.exit(0 if result["diagnosis"] == "pattern_match" else 1)


if __name__ == "__main__":
    main()
