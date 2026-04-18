#!/usr/bin/env python3
"""
generate_rules.py — Generate .agents/rules/ files from stack analysis.

Scans a project's tooling stack configuration and generates rule files
that enforce detected conventions. Features:
  - Each rule is kept under 12,000 characters
  - Rules use all four activation modes (Always On, Glob Pattern,
    Model Decision, Manual) based on scope and criticality
  - Model Decision rules include "pushy" descriptions that enumerate
    trigger contexts for reliable semantic activation
  - A guardian meta-rule ensures the agent consults stack conventions
    before modifying config files

Usage:
    python generate_rules.py --root . --output .agents/rules/
    python generate_rules.py --root . --output .agents/rules/ --check-size
    python generate_rules.py --root . --output .agents/rules/ --dry-run
    python generate_rules.py --help

Exit codes:
    0  Success
    1  Validation error (rule exceeds size limit)
    2  Filesystem error
"""

import argparse
import json
import os
import re
import sys
from pathlib import Path
from textwrap import dedent

MAX_RULE_CHARS = 12000
WARN_RULE_CHARS = 10000


# ── Rule templates ───────────────────────────────────────────────
# Each function returns (filename, content, ui_description) where
# ui_description is the text the user should paste into Antigravity's
# Customizations panel for Model Decision rules. For Always On and
# Glob rules, ui_description is None (not needed).


def rule_guardian(detected_files: list[str]) -> tuple[str, str, str | None]:
    """Generate the guardian meta-rule — Model Decision.

    This rule ensures the agent consults stack conventions before
    modifying any config file. It's the governance layer.
    """
    # Build a file list for the description
    file_names = ", ".join(sorted(set(
        Path(f).name for f in detected_files
    )))

    # Pushy description: enumerate every trigger context explicitly
    ui_description = (
        f"Config file guardian — enforce before modifying stack files. "
        f"Activate whenever the agent creates, edits, deletes, or "
        f"renames any of these files: {file_names}. "
        f"Also activate when the agent discusses changes to CI pipelines, "
        f"build targets, git hooks, linter configurations, Docker setups, "
        f"deployment scripts, or branching strategy — even if the user "
        f"only asks a question and hasn't requested changes yet. "
        f"Do NOT activate for application code changes that don't touch "
        f"config files."
    )

    content = dedent(f"""\
    <!-- activation: model-decision -->
    <!-- description: {ui_description} -->

    # Config File Modification Guardian

    Before creating, editing, or deleting any infrastructure config
    file in this project, you MUST follow this protocol:

    ## Pre-Modification Checklist

    1. **Read the existing file completely** and state what it currently
       does. Do not modify a file you haven't read.

    2. **Check cross-references** — other files may depend on what
       you're about to change. Common dependencies:
       - CI workflows call Makefile targets by name
       - Git hooks call Makefile targets or linter commands
       - Deploy scripts reference Docker images or build outputs
       - git-town config affects CI branch filters

    3. **Propose changes before applying them.** Describe what will
       change and what the impact will be on connected files. Wait
       for user confirmation on non-trivial changes.

    4. **After modification, verify validity:**
       - Makefiles: `make -n <target>` (dry run)
       - YAML configs: validate syntax
       - Docker: `docker compose config` (if compose)
       - CI workflows: check that referenced actions exist

    ## Protected Files

    These files have been detected in this project and are covered
    by this guardian rule:

    {chr(10).join(f'- `{f}`' for f in sorted(detected_files))}

    ## Never Do

    - Never delete a config file without checking what references it
    - Never rename a Makefile target without updating CI and hooks
    - Never remove a CI job without checking if other jobs need it
    - Never disable a linter rule without a comment explaining why
    """)
    return ("config-guardian.md", content, ui_description)


def rule_makefile_conventions(targets: set[str], has_phony: bool) -> tuple[str, str, str | None]:
    """Generate Makefile convention rules — Always On."""
    content = dedent("""\
    <!-- activation: always -->

    # Makefile Conventions

    These rules apply whenever the agent creates or modifies Makefile
    targets in this project.

    ## .PHONY Declarations

    Every Makefile target that does not produce a file with the same
    name MUST be declared in `.PHONY`. Without `.PHONY`, make checks
    for a file matching the target name and silently skips the recipe
    if one exists.

    ```makefile
    .PHONY: build
    ## Build the application
    build:
    \tgo build -o bin/app ./cmd/app
    ```

    ## Target Documentation

    Every target MUST have a `##` comment above it describing what it
    does. This enables `make help` to auto-generate documentation.

    ## Target Naming

    Use lowercase kebab-case: `lint-fix`, not `lintFix` or `lint_fix`.

    ## Dependency Chains

    `test` should depend on `lint`. `deploy` should depend on `test`.
    This prevents deploying code that fails lint or tests.

    ## Cross-Reference Safety

    When renaming a Makefile target, also update all references in:
    - `.github/workflows/*.yml` (CI `run:` steps)
    - `lefthook.yml` (hook `run:` commands)
    - `scripts/*.sh` (deploy and utility scripts)
    """)
    return ("makefile-conventions.md", content, None)


