#!/usr/bin/env python3
"""
validate_stack.py — Validate a project's tooling stack configuration.

Checks for broken cross-references between stack files, convention
violations, and structural issues. Designed to be run by the agent
after making stack changes to catch errors before the user does.

Usage:
    python validate_stack.py --root .
    python validate_stack.py --root . --check-refs --check-conventions
    python validate_stack.py --root . --json
    python validate_stack.py --help

Exit codes:
    0  All checks passed
    1  Validation issues found (warnings or errors)
    2  Fatal error (cannot read files, bad arguments)
"""

import argparse
import json
import os
import re
import sys
from pathlib import Path


# ── Stack file discovery ─────────────────────────────────────────

STACK_FILES = {
    "Makefile": "makefile",
    "justfile": "justfile",
    "Justfile": "justfile",
    "lefthook.yml": "lefthook",
    ".lefthook.yml": "lefthook",
    "lefthook.yaml": "lefthook",
    ".golangci.yml": "golangci-lint",
    ".golangci.yaml": "golangci-lint",
    ".editorconfig": "editorconfig",
    "Dockerfile": "dockerfile",
    "docker-compose.yml": "docker-compose",
    "docker-compose.yaml": "docker-compose",
    "compose.yml": "docker-compose",
    "compose.yaml": "docker-compose",
    ".git-town.toml": "git-town",
    "git-town.toml": "git-town",
    ".gitattributes": "gitattributes",
    ".gitignore": "gitignore",
}

CI_WORKFLOW_DIR = ".github/workflows"


def discover_stack(root: Path) -> dict[str, list[Path]]:
    """Find all stack config files in the project."""
    found: dict[str, list[Path]] = {}

    # Check known filenames at root
    for filename, role in STACK_FILES.items():
        path = root / filename
        if path.exists():
            found.setdefault(role, []).append(path)

    # Check CI workflows directory
    wf_dir = root / CI_WORKFLOW_DIR
    if wf_dir.is_dir():
        for f in wf_dir.iterdir():
            if f.suffix in (".yml", ".yaml"):
                found.setdefault("github-workflow", []).append(f)

    # Check for scripts
    scripts_dir = root / "scripts"
    if scripts_dir.is_dir():
        for f in scripts_dir.iterdir():
            if f.suffix in (".sh", ".bash", ".py"):
                found.setdefault("script", []).append(f)

    return found


# ── Cross-reference checking ────────────────────────────────────


def extract_make_targets(content: str) -> set[str]:
    """Extract target names from a Makefile."""
    targets = set()
    for m in re.finditer(r"^([a-zA-Z_][a-zA-Z0-9_./-]*)\s*:", content, re.MULTILINE):
        name = m.group(1).strip()
        if name not in (".PHONY", ".DEFAULT_GOAL", ".SUFFIXES"):
            targets.add(name)
    return targets


def extract_just_recipes(content: str) -> set[str]:
    """Extract recipe names from a Justfile."""
    recipes = set()
    for m in re.finditer(
        r"^(?:@|export\s+)?([a-zA-Z_][a-zA-Z0-9_-]*)\s*(?:\s+\S+)*\s*:",
        content, re.MULTILINE
    ):
        recipes.add(m.group(1).strip())
    return recipes


