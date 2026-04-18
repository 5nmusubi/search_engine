#!/usr/bin/env python3
# /// script
# requires-python = ">=3.12,<3.14"
# dependencies = []
# ///
"""
Health-check script for this skill.

Validates that reference files, resources, and scripts are still
accurate and not outdated. Run periodically or when the user reports
that the skill's guidance doesn't match reality.

Usage:
    uv run check_references.py <skill_dir>
    python check_references.py <skill_dir>
    python check_references.py <skill_dir> --fix
    python check_references.py <skill_dir> --json

Exit codes:
    0  All references healthy
    1  Issues found (see output for details)
"""

import argparse
import json
import re
import sys
from datetime import datetime, timezone
from pathlib import Path


def check_file_freshness(skill_dir: Path, max_days: int = 180) -> list[dict]:
    """Flag reference files older than max_days."""
    issues = []
    refs_dir = skill_dir / "references"
    if not refs_dir.exists():
        return issues

    now = datetime.now(timezone.utc).timestamp()
    for ref_file in refs_dir.iterdir():
        if ref_file.is_file() and ref_file.suffix == ".md":
            age_days = (now - ref_file.stat().st_mtime) / 86400
            if age_days > max_days:
                issues.append(
                    {
                        "file": f"references/{ref_file.name}",
                        "type": "stale",
                        "severity": "warn",
                        "message": (
                            f"Last modified {int(age_days)} days ago "
                            f"(threshold: {max_days} days). "
                            "Content may be outdated."
                        ),
                    }
                )
    return issues


def check_dead_references(skill_dir: Path) -> list[dict]:
    """Find references mentioned in SKILL.md that don't exist on disk."""
    issues = []
    skill_md = skill_dir / "SKILL.md"
    if not skill_md.exists():
        return issues

    content = skill_md.read_text(encoding="utf-8")

    # Find all file references in backticks
    refs = re.findall(r"`((?:references|resources|scripts|examples)/[^`]+)`", content)
    for ref in refs:
        ref_path = skill_dir / ref
        if not ref_path.exists():
            issues.append(
                {
                    "file": ref,
                    "type": "missing",
                    "severity": "error",
                    "message": "Referenced in SKILL.md but file does not exist.",
                }
            )
    return issues


def check_version_markers(skill_dir: Path) -> list[dict]:
    """Find hardcoded version numbers that may be outdated."""
    issues = []
    # Common version patterns: v1.2.3, 1.2.3, @1.2.3, ==1.2.3
    version_pattern = re.compile(r"(?:v|@|==|>=|<=|~=)\d+\.\d+(?:\.\d+)?")

    for subdir in ["references", "resources"]:
        dir_path = skill_dir / subdir
        if not dir_path.exists():
            continue
        for f in dir_path.rglob("*.md"):
            content = f.read_text(encoding="utf-8")
            versions = version_pattern.findall(content)
            if versions:
                unique = sorted(set(versions))
                issues.append(
                    {
                        "file": f"{subdir}/{f.name}",
                        "type": "version_pins",
                        "severity": "info",
                        "message": (
                            f"Contains pinned versions: {', '.join(unique)}. "
                            "Verify these are still current."
                        ),
                    }
                )
    return issues


def check_url_references(skill_dir: Path) -> list[dict]:
    """Find URLs in references that may need verification."""
    issues = []
    url_pattern = re.compile(r'https?://[^\s)\]>"\']+')

    refs_dir = skill_dir / "references"
    if not refs_dir.exists():
        return issues

    for f in refs_dir.rglob("*.md"):
        content = f.read_text(encoding="utf-8")
        urls = url_pattern.findall(content)
        if urls:
            issues.append(
                {
                    "file": f"references/{f.name}",
                    "type": "urls_present",
                    "severity": "info",
                    "message": (
                        f"Contains {len(urls)} URL(s). "
                        "Run with --fix to verify reachability."
                    ),
                }
            )
    return issues