def rule_ci_pipeline_standards() -> tuple[str, str, str | None]:
    """Generate CI pipeline rules — Glob Pattern (workflows only)."""
    content = dedent("""\
    <!-- activation: glob .github/workflows/*.yml -->

    # CI Pipeline Standards

    These rules apply when editing GitHub Actions workflow files.

    ## Action Version Pinning

    Pin all actions to major version tags. Floating refs like `@main`
    break without warning.

    Correct: `uses: actions/checkout@v4`
    Wrong: `uses: actions/checkout@main`

    ## Explicit Permissions

    Every workflow MUST declare `permissions:` with least-privilege:
    ```yaml
    permissions:
      contents: read
    ```

    ## Concurrency Controls

    Declare `concurrency:` to prevent redundant runs:
    ```yaml
    concurrency:
      group: ${{ github.workflow }}-${{ github.ref }}
      cancel-in-progress: true
    ```

    ## Job Dependencies

    Use `needs:` to create lint → test → build chains. If lint fails,
    skip test and build entirely.

    ## Secret Handling

    Never log secret values. Use `${{ secrets.NAME }}` only where
    consumed, never in `run:` echo statements.

    ## Makefile Integration

    Call Makefile targets (`run: make lint`) instead of duplicating
    commands. When a target is renamed, update the workflow.
    """)
    return ("ci-pipeline-standards.md", content, None)


def rule_git_hooks_policy() -> tuple[str, str, str | None]:
    """Generate git hooks rules — Model Decision with pushy description."""
    ui_description = (
        "Git hooks governance — enforce when working with lefthook, "
        "husky, or pre-commit configurations. Activate when the agent "
        "edits lefthook.yml, .husky/ hooks, .pre-commit-config.yaml, "
        "commitlint config, or lint-staged config. Also activate when "
        "the agent adds new linter commands that hooks should run, "
        "modifies Makefile targets called by hooks, or discusses "
        "pre-commit, pre-push, or commit-msg hook behavior — even if "
        "the user says 'just update the linter' without mentioning hooks."
    )

    content = dedent(f"""\
    <!-- activation: model-decision -->
    <!-- description: {ui_description} -->

    # Git Hooks Policy

    These rules apply when creating or modifying git hook configs.

    ## Glob Filters Required

    Every lefthook command MUST have a `glob:` filter. Without it,
    hooks run on every commit regardless of which files changed.

    ```yaml
    pre-commit:
      commands:
        lint-go:
          glob: "*.go"
          run: golangci-lint run {{staged_files}}
    ```

    ## Parallel Execution

    Pre-commit hooks with independent checks SHOULD use `parallel: true`.
    Pre-push hooks with ordering dependencies SHOULD NOT.

    ## Staged Files

    Use `{{staged_files}}` to pass only staged files matching the glob.
    This is faster than linting the entire codebase on every commit.

    ## Cross-Reference Safety

    If a hook calls `make <target>`, that target MUST exist. When
    renaming Makefile targets, also update lefthook.yml.
    """)
    return ("git-hooks-policy.md", content, ui_description)


def rule_git_commit_format() -> tuple[str, str, str | None]:
    """Generate commit message format rules — Always On."""
    content = dedent("""\
    <!-- activation: always -->

    # Git Commit Message Format

    All commits MUST follow Conventional Commits.

    Format: `<type>(<scope>): <subject>`

    Types: feat, fix, docs, style, refactor, test, chore, ci, perf, build.
    Scope: lowercase noun for the affected area (auth, api, ui, db, ci).
    Subject: imperative mood, lowercase, no trailing period.

    Examples:
    - `feat(auth): implement JWT-based authentication`
    - `fix(api): handle null response from upstream service`
    - `chore(deps): update golangci-lint to v1.57`
    """)
    return ("git-commit-format.md", content, None)


