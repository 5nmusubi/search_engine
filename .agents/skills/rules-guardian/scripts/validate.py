#!/usr/bin/env python3
# /// script
# requires-python = ">=3.12,<3.14"
# dependencies = [
#   # TODO: Add dependencies your validation rules need. Examples:
#   # "pyyaml>=6.0",          # for YAML/HCL parsing
#   # "python-hcl2>=4.0",     # for Terraform file parsing
#   # "jsonschema>=4.0",      # for JSON schema validation
# ]
# ///
"""
Validation script for this skill.

Usage:
    uv run validate.py <path_to_file>
    python validate.py <path_to_file>
    python validate.py --help

Exit codes:
    0  All checks passed
    1  One or more checks failed
"""

import argparse
import sys
from pathlib import Path


def validate(filepath: Path) -> list[str]:
    """Run all validation checks. Returns list of error messages."""
    errors = []

    if not filepath.exists():
        errors.append(f"File not found: {filepath}")
        return errors
    content = filepath.read_text(encoding="utf-8")
    import re

    trigger_match = re.search(r"^trigger:\s*model_decision\b", content, re.MULTILINE)
    if trigger_match:
        desc_match = re.search(r"^description:\s*(.*)", content, re.MULTILINE)
        if desc_match:
            desc = desc_match.group(1).strip()
            if desc.startswith(">-") or desc.startswith(">") or desc.startswith("|"):
                errors.append("model_decision description must be a single-line string (block scalars like >- are forbidden)")
            elif len(desc) > 250:
                errors.append(f"model_decision description must be ≤ 250 characters (found {len(desc)})")
        
        parts = content.split("---", 2)
        if len(parts) == 3:
            rule_content = parts[2].strip()
            if len(rule_content) > 250:
                errors.append(f"model_decision content must be ≤ 250 characters (found {len(rule_content)})")

    return errors


def main():
    parser = argparse.ArgumentParser(description="Validate files for this skill")
    parser.add_argument("filepath", type=Path, help="Path to file to validate")
    args = parser.parse_args()

    errors = validate(args.filepath)

    if errors:
        print(f"VALIDATION FAILED ({len(errors)} error(s)):", file=sys.stderr)
        for i, error in enumerate(errors, 1):
            print(f"  {i}. {error}", file=sys.stderr)
        sys.exit(1)
    else:
        print("All checks passed.")
        sys.exit(0)


if __name__ == "__main__":
    main()