# TODO: Add your domain-specific checks here.
#
# Examples:
#
# def check_api_endpoints(skill_dir: Path) -> list[dict]:
#     """Verify API endpoints in references are still valid."""
#     ...
#
# def check_cli_commands(skill_dir: Path) -> list[dict]:
#     """Verify CLI commands in references still work."""
#     ...
#
# def check_package_versions(skill_dir: Path) -> list[dict]:
#     """Check if referenced package versions have newer releases."""
#     ...


def write_maintenance_log(skill_dir: Path, issues: list[dict]):
    """Append findings to the maintenance log."""
    log_path = skill_dir / "MAINTENANCE_LOG.md"
    timestamp = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")

    entry = f"\n## Health Check — {timestamp}\n\n"
    if not issues:
        entry += "All references healthy. No issues found.\n"
    else:
        for issue in issues:
            icon = {"error": "✗", "warn": "⚠", "info": "ℹ"}.get(issue["severity"], "?")
            entry += (
                f"- {icon} **{issue['file']}** ({issue['type']}): {issue['message']}\n"
            )
    entry += "\n"

    if log_path.exists():
        existing = log_path.read_text(encoding="utf-8")
        log_path.write_text(existing + entry, encoding="utf-8")
    else:
        header = (
            "# Maintenance Log\n\n"
            "Auto-generated by `check_references.py`. Tracks health-check\n"
            "results and self-repair actions over time.\n"
        )
        log_path.write_text(header + entry, encoding="utf-8")


def main():
    parser = argparse.ArgumentParser(
        description="Health-check references in an agent skill"
    )
    parser.add_argument("skill_dir", type=Path, help="Path to the skill directory")
    parser.add_argument(
        "--fix", action="store_true", help="Attempt to fix issues (currently: log only)"
    )
    parser.add_argument(
        "--json", action="store_true", dest="json_output", help="Output results as JSON"
    )
    parser.add_argument(
        "--max-age",
        type=int,
        default=180,
        help="Max age in days for reference freshness (default: 180)",
    )
    parser.add_argument(
        "--log", action="store_true", help="Write results to MAINTENANCE_LOG.md"
    )

    args = parser.parse_args()
    skill_dir = args.skill_dir.resolve()

    if not skill_dir.is_dir():
        print(f"ERROR: Not a directory: {skill_dir}", file=sys.stderr)
        sys.exit(1)

    # Run all checks
    all_issues = []
    all_issues.extend(check_dead_references(skill_dir))
    all_issues.extend(check_file_freshness(skill_dir, args.max_age))
    all_issues.extend(check_version_markers(skill_dir))
    all_issues.extend(check_url_references(skill_dir))

    # Write maintenance log
    if args.log or args.fix:
        write_maintenance_log(skill_dir, all_issues)

    # Output
    errors = [i for i in all_issues if i["severity"] == "error"]
    warnings = [i for i in all_issues if i["severity"] == "warn"]
    infos = [i for i in all_issues if i["severity"] == "info"]

    if args.json_output:
        print(
            json.dumps(
                {
                    "skill_dir": str(skill_dir),
                    "healthy": len(errors) == 0,
                    "error_count": len(errors),
                    "warning_count": len(warnings),
                    "info_count": len(infos),
                    "issues": all_issues,
                },
                indent=2,
            )
        )
    else:
        print(f"\nHealth check for: {skill_dir.name}")
        print(f"{'=' * 50}")

        if not all_issues:
            print("  ✓ All references healthy.")
        else:
            for issue in all_issues:
                icon = {"error": "✗", "warn": "⚠", "info": "ℹ"}.get(
                    issue["severity"], "?"
                )
                print(f"  {icon} [{issue['type']}] {issue['file']}")
                print(f"    {issue['message']}")

        print(
            f"\n  {len(errors)} error(s), {len(warnings)} warning(s), "
            f"{len(infos)} info(s)"
        )
        if args.log:
            print("  Results logged to MAINTENANCE_LOG.md")

    sys.exit(1 if errors else 0)


if __name__ == "__main__":
    main()