def rule_code_quality_baseline() -> tuple[str, str, str | None]:
    """Generate code quality baseline rules — Always On."""
    content = dedent("""\
    <!-- activation: always -->

    # Code Quality Baseline

    The project MUST have a linter config file for its primary language
    (.golangci.yml, .eslintrc, biome.json). This is the single source
    of truth — CI, hooks, and editors all read the same config.

    Linter rules MUST NOT be disabled without a comment explaining why.

    The project MUST have `.editorconfig` for consistent formatting.

    Never commit secrets, API keys, or private keys. Use env vars.
    The `.gitignore` MUST include `.env`, `.env.local`, `*.pem`, `*.key`.
    """)
    return ("code-quality-baseline.md", content, None)


# ── Generator pipeline ───────────────────────────────────────────


def detect_stack(root: Path) -> dict[str, bool]:
    """Detect which tools are present in the project."""
    return {
        "makefile": (root / "Makefile").exists() or (root / "makefile").exists(),
        "justfile": (root / "justfile").exists() or (root / "Justfile").exists(),
        "github-actions": (root / ".github" / "workflows").is_dir(),
        "lefthook": any((root / f).exists() for f in
                       ["lefthook.yml", "lefthook.yaml", ".lefthook.yml"]),
        "golangci-lint": any((root / f).exists() for f in
                            [".golangci.yml", ".golangci.yaml"]),
        "editorconfig": (root / ".editorconfig").exists(),
        "git-town": any((root / f).exists() for f in
                       [".git-town.toml", "git-town.toml"]),
        "dockerfile": (root / "Dockerfile").exists(),
        "commitlint": any((root / f).exists() for f in
                         [".commitlintrc.js", ".commitlintrc.yml",
                          "commitlint.config.js", "commitlint.config.ts"]),
    }


def collect_config_files(root: Path) -> list[str]:
    """Collect all detected config file paths for the guardian rule."""
    files = []
    known = [
        "Makefile", "justfile", "Justfile",
        "lefthook.yml", "lefthook.yaml", ".lefthook.yml",
        ".golangci.yml", ".golangci.yaml",
        ".editorconfig", "Dockerfile",
        ".git-town.toml", "git-town.toml",
        ".gitattributes", ".gitignore",
        "docker-compose.yml", "docker-compose.yaml",
        "compose.yml", "compose.yaml",
        ".commitlintrc.js", ".commitlintrc.yml",
        "commitlint.config.js",
    ]
    for name in known:
        if (root / name).exists():
            files.append(name)

    # CI workflows
    wf_dir = root / ".github" / "workflows"
    if wf_dir.is_dir():
        for f in sorted(wf_dir.iterdir()):
            if f.suffix in (".yml", ".yaml"):
                files.append(f".github/workflows/{f.name}")

    return files


def generate_rules(root: Path) -> list[tuple[str, str, str | None]]:
    """Generate rule files based on detected stack."""
    stack = detect_stack(root)
    rules: list[tuple[str, str, str | None]] = []

    # ── Guardian meta-rule (always generated) ─────────────────────
    config_files = collect_config_files(root)
    if config_files:
        rules.append(rule_guardian(config_files))

    # ── Always On rules ───────────────────────────────────────────
    if stack["makefile"]:
        makefile_path = root / "Makefile"
        if not makefile_path.exists():
            makefile_path = root / "makefile"
        content = makefile_path.read_text(encoding="utf-8", errors="replace")
        targets = set()
        for m in re.finditer(r"^([a-zA-Z_]\S*)\s*:", content, re.MULTILINE):
            name = m.group(1)
            if not name.startswith("."):
                targets.add(name)
        has_phony = ".PHONY" in content
        rules.append(rule_makefile_conventions(targets, has_phony))

    rules.append(rule_git_commit_format())
    rules.append(rule_code_quality_baseline())

    # ── Glob Pattern rules ────────────────────────────────────────
    if stack["github-actions"]:
        rules.append(rule_ci_pipeline_standards())

    # ── Model Decision rules (with pushy descriptions) ────────────
    if stack["lefthook"]:
        rules.append(rule_git_hooks_policy())

    return rules