def check_cross_refs(root: Path, stack: dict[str, list[Path]]) -> list[dict]:
    """Check that cross-file references resolve correctly."""
    issues = []

    # Collect all known targets
    make_targets = set()
    just_recipes = set()

    for path in stack.get("makefile", []):
        content = path.read_text(encoding="utf-8", errors="replace")
        make_targets = extract_make_targets(content)

    for path in stack.get("justfile", []):
        content = path.read_text(encoding="utf-8", errors="replace")
        just_recipes = extract_just_recipes(content)

    # Check CI workflows for make/just calls to non-existent targets
    for wf_path in stack.get("github-workflow", []):
        content = wf_path.read_text(encoding="utf-8", errors="replace")
        rel = str(wf_path.relative_to(root))

        # Find `run: make <target>` patterns
        for m in re.finditer(r"run:\s*(?:.*\n\s*)?make\s+(\S+)", content):
            target = m.group(1).strip()
            if target.startswith("-") or target.startswith("$"):
                continue  # flags or variables, skip
            if make_targets and target not in make_targets:
                issues.append({
                    "level": "error",
                    "file": rel,
                    "message": f"CI calls `make {target}` but Makefile has no target '{target}'",
                    "fix": f"Add target '{target}' to Makefile or update the workflow",
                })

        # Find `run: just <recipe>` patterns
        for m in re.finditer(r"run:\s*(?:.*\n\s*)?just\s+(\S+)", content):
            recipe = m.group(1).strip()
            if recipe.startswith("-") or recipe.startswith("$"):
                continue
            if just_recipes and recipe not in just_recipes:
                issues.append({
                    "level": "error",
                    "file": rel,
                    "message": f"CI calls `just {recipe}` but Justfile has no recipe '{recipe}'",
                    "fix": f"Add recipe '{recipe}' to Justfile or update the workflow",
                })

    # Check lefthook for make/just calls
    for hook_path in stack.get("lefthook", []):
        content = hook_path.read_text(encoding="utf-8", errors="replace")
        rel = str(hook_path.relative_to(root))

        for m in re.finditer(r"run:\s*make\s+(\S+)", content):
            target = m.group(1).strip()
            if make_targets and target not in make_targets:
                issues.append({
                    "level": "error",
                    "file": rel,
                    "message": f"Hook calls `make {target}` but Makefile has no target '{target}'",
                    "fix": f"Add target '{target}' to Makefile or update lefthook.yml",
                })

    return issues


# ── Convention checking ──────────────────────────────────────────


def check_conventions(root: Path, stack: dict[str, list[Path]]) -> list[dict]:
    """Check that stack files follow project conventions."""
    issues = []

    # Check Makefile conventions
    for path in stack.get("makefile", []):
        content = path.read_text(encoding="utf-8", errors="replace")
        rel = str(path.relative_to(root))
        targets = extract_make_targets(content)

        # Check .PHONY declarations
        phony_targets = set()
        for m in re.finditer(r"\.PHONY\s*:\s*(.+)$", content, re.MULTILINE):
            phony_targets.update(m.group(1).split())

        for target in targets:
            if target not in phony_targets:
                # Check if target produces a file (heuristic: has a path separator)
                if "/" not in target and "." not in target:
                    issues.append({
                        "level": "warning",
                        "file": rel,
                        "message": f"Target '{target}' is not declared in .PHONY",
                        "fix": f"Add '.PHONY: {target}' above the target",
                    })

        # Check for help target
        if "help" not in targets:
            issues.append({
                "level": "warning",
                "file": rel,
                "message": "Makefile has no 'help' target",
                "fix": "Add a 'help' target that lists available targets",
            })

    # Check CI workflow conventions
    for wf_path in stack.get("github-workflow", []):
        content = wf_path.read_text(encoding="utf-8", errors="replace")
        rel = str(wf_path.relative_to(root))

        # Check for permissions declaration
        if "permissions:" not in content:
            issues.append({
                "level": "warning",
                "file": rel,
                "message": "Workflow does not declare explicit permissions",
                "fix": "Add 'permissions: contents: read' for least-privilege access",
            })

        # Check for unpinned actions (using @main or @latest)
        for m in re.finditer(r"uses:\s*(\S+)@(main|master|latest)\b", content):
            action = m.group(1)
            ref = m.group(2)
            issues.append({
                "level": "error",
                "file": rel,
                "message": f"Action '{action}' uses floating ref '@{ref}'",
                "fix": f"Pin to a major version like '@v4' for stability",
            })

    # Check lefthook conventions
    for hook_path in stack.get("lefthook", []):
        content = hook_path.read_text(encoding="utf-8", errors="replace")
        rel = str(hook_path.relative_to(root))

        # Check for missing glob filters
        if "commands:" in content and "glob:" not in content:
            issues.append({
                "level": "warning",
                "file": rel,
                "message": "Lefthook commands have no glob filters",
                "fix": "Add 'glob:' to each command to run only on relevant files",
            })

    return issues