def main():
    parser = argparse.ArgumentParser(
        description="Generate .agents/rules/ from stack analysis",
    )
    parser.add_argument("--root", type=Path, default=".", help="Project root")
    parser.add_argument("--output", type=Path, required=True,
                       help="Output directory for rule files")
    parser.add_argument("--check-size", action="store_true",
                       help="Verify all rules are under 12,000 characters")
    parser.add_argument("--dry-run", action="store_true",
                       help="Show what would be generated without writing")
    parser.add_argument("--json", action="store_true",
                       help="Output rule metadata as JSON")
    args = parser.parse_args()

    root = args.root.resolve()
    if not root.is_dir():
        print(f"ERROR: Not a directory: {root}", file=sys.stderr)
        sys.exit(2)

    rules = generate_rules(root)

    if not rules:
        print("No stack tools detected. No rules generated.")
        sys.exit(0)

    # Analyze results
    oversized = []
    results = []
    ui_descriptions: dict[str, str] = {}  # filename → description for UI

    for filename, content, ui_desc in rules:
        char_count = len(content)
        status = "ok"
        if char_count > MAX_RULE_CHARS:
            status = "OVER LIMIT"
            oversized.append(filename)
        elif char_count > WARN_RULE_CHARS:
            status = "near limit"

        # Detect activation mode from content
        mode = "always"
        if "<!-- activation: model-decision -->" in content:
            mode = "model-decision"
        elif "<!-- activation: glob" in content:
            mode = "glob-pattern"
        elif "<!-- activation: manual -->" in content:
            mode = "manual"

        results.append({
            "filename": filename,
            "characters": char_count,
            "status": status,
            "mode": mode,
            "has_ui_description": ui_desc is not None,
        })

        if ui_desc:
            ui_descriptions[filename] = ui_desc

    if args.json:
        print(json.dumps({
            "rules": results,
            "oversized": oversized,
            "ui_descriptions": ui_descriptions,
        }, indent=2))
        if oversized and args.check_size:
            sys.exit(1)
        sys.exit(0)

    if args.dry_run:
        print(f"Would generate {len(rules)} rule(s):")
        for r in results:
            desc_marker = " [has UI description]" if r["has_ui_description"] else ""
            print(f"  {r['filename']} ({r['characters']} chars, {r['mode']})"
                  f" [{r['status']}]{desc_marker}")
        if oversized:
            print(f"\nERROR: {len(oversized)} rule(s) exceed 12,000 characters")
            sys.exit(1)
        sys.exit(0)

    # Write rule files
    args.output.mkdir(parents=True, exist_ok=True)
    for filename, content, _ in rules:
        path = args.output / filename
        path.write_text(content, encoding="utf-8")
        char_count = len(content)
        print(f"  Created: {path} ({char_count} chars)")

    # Write UI descriptions file (for Model Decision rules)
    if ui_descriptions:
        desc_path = args.output / "_rule_descriptions.json"
        desc_doc = {
            "description": (
                "Paste these descriptions into Antigravity's Customizations "
                "panel (... → Additional Options → Customizations → Rules tab) "
                "for each Model Decision rule. The description tells the "
                "semantic router when to activate the rule."
            ),
            "rules": {
                filename: {
                    "activation_mode": "Model Decision",
                    "paste_this_description": desc,
                }
                for filename, desc in ui_descriptions.items()
            },
        }
        desc_path.write_text(
            json.dumps(desc_doc, indent=2, ensure_ascii=False) + "\n",
            encoding="utf-8",
        )
        print(f"  Created: {desc_path} (UI descriptions for {len(ui_descriptions)} rules)")

    print(f"\nGenerated {len(rules)} rule(s) in {args.output}/")

    if oversized:
        print(f"\nWARNING: {len(oversized)} rule(s) exceed 12,000 char limit:")
        for f in oversized:
            print(f"  {f}")
        if args.check_size:
            sys.exit(1)

    # Summary by mode
    mode_counts: dict[str, int] = {}
    for r in results:
        mode_counts[r["mode"]] = mode_counts.get(r["mode"], 0) + 1
    parts = []
    for mode in ["always", "glob-pattern", "model-decision", "manual"]:
        if mode in mode_counts:
            label = {"always": "Always On", "glob-pattern": "Glob Pattern",
                     "model-decision": "Model Decision", "manual": "Manual"}[mode]
            parts.append(f"{mode_counts[mode]} {label}")
    print(f"\nActivation modes: {', '.join(parts)}")

    if ui_descriptions:
        print(f"\nIMPORTANT: {len(ui_descriptions)} rule(s) use Model Decision mode.")
        print("Their descriptions are saved in _rule_descriptions.json.")
        print("Paste each description into Antigravity's Customizations panel")
        print("for reliable semantic activation.")


if __name__ == "__main__":
    main()