# ── Rule size checking ───────────────────────────────────────────


def check_rules(root: Path) -> list[dict]:
    """Check that .agents/rules/ files are under 12,000 characters."""
    issues = []
    rules_dir = root / ".agents" / "rules"

    if not rules_dir.is_dir():
        return issues

    for rule_file in rules_dir.iterdir():
        if rule_file.suffix != ".md":
            continue
        size = rule_file.stat().st_size
        rel = str(rule_file.relative_to(root))

        if size > 12000:
            issues.append({
                "level": "error",
                "file": rel,
                "message": f"Rule exceeds 12,000 char limit ({size} chars)",
                "fix": "Split into two focused rule files",
            })
        elif size > 10000:
            issues.append({
                "level": "warning",
                "file": rel,
                "message": f"Rule is close to 12,000 char limit ({size} chars)",
                "fix": "Consider trimming or splitting before it exceeds the limit",
            })

    return issues


# ── Main ─────────────────────────────────────────────────────────


def main():
    parser = argparse.ArgumentParser(
        description="Validate a project's tooling stack configuration",
    )
    parser.add_argument("--root", type=Path, default=".", help="Project root")
    parser.add_argument("--check-refs", action="store_true", help="Check cross-references")
    parser.add_argument("--check-conventions", action="store_true", help="Check conventions")
    parser.add_argument("--check-rules", action="store_true", help="Check rule file sizes")
    parser.add_argument("--json", action="store_true", help="Output as JSON")
    parser.add_argument("--all", action="store_true", help="Run all checks")
    args = parser.parse_args()

    root = args.root.resolve()
    if not root.is_dir():
        print(f"ERROR: Not a directory: {root}", file=sys.stderr)
        sys.exit(2)

    # Default to all checks if none specified
    if not (args.check_refs or args.check_conventions or args.check_rules):
        args.all = True

    stack = discover_stack(root)

    if not stack:
        print("No stack configuration files found.", file=sys.stderr)
        sys.exit(0)

    all_issues = []

    if args.all or args.check_refs:
        all_issues.extend(check_cross_refs(root, stack))

    if args.all or args.check_conventions:
        all_issues.extend(check_conventions(root, stack))

    if args.all or args.check_rules:
        all_issues.extend(check_rules(root))

    # Output
    errors = [i for i in all_issues if i["level"] == "error"]
    warnings = [i for i in all_issues if i["level"] == "warning"]

    if args.json:
        print(json.dumps({
            "stack_files": {role: [str(p.relative_to(root)) for p in paths]
                          for role, paths in stack.items()},
            "issues": all_issues,
            "summary": {
                "errors": len(errors),
                "warnings": len(warnings),
                "passed": len(all_issues) == 0,
            },
        }, indent=2))
    else:
        print(f"Stack: {sum(len(v) for v in stack.values())} config files found")
        for role, paths in sorted(stack.items()):
            for p in paths:
                print(f"  {role}: {p.relative_to(root)}")
        print()

        if not all_issues:
            print("All checks passed.")
        else:
            for issue in all_issues:
                icon = "ERROR" if issue["level"] == "error" else "WARN"
                print(f"  [{icon}] {issue['file']}: {issue['message']}")
                print(f"         Fix: {issue['fix']}")
            print(f"\n{len(errors)} error(s), {len(warnings)} warning(s)")

    sys.exit(1 if errors else 0)


if __name__ == "__main__":
    main()
