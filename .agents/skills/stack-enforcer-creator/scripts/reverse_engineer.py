#!/usr/bin/env python3
"""
reverse_engineer.py — Analyze files and directories to generate skill knowledge.

Reads existing project files (Makefiles, Justfiles, GitHub workflows,
git-town.yml, lefthook.yml, etc.), understands their structure and
relationships, and produces:

  1. references/stack-anatomy.md     — How the stack fits together
  2. references/<category>.md        — Per-category deep reference
  3. resources/templates/             — Templatized versions of key files
  4. resources/scaffold_plan.json     — Machine-readable scaffold blueprint

The generated output is designed to be dropped into a new skill's
directory, giving the Antigravity agent deep context about a tech stack
so it can scaffold, modify, or extend it.

Usage:
    python reverse_engineer.py ./my-project --output ./skill-output
    python reverse_engineer.py ./my-project --output ./skill-output --json
    python reverse_engineer.py ./my-project/Makefile ./my-project/.github/
    python reverse_engineer.py --help

Exit codes:
    0  Success
    1  Validation error (no input paths, etc.)
    2  Filesystem error
"""

import argparse
import json
import os
import re
import sys
from collections import defaultdict
from dataclasses import dataclass, field, asdict
from pathlib import Path
from typing import Optional


# ── File Role Taxonomy ───────────────────────────────────────────
# Each role maps to a category that becomes a reference file.
# The taxonomy covers common DevOps/tooling stacks.

ROLE_PATTERNS: list[tuple[str, str, str]] = [
    # (glob pattern, role, category)
    # Build tools
    ("Makefile", "makefile", "build"),
    ("makefile", "makefile", "build"),
    ("GNUmakefile", "makefile", "build"),
    ("justfile", "justfile", "build"),
    ("Justfile", "justfile", "build"),
    (".justfile", "justfile", "build"),
    ("Taskfile.yml", "taskfile", "build"),
    ("Taskfile.yaml", "taskfile", "build"),
    ("BUILD", "bazel-build", "build"),
    ("BUILD.bazel", "bazel-build", "build"),
    ("WORKSPACE", "bazel-workspace", "build"),
    ("WORKSPACE.bazel", "bazel-workspace", "build"),
    ("Earthfile", "earthfile", "build"),
    ("Rakefile", "rakefile", "build"),
    ("meson.build", "meson", "build"),
    ("CMakeLists.txt", "cmake", "build"),
    ("ninja.build", "ninja", "build"),
    ("Tiltfile", "tiltfile", "build"),
    # CI/CD
    (".github/workflows/*.yml", "github-workflow", "ci"),
    (".github/workflows/*.yaml", "github-workflow", "ci"),
    (".github/actions/*/action.yml", "github-action", "ci"),
    (".github/actions/*/action.yaml", "github-action", "ci"),
    (".gitlab-ci.yml", "gitlab-ci", "ci"),
    (".circleci/config.yml", "circleci", "ci"),
    ("Jenkinsfile", "jenkinsfile", "ci"),
    (".drone.yml", "drone-ci", "ci"),
    (".travis.yml", "travis-ci", "ci"),
    ("azure-pipelines.yml", "azure-pipelines", "ci"),
    ("bitbucket-pipelines.yml", "bitbucket-pipelines", "ci"),
    (".woodpecker.yml", "woodpecker-ci", "ci"),
    ("cloudbuild.yaml", "cloud-build", "ci"),
    ("cloudbuild.yml", "cloud-build", "ci"),
    ("wercker.yml", "wercker", "ci"),
    (".buildkite/pipeline.yml", "buildkite", "ci"),
    # Git hooks & workflow
    ("lefthook.yml", "lefthook", "git-hooks"),
    ("lefthook.yaml", "lefthook", "git-hooks"),
    (".lefthook.yml", "lefthook", "git-hooks"),
    (".husky/*", "husky", "git-hooks"),
    (".pre-commit-config.yaml", "pre-commit", "git-hooks"),
    (".commitlintrc*", "commitlint", "git-hooks"),
    ("commitlint.config.*", "commitlint", "git-hooks"),
    (".czrc", "commitizen", "git-hooks"),
    (".cz.toml", "commitizen", "git-hooks"),
    (".lintstagedrc*", "lint-staged", "git-hooks"),
    ("lint-staged.config.*", "lint-staged", "git-hooks"),
    ("git-town.toml", "git-town", "git-workflow"),
    (".git-town.toml", "git-town", "git-workflow"),
    (".gitconfig", "gitconfig", "git-workflow"),
    (".gitattributes", "gitattributes", "git-workflow"),
    (".gitignore", "gitignore", "git-workflow"),
    (".gitmessage", "gitmessage", "git-workflow"),
    # Linting & formatting
    (".eslintrc*", "eslint", "linting"),
    ("eslint.config.*", "eslint", "linting"),
    (".prettierrc*", "prettier", "linting"),
    ("prettier.config.*", "prettier", "linting"),
    (".stylelintrc*", "stylelint", "linting"),
    (".editorconfig", "editorconfig", "linting"),
    ("biome.json", "biome", "linting"),
    ("biome.jsonc", "biome", "linting"),
    ("dprint.json", "dprint", "linting"),
    (".rubocop.yml", "rubocop", "linting"),
    (".flake8", "flake8", "linting"),
    ("pyproject.toml", "pyproject", "linting"),
    ("setup.cfg", "setup-cfg", "linting"),
    (".golangci.yml", "golangci-lint", "linting"),
    (".golangci.yaml", "golangci-lint", "linting"),
    ("rustfmt.toml", "rustfmt", "linting"),
    ("clippy.toml", "clippy", "linting"),
    (".yamllint.yml", "yamllint", "linting"),
    (".markdownlint.yml", "markdownlint", "linting"),
    (".markdownlint.yaml", "markdownlint", "linting"),
    (".markdownlint-cli2.yaml", "markdownlint", "linting"),
    ("taplo.toml", "taplo", "linting"),
    ("stylua.toml", "stylua", "linting"),
    # Testing
    ("jest.config.*", "jest", "testing"),
    ("vitest.config.*", "vitest", "testing"),
    ("cypress.config.*", "cypress", "testing"),
    ("playwright.config.*", "playwright", "testing"),
    (".nycrc*", "nyc-coverage", "testing"),
    ("pytest.ini", "pytest", "testing"),
    ("tox.ini", "tox", "testing"),
    ("phpunit.xml", "phpunit", "testing"),
    # Package management
    ("package.json", "npm-package", "packages"),
    ("package-lock.json", "npm-lockfile", "packages"),
    ("yarn.lock", "yarn-lockfile", "packages"),
    ("pnpm-lock.yaml", "pnpm-lockfile", "packages"),
    ("pnpm-workspace.yaml", "pnpm-workspace", "packages"),
    ("Cargo.toml", "cargo", "packages"),
    ("Cargo.lock", "cargo-lockfile", "packages"),
    ("go.mod", "go-mod", "packages"),
    ("go.sum", "go-sum", "packages"),
    ("Gemfile", "gemfile", "packages"),
    ("Gemfile.lock", "gemfile-lockfile", "packages"),
    ("requirements.txt", "pip-requirements", "packages"),
    ("Pipfile", "pipfile", "packages"),
    ("poetry.lock", "poetry-lockfile", "packages"),
    ("uv.lock", "uv-lockfile", "packages"),
    ("flake.nix", "nix-flake", "packages"),
    ("flake.lock", "nix-lockfile", "packages"),
    ("shell.nix", "nix-shell", "packages"),
    ("default.nix", "nix-default", "packages"),
    ("mise.toml", "mise", "packages"),
    (".mise.toml", "mise", "packages"),
    (".tool-versions", "asdf", "packages"),
    (".nvmrc", "nvm", "packages"),
    (".node-version", "node-version", "packages"),
    (".python-version", "pyenv", "packages"),
    (".ruby-version", "rbenv", "packages"),
    (".go-version", "goenv", "packages"),
    # Containerization & infrastructure
    ("Dockerfile", "dockerfile", "containers"),
    ("Dockerfile.*", "dockerfile", "containers"),
    ("*.dockerfile", "dockerfile", "containers"),
    ("docker-compose.yml", "docker-compose", "containers"),
    ("docker-compose.yaml", "docker-compose", "containers"),
    ("compose.yml", "docker-compose", "containers"),
    ("compose.yaml", "docker-compose", "containers"),
    (".dockerignore", "dockerignore", "containers"),
    ("skaffold.yaml", "skaffold", "containers"),
    ("devcontainer.json", "devcontainer", "containers"),
    (".devcontainer/devcontainer.json", "devcontainer", "containers"),
    # Kubernetes & GitOps
    ("kustomization.yaml", "kustomize", "k8s"),
    ("kustomization.yml", "kustomize", "k8s"),
    ("Chart.yaml", "helm-chart", "k8s"),
    ("Chart.yml", "helm-chart", "k8s"),
    ("values.yaml", "helm-values", "k8s"),
    ("helmfile.yaml", "helmfile", "k8s"),
    ("flux-system/*.yaml", "flux", "k8s"),
    # Deployment & IaC
    ("terraform/*.tf", "terraform", "infra"),
    ("*.tf", "terraform", "infra"),
    ("pulumi.yaml", "pulumi", "infra"),
    ("Pulumi.yaml", "pulumi", "infra"),
    ("serverless.yml", "serverless", "infra"),
    ("netlify.toml", "netlify", "deploy"),
    ("vercel.json", "vercel", "deploy"),
    ("fly.toml", "fly-io", "deploy"),
    ("render.yaml", "render", "deploy"),
    ("railway.json", "railway", "deploy"),
    ("Procfile", "heroku", "deploy"),
    ("app.yaml", "gcp-appengine", "deploy"),
    # Documentation
    ("mkdocs.yml", "mkdocs", "docs"),
    ("mkdocs.yaml", "mkdocs", "docs"),
    ("docusaurus.config.*", "docusaurus", "docs"),
    ("book.toml", "mdbook", "docs"),
    (".readthedocs.yaml", "readthedocs", "docs"),
    ("CHANGELOG.md", "changelog", "docs"),
    ("CONTRIBUTING.md", "contributing", "docs"),
    # Secrets & security
    (".sops.yaml", "sops", "security"),
    (".age-recipients.txt", "age-encryption", "security"),
    (".env.example", "dotenv-example", "security"),
    (".env.template", "dotenv-example", "security"),
    (".trivyignore", "trivy", "security"),
    # Release & versioning
    (".goreleaser.yml", "goreleaser", "release"),
    (".goreleaser.yaml", "goreleaser", "release"),
    (".releaserc*", "semantic-release", "release"),
    ("release.config.*", "semantic-release", "release"),
    ("cliff.toml", "git-cliff", "release"),
    (".changeset/*", "changesets", "release"),
    ("lerna.json", "lerna", "release"),
    # Monitoring & observability
    ("prometheus.yml", "prometheus", "observability"),
    ("grafana/*.json", "grafana", "observability"),
    ("otel-collector-config.yaml", "otel-collector", "observability"),
]

# Filename patterns that should NOT be templatized (too project-specific
# or too large to be useful as templates)
SKIP_TEMPLATE_PATTERNS = {
    "*.lock",
    "package-lock.json",
    "yarn.lock",
    "pnpm-lock.yaml",
    "Cargo.lock",
    "go.sum",
    "Gemfile.lock",
    "poetry.lock",
    "uv.lock",
    "flake.lock",
    "*.min.js",
    "*.min.css",
    "node_modules/*",
    ".git/*",
    "__pycache__/*",
    "*.pyc",
    "*.pyo",
}

# Max file size to read (256 KB) — skip binaries and huge generated files
MAX_FILE_SIZE = 256 * 1024

# Category display names and descriptions for reference generation
CATEGORY_META: dict[str, tuple[str, str]] = {
    "build": ("Build System", "Task runners, build tools, and command automation"),
    "ci": ("CI/CD Pipelines", "Continuous integration and deployment workflows"),
    "git-hooks": ("Git Hooks", "Pre-commit, pre-push, and commit message hooks"),
    "git-workflow": ("Git Workflow", "Git configuration, branching strategy, and conventions"),
    "linting": ("Linting & Formatting", "Code style enforcement and auto-formatting"),
    "testing": ("Testing", "Test runners, coverage, and end-to-end testing"),
    "packages": ("Package Management", "Dependencies, version managers, and workspaces"),
    "containers": ("Containers", "Docker, compose, and dev containers"),
    "k8s": ("Kubernetes & GitOps", "Cluster config, Helm charts, and GitOps tools"),
    "infra": ("Infrastructure as Code", "Terraform, Pulumi, and cloud provisioning"),
    "deploy": ("Deployment", "Platform-specific deployment configuration"),
    "docs": ("Documentation", "Doc generators, changelogs, and contributor guides"),
    "security": ("Secrets & Security", "Encryption, secret management, and vulnerability scanning"),
    "release": ("Release & Versioning", "Automated releases, changelogs, and versioning"),
    "observability": ("Monitoring & Observability", "Metrics, dashboards, and telemetry"),
}


# ── Data structures ──────────────────────────────────────────────


@dataclass
class ParsedTarget:
    """A single target/task/job extracted from a build or CI file."""

    name: str
    description: str = ""
    commands: list[str] = field(default_factory=list)
    dependencies: list[str] = field(default_factory=list)
    # Cross-references to other files or targets
    calls: list[str] = field(default_factory=list)


@dataclass
class AnalyzedFile:
    """Result of analyzing a single project file."""

    path: str  # Relative to the scanned root
    filename: str
    role: str
    category: str
    size: int
    line_count: int
    content: str  # Raw content (for template generation)
    targets: list[ParsedTarget] = field(default_factory=list)
    # Files this file references (cross-references)
    references_files: list[str] = field(default_factory=list)
    # Key patterns detected (e.g., "uses matrix strategy", "has caching")
    patterns: list[str] = field(default_factory=list)
    # Short summary of what this file does
    summary: str = ""


@dataclass
class CrossRef:
    """A detected relationship between two files."""

    source_file: str
    target_file: str
    relationship: str  # e.g., "calls", "triggers", "imports", "includes"
    detail: str = ""


@dataclass
class StackAnalysis:
    """Complete analysis of a project's tooling stack."""

    root_path: str
    files: list[AnalyzedFile] = field(default_factory=list)
    cross_refs: list[CrossRef] = field(default_factory=list)
    categories: dict[str, list[AnalyzedFile]] = field(default_factory=lambda: defaultdict(list))
    # Detected stack "personality" — e.g., "Node.js monorepo with GitOps"
    stack_summary: str = ""


# ── File matching ────────────────────────────────────────────────


def _matches_pattern(filepath: str, pattern: str) -> bool:
    """Check if a relative filepath matches a glob-like pattern.

    Supports simple patterns: *.ext, dir/*.ext, exact-name, dir/exact-name.
    Does not implement full glob — just enough for the taxonomy.
    """
    parts = filepath.replace("\\", "/").split("/")
    pat_parts = pattern.replace("\\", "/").split("/")

    # Exact filename match (pattern has no directory component)
    if len(pat_parts) == 1:
        filename = parts[-1]
        if "*" in pattern:
            # *.ext pattern
            prefix, suffix = pattern.split("*", 1)
            return filename.startswith(prefix) and filename.endswith(suffix)
        else:
            return filename == pattern

    # Pattern has directory component — match from the end
    if len(parts) < len(pat_parts):
        return False

    # Align from the right so ".github/workflows/*.yml" matches
    # "some/prefix/.github/workflows/ci.yml"
    relevant_parts = parts[-(len(pat_parts)):]

    for rp, pp in zip(relevant_parts, pat_parts):
        if "*" in pp:
            prefix, suffix = pp.split("*", 1)
            if not (rp.startswith(prefix) and rp.endswith(suffix)):
                return False
        elif rp != pp:
            return False
    return True


def _should_skip_template(filepath: str) -> bool:
    """Check if a file should be excluded from template generation."""
    for pattern in SKIP_TEMPLATE_PATTERNS:
        if _matches_pattern(filepath, pattern):
            return True
    return False


def classify_file(filepath: str) -> Optional[tuple[str, str]]:
    """Return (role, category) for a file, or None if unrecognized."""
    for pattern, role, category in ROLE_PATTERNS:
        if _matches_pattern(filepath, pattern):
            return (role, category)
    return None


# ── File parsers ─────────────────────────────────────────────────
# Each parser extracts targets, cross-references, and patterns from
# a specific file type. They operate on raw text and use regex rather
# than full parsers to stay stdlib-only.


def _parse_makefile(content: str, filepath: str) -> tuple[list[ParsedTarget], list[str], list[str]]:
    """Extract targets, cross-references, and patterns from a Makefile."""
    targets = []
    refs = []
    patterns = []

    # Detect .PHONY declarations
    phony_targets: set[str] = set()
    for m in re.finditer(r"^\.PHONY\s*:\s*(.+)$", content, re.MULTILINE):
        phony_targets.update(m.group(1).split())

    # Extract include directives (cross-references to other makefiles)
    for m in re.finditer(r"^-?include\s+(.+)$", content, re.MULTILINE):
        for inc in m.group(1).split():
            refs.append(inc.strip())

    # Extract targets with their recipes
    # Pattern: target: [deps]\n\t[commands]
    target_re = re.compile(
        r"^([a-zA-Z_][a-zA-Z0-9_./-]*)\s*:\s*([^=\n]*?)$"
        r"((?:\n(?:\t| {2,}).+)*)",
        re.MULTILINE,
    )
    for m in target_re.finditer(content):
        name = m.group(1).strip()
        deps_str = m.group(2).strip()
        recipe_block = m.group(3)

        deps = [d.strip() for d in deps_str.split() if d.strip()] if deps_str else []
        cmds = []
        calls = []

        if recipe_block:
            for line in recipe_block.strip().split("\n"):
                cmd = line.strip().lstrip("@").lstrip("-")
                if cmd:
                    cmds.append(cmd)
                    # Detect calls to other tools
                    if "$(MAKE)" in cmd or "make " in cmd:
                        called = re.findall(r"(?:\$\(MAKE\)|make)\s+(\S+)", cmd)
                        calls.extend(called)
                    # Detect script invocations
                    for script_pat in [r"(?:bash|sh|python3?|node|ruby)\s+(\S+)", r"\./(\S+\.(?:sh|py|rb|js))"]:
                        for script_match in re.finditer(script_pat, cmd):
                            refs.append(script_match.group(1))
                            calls.append(script_match.group(1))

        # Look for a comment immediately above the target as its description
        desc = ""
        lines = content.split("\n")
        target_line = m.start()
        line_num = content[:target_line].count("\n")
        if line_num > 0 and lines[line_num - 1].strip().startswith("#"):
            desc = lines[line_num - 1].strip().lstrip("#").strip()

        targets.append(ParsedTarget(
            name=name,
            description=desc,
            commands=cmds,
            dependencies=deps,
            calls=calls,
        ))

    if phony_targets:
        patterns.append(f"declares .PHONY targets: {', '.join(sorted(phony_targets)[:10])}")

    # Detect common Makefile patterns
    if re.search(r"\$\(shell\s+", content):
        patterns.append("uses $(shell ...) for dynamic values")
    if re.search(r"^[A-Z_]+\s*[?:]?=", content, re.MULTILINE):
        patterns.append("defines variables at top")
    if re.search(r"^-include\s+", content, re.MULTILINE):
        patterns.append("optional includes (tolerates missing files)")
    if "define " in content:
        patterns.append("uses multi-line define blocks")

    return targets, refs, patterns


def _parse_justfile(content: str, filepath: str) -> tuple[list[ParsedTarget], list[str], list[str]]:
    """Extract recipes from a Justfile."""
    targets = []
    refs = []
    patterns = []

    # Justfile recipe pattern: [attributes]\nrecipe_name arg1 arg2: [deps]
    recipe_re = re.compile(
        r"^(?:@|export\s+)?([a-zA-Z_][a-zA-Z0-9_-]*)"
        r"(?:\s+[a-zA-Z_]\S*)*"
        r"\s*:\s*([^\n]*)?$"
        r"((?:\n(?:\s{2,}|\t).+)*)",
        re.MULTILINE,
    )
    lines = content.split("\n")
    for m in recipe_re.finditer(content):
        name = m.group(1).strip()
        deps_str = m.group(2) or ""
        recipe_block = m.group(3)

        deps = [d.strip() for d in deps_str.split() if d.strip()]
        cmds = []
        if recipe_block:
            for line in recipe_block.strip().split("\n"):
                cmd = line.strip()
                if cmd:
                    cmds.append(cmd)

        # Check for comment above as description
        desc = ""
        line_num = content[:m.start()].count("\n")
        if line_num > 0 and lines[line_num - 1].strip().startswith("#"):
            desc = lines[line_num - 1].strip().lstrip("#").strip()

        targets.append(ParsedTarget(
            name=name, description=desc, commands=cmds,
            dependencies=deps, calls=[],
        ))

    # Detect patterns
    if re.search(r"^set\s+", content, re.MULTILINE):
        patterns.append("uses just settings (set directives)")
    if re.search(r"^import\s+", content, re.MULTILINE):
        imports = re.findall(r'^import\s+"?([^"\s]+)"?', content, re.MULTILINE)
        refs.extend(imports)
        patterns.append("imports from other justfiles")
    if re.search(r"^mod\s+", content, re.MULTILINE):
        patterns.append("uses just modules")
    if "{{" in content:
        patterns.append("uses just expressions/interpolation")

    return targets, refs, patterns


def _parse_github_workflow(content: str, filepath: str) -> tuple[list[ParsedTarget], list[str], list[str]]:
    """Extract jobs and steps from a GitHub Actions workflow YAML."""
    targets = []
    refs = []
    patterns = []

    # Extract workflow name
    name_match = re.search(r"^name:\s*(.+)$", content, re.MULTILINE)
    wf_name = name_match.group(1).strip().strip("'\"") if name_match else Path(filepath).stem

    # Extract trigger events
    on_match = re.search(r"^on:\s*(.+)$", content, re.MULTILINE)
    if on_match:
        trigger = on_match.group(1).strip()
        if trigger and not trigger.startswith("\n"):
            patterns.append(f"triggers on: {trigger}")
    # Multi-line on: block
    on_block = re.search(r"^on:\s*\n((?:\s{2,}.+\n?)+)", content, re.MULTILINE)
    if on_block:
        events = re.findall(r"^\s{2}(\w+):", on_block.group(1), re.MULTILINE)
        if events:
            patterns.append(f"triggers on: {', '.join(events)}")

    # Extract jobs — a simple YAML-level parse using indentation
    # Look for "jobs:" section, then each top-level key under it
    jobs_match = re.search(r"^jobs:\s*\n((?:\s{2,}.+\n?)+)", content, re.MULTILINE)
    if jobs_match:
        jobs_block = jobs_match.group(1)
        # Each job is a key at exactly 2-space indentation under "jobs:"
        job_re = re.compile(r"^  ([a-zA-Z_][a-zA-Z0-9_-]*):\s*$", re.MULTILINE)
        for jm in job_re.finditer(jobs_block):
            job_name = jm.group(1)
            # Find job's content until next job or end
            job_start = jm.end()
            next_job = job_re.search(jobs_block, job_start)
            job_content = jobs_block[job_start:next_job.start() if next_job else len(jobs_block)]

            cmds = []
            calls = []

            # Extract "uses:" actions
            for action in re.finditer(r"uses:\s*(\S+)", job_content):
                action_ref = action.group(1).strip("'\"")
                calls.append(action_ref)

            # Extract "run:" commands
            for run in re.finditer(r"run:\s*[|>]?\s*\n((?:\s{8,}.+\n?)+)", job_content):
                for line in run.group(1).strip().split("\n"):
                    cmd = line.strip()
                    if cmd:
                        cmds.append(cmd)
                        # Detect make/just calls
                        if cmd.startswith("make ") or cmd.startswith("just "):
                            refs.append(cmd.split()[0])
            # Single-line run:
            for run in re.finditer(r"run:\s*([^\n|>]+)$", job_content, re.MULTILINE):
                cmd = run.group(1).strip().strip("'\"")
                if cmd:
                    cmds.append(cmd)

            # Check for needs: (job dependencies)
            needs = re.findall(r"needs:\s*\[?([^\]\n]+)\]?", job_content)
            deps = []
            for n in needs:
                deps.extend([d.strip().strip("'\"") for d in n.split(",") if d.strip()])

            targets.append(ParsedTarget(
                name=f"{wf_name}/{job_name}",
                description=f"Job in workflow '{wf_name}'",
                commands=cmds[:20],  # Cap to avoid huge expansions
                dependencies=deps,
                calls=calls,
            ))

    # Detect patterns
    if "matrix" in content:
        patterns.append("uses matrix strategy")
    if "cache" in content.lower():
        patterns.append("has caching configured")
    if "secrets." in content:
        patterns.append("uses GitHub secrets")
    if "concurrency:" in content:
        patterns.append("has concurrency controls")
    if "reusable" in content.lower() or "workflow_call" in content:
        patterns.append("reusable workflow (callable by other workflows)")
    if "if:" in content:
        patterns.append("uses conditional steps")
    if "environment:" in content:
        patterns.append("uses GitHub environments")
    if "permissions:" in content:
        patterns.append("declares explicit permissions")

    return targets, refs, patterns


def _parse_lefthook(content: str, filepath: str) -> tuple[list[ParsedTarget], list[str], list[str]]:
    """Extract hooks from a lefthook config."""
    targets = []
    refs = []
    patterns = []

    # Look for hook types (pre-commit, pre-push, commit-msg, etc.)
    hook_re = re.compile(r"^([a-z][\w-]*):\s*$", re.MULTILINE)
    for hm in hook_re.finditer(content):
        hook_name = hm.group(1)
        # Skip non-hook top-level keys
        if hook_name in ("colors", "no_tty", "skip_output", "source_dir",
                         "source_dir_local", "rc", "output", "min_version",
                         "remotes", "assert_lefthook_installed"):
            continue

        # Find commands/scripts under this hook
        hook_start = hm.end()
        next_hook = hook_re.search(content, hook_start)
        hook_block = content[hook_start:next_hook.start() if next_hook else len(content)]

        cmds = []
        # Extract "run:" values
        for run in re.finditer(r"run:\s*(.+)$", hook_block, re.MULTILINE):
            cmd = run.group(1).strip()
            cmds.append(cmd)
            # Detect script references
            for script_ref in re.finditer(r"(?:bash|sh|python3?|node)\s+(\S+)", cmd):
                refs.append(script_ref.group(1))

        targets.append(ParsedTarget(
            name=hook_name,
            description=f"Git {hook_name} hook",
            commands=cmds,
        ))

    if "parallel:" in content:
        patterns.append("runs hooks in parallel")
    if "glob:" in content or "files:" in content:
        patterns.append("uses file glob filters")
    if "piped:" in content:
        patterns.append("uses piped execution")

    return targets, refs, patterns


def _parse_yaml_generic(content: str, filepath: str) -> tuple[list[ParsedTarget], list[str], list[str]]:
    """Minimal extraction for generic YAML config files."""
    patterns = []
    # Just extract top-level keys as a structural overview
    keys = re.findall(r"^([a-zA-Z_][a-zA-Z0-9_-]*):", content, re.MULTILINE)
    if keys:
        patterns.append(f"top-level keys: {', '.join(keys[:15])}")
    return [], [], patterns


# Dispatch table mapping roles to their parser functions
PARSERS: dict[str, callable] = {
    "makefile": _parse_makefile,
    "justfile": _parse_justfile,
    "github-workflow": _parse_github_workflow,
    "github-action": _parse_github_workflow,
    "lefthook": _parse_lefthook,
    # Generic YAML for tools without a dedicated parser
    "gitlab-ci": _parse_yaml_generic,
    "git-town": _parse_yaml_generic,
    "docker-compose": _parse_yaml_generic,
    "taskfile": _parse_yaml_generic,
}


# ── Cross-reference detection ────────────────────────────────────


def detect_cross_refs(files: list[AnalyzedFile]) -> list[CrossRef]:
    """Detect relationships between analyzed files.

    Looks for patterns like:
    - GitHub workflows calling `make` or `just` targets
    - Lefthook hooks running scripts that exist in the tree
    - Makefiles including other makefiles
    - CI workflows referencing Dockerfiles
    """
    cross_refs = []
    file_paths = {f.path for f in files}
    file_by_name: dict[str, str] = {}
    for f in files:
        file_by_name[f.filename] = f.path
        file_by_name[f.path] = f.path

    for f in files:
        # Check explicit file references found by parsers
        for ref in f.references_files:
            ref_clean = ref.strip("./")
            if ref_clean in file_by_name:
                cross_refs.append(CrossRef(
                    source_file=f.path,
                    target_file=file_by_name[ref_clean],
                    relationship="references",
                    detail=f"{f.filename} references {ref_clean}",
                ))

        # Check commands in targets for tool invocations
        for target in f.targets:
            for cmd in target.commands:
                # make/just calls
                for tool in ["make", "just"]:
                    if cmd.strip().startswith(f"{tool} "):
                        called_target = cmd.strip().split()[1] if len(cmd.strip().split()) > 1 else ""
                        if called_target:
                            # Find the Makefile/Justfile
                            for other in files:
                                if other.role == ("makefile" if tool == "make" else "justfile"):
                                    cross_refs.append(CrossRef(
                                        source_file=f.path,
                                        target_file=other.path,
                                        relationship="calls",
                                        detail=f"{f.filename} calls `{tool} {called_target}`",
                                    ))
                                    break

                # Docker build references
                if "docker build" in cmd or "docker compose" in cmd:
                    for other in files:
                        if other.role in ("dockerfile", "docker-compose"):
                            cross_refs.append(CrossRef(
                                source_file=f.path,
                                target_file=other.path,
                                relationship="uses",
                                detail=f"{f.filename} uses {other.filename}",
                            ))

                # Script invocations
                for script_match in re.finditer(
                    r"(?:bash|sh|python3?|node|ruby|\./)(\S+\.(?:sh|py|rb|js|ts))", cmd
                ):
                    script_name = script_match.group(1).strip("./")
                    if script_name in file_by_name:
                        cross_refs.append(CrossRef(
                            source_file=f.path,
                            target_file=file_by_name[script_name],
                            relationship="executes",
                            detail=f"{f.filename} executes {script_name}",
                        ))

    # Deduplicate
    seen = set()
    unique = []
    for cr in cross_refs:
        key = (cr.source_file, cr.target_file, cr.relationship)
        if key not in seen:
            seen.add(key)
            unique.append(cr)

    return unique


# ── Main analysis pipeline ───────────────────────────────────────


def scan_directory(root: Path, specific_paths: list[Path] | None = None) -> list[tuple[Path, str]]:
    """Walk the directory tree and return (absolute_path, relative_path) pairs.

    If specific_paths is given, only scans those paths (files or dirs).
    """
    results = []
    if specific_paths:
        for sp in specific_paths:
            sp = sp.resolve()
            if sp.is_file():
                try:
                    rel = str(sp.relative_to(root.resolve()))
                except ValueError:
                    rel = sp.name
                results.append((sp, rel))
            elif sp.is_dir():
                for dirpath, dirnames, filenames in os.walk(sp):
                    # Skip hidden dirs and common noise
                    dirnames[:] = [
                        d for d in dirnames
                        if not d.startswith(".") or d in (".github", ".devcontainer", ".buildkite", ".circleci")
                    ]
                    for fname in filenames:
                        fpath = Path(dirpath) / fname
                        try:
                            rel = str(fpath.relative_to(root.resolve()))
                        except ValueError:
                            rel = str(fpath.relative_to(sp))
                        results.append((fpath, rel))
    else:
        for dirpath, dirnames, filenames in os.walk(root):
            dirnames[:] = [
                d for d in dirnames
                if not d.startswith(".") or d in (".github", ".devcontainer", ".buildkite", ".circleci")
            ]
            # Also skip node_modules, vendor, dist, etc.
            dirnames[:] = [
                d for d in dirnames
                if d not in ("node_modules", "vendor", "dist", "build", "__pycache__",
                             ".git", ".next", ".nuxt", "target", "out", "coverage")
            ]
            for fname in filenames:
                fpath = Path(dirpath) / fname
                rel = str(fpath.relative_to(root))
                results.append((fpath, rel))

    return results


def analyze_file(abs_path: Path, rel_path: str) -> Optional[AnalyzedFile]:
    """Analyze a single file if it matches the taxonomy."""
    classification = classify_file(rel_path)
    if classification is None:
        return None

    role, category = classification

    # Skip files that are too large
    try:
        size = abs_path.stat().st_size
    except OSError:
        return None
    if size > MAX_FILE_SIZE:
        return AnalyzedFile(
            path=rel_path,
            filename=abs_path.name,
            role=role,
            category=category,
            size=size,
            line_count=0,
            content="",
            summary=f"[Skipped: file too large ({size // 1024} KB)]",
        )

    # Read file content
    try:
        content = abs_path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return None

    line_count = content.count("\n") + 1

    # Parse with role-specific parser if available
    targets = []
    file_refs = []
    patterns_list = []

    parser = PARSERS.get(role)
    if parser:
        targets, file_refs, patterns_list = parser(content, rel_path)
    else:
        # For files without a dedicated parser, extract basic info
        if rel_path.endswith((".yml", ".yaml", ".toml", ".json")):
            _, _, patterns_list = _parse_yaml_generic(content, rel_path)

    # Build a summary line
    summary_parts = [f"{role} ({line_count} lines)"]
    if targets:
        target_names = [t.name for t in targets[:8]]
        summary_parts.append(f"targets: {', '.join(target_names)}")
    if patterns_list:
        summary_parts.append("; ".join(patterns_list[:3]))

    return AnalyzedFile(
        path=rel_path,
        filename=abs_path.name,
        role=role,
        category=category,
        size=size,
        line_count=line_count,
        content=content,
        targets=targets,
        references_files=file_refs,
        patterns=patterns_list,
        summary="; ".join(summary_parts),
    )


def analyze_stack(root: Path, specific_paths: list[Path] | None = None) -> StackAnalysis:
    """Run the full analysis pipeline on a project directory."""
    all_files = scan_directory(root, specific_paths)
    analysis = StackAnalysis(root_path=str(root))

    for abs_path, rel_path in all_files:
        result = analyze_file(abs_path, rel_path)
        if result:
            analysis.files.append(result)
            analysis.categories[result.category].append(result)

    # Detect cross-references
    analysis.cross_refs = detect_cross_refs(analysis.files)

    # Build stack summary
    cats = sorted(analysis.categories.keys())
    cat_labels = [CATEGORY_META.get(c, (c.title(), ""))[0] for c in cats]
    analysis.stack_summary = f"Stack with {len(analysis.files)} config files across: {', '.join(cat_labels)}"

    return analysis


# ── Output generation ────────────────────────────────────────────


def generate_stack_anatomy(analysis: StackAnalysis) -> str:
    """Generate references/stack-anatomy.md — the top-level overview."""
    lines = [
        "# Stack Anatomy",
        "",
        f"Analysis of project at `{analysis.root_path}`. "
        f"Found {len(analysis.files)} tooling/config files across "
        f"{len(analysis.categories)} categories.",
        "",
        "## Directory Map",
        "",
        "```",
    ]

    # Build a tree view of analyzed files
    for f in sorted(analysis.files, key=lambda x: x.path):
        indent = "  " * (f.path.count("/"))
        lines.append(f"{indent}{f.path}  # {f.role}")
    lines.extend(["```", ""])

    # Category overview
    lines.extend(["## Categories", ""])
    for cat in sorted(analysis.categories.keys()):
        cat_name, cat_desc = CATEGORY_META.get(cat, (cat.title(), ""))
        cat_files = analysis.categories[cat]
        lines.append(f"### {cat_name}")
        lines.append("")
        lines.append(f"{cat_desc}. {len(cat_files)} file(s) detected.")
        lines.append("")
        for f in cat_files:
            lines.append(f"- **`{f.path}`** — {f.summary}")
        lines.append("")

    # Cross-references section
    if analysis.cross_refs:
        lines.extend(["## Cross-References", ""])
        lines.append(
            "These relationships show how files in the stack connect. "
            "Understanding these connections is critical when modifying "
            "any single file — changes may cascade."
        )
        lines.append("")
        for cr in analysis.cross_refs:
            lines.append(f"- `{cr.source_file}` → `{cr.target_file}` ({cr.relationship}): {cr.detail}")
        lines.append("")

    # Scaffold order (topological hint)
    lines.extend([
        "## Recommended Scaffold Order",
        "",
        "When scaffolding this stack from scratch, create files in this order "
        "to satisfy dependencies:",
        "",
    ])
    # Simple heuristic: packages first, then build, then linting, etc.
    order = [
        "packages", "linting", "git-workflow", "git-hooks", "build",
        "testing", "containers", "ci", "k8s", "infra", "deploy",
        "docs", "security", "release", "observability",
    ]
    step = 1
    for cat in order:
        if cat in analysis.categories:
            cat_name = CATEGORY_META.get(cat, (cat.title(), ""))[0]
            file_list = ", ".join(f"`{f.path}`" for f in analysis.categories[cat])
            lines.append(f"{step}. **{cat_name}**: {file_list}")
            step += 1
    lines.append("")

    return "\n".join(lines)


def generate_category_reference(category: str, files: list[AnalyzedFile]) -> str:
    """Generate a per-category reference document with deep detail."""
    cat_name, cat_desc = CATEGORY_META.get(category, (category.title(), ""))
    lines = [
        f"# {cat_name} Reference",
        "",
        cat_desc + ".",
        "",
    ]

    for f in files:
        lines.extend([
            f"## `{f.path}`",
            "",
            f"**Role:** {f.role} | **Lines:** {f.line_count} | **Size:** {f.size} bytes",
            "",
        ])

        if f.patterns:
            lines.append("**Patterns detected:**")
            lines.append("")
            for p in f.patterns:
                lines.append(f"- {p}")
            lines.append("")

        if f.targets:
            lines.append("**Targets/tasks:**")
            lines.append("")
            lines.append("| Target | Description | Dependencies |")
            lines.append("|--------|-------------|-------------|")
            for t in f.targets:
                deps = ", ".join(t.dependencies[:5]) if t.dependencies else "—"
                desc = t.description or "—"
                lines.append(f"| `{t.name}` | {desc} | {deps} |")
            lines.append("")

            # Show commands for each target (the agent needs these to
            # understand what the target actually does)
            for t in f.targets:
                if t.commands:
                    lines.append(f"### `{t.name}` commands")
                    lines.append("")
                    lines.append("```bash")
                    for cmd in t.commands[:15]:
                        lines.append(cmd)
                    if len(t.commands) > 15:
                        lines.append(f"# ... {len(t.commands) - 15} more commands")
                    lines.append("```")
                    lines.append("")

        if f.references_files:
            lines.append("**References other files:**")
            lines.append("")
            for ref in f.references_files:
                lines.append(f"- `{ref}`")
            lines.append("")

    return "\n".join(lines)


def generate_template(f: AnalyzedFile, root: Path) -> Optional[tuple[str, str, dict]]:
    """Generate a templatized version of a file for resources/.

    Detects project-specific values (app names, image names, versions,
    paths, branch names) and replaces them with {{PLACEHOLDER}} markers.
    The agent fills these in during scaffolding.

    Returns (template_filename, template_content, placeholder_map) or
    None if the file should not be templatized.
    """
    if _should_skip_template(f.path):
        return None
    if not f.content or f.content.startswith("[Skipped"):
        return None
    if f.line_count > 500:
        return None

    template = f.content
    placeholders: dict[str, str] = {}  # placeholder_name → detected_value

    # ── Detect and replace project-specific values ────────────────
    # Each pattern: (regex, placeholder_name, description)
    # Order matters — more specific patterns before generic ones.

    # Docker image names: "myapp:latest", "myapp:v1.2"
    for m in re.finditer(
        r'(?:image:\s*|docker\s+(?:build|push|tag)\s+-t\s+)'
        r'([a-z][a-z0-9._/-]+):(\S+)',
        template,
    ):
        img_name = m.group(1)
        img_tag = m.group(2)
        if img_name not in ("golang", "alpine", "node", "python", "ubuntu",
                            "debian", "nginx", "redis", "postgres", "mysql"):
            placeholders["IMAGE_NAME"] = img_name
            template = template.replace(
                f"{img_name}:{img_tag}", "{{IMAGE_NAME}}:{{IMAGE_TAG}}"
            )
            placeholders["IMAGE_TAG"] = img_tag

    # Go build output paths: "go build -o bin/app ./cmd/app"
    for m in re.finditer(r'go build\s+-o\s+(\S+)\s+(\./\S+)', template):
        out_path = m.group(1)
        src_path = m.group(2)
        placeholders["BUILD_OUTPUT"] = out_path
        placeholders["APP_SOURCE"] = src_path
        template = template.replace(out_path, "{{BUILD_OUTPUT}}")
        template = template.replace(src_path, "{{APP_SOURCE}}")

    # Go version in FROM: "golang:1.22-alpine"
    for m in re.finditer(r'golang:(\d+\.\d+)(-\w+)?', template):
        ver = m.group(1)
        variant = m.group(2) or ""
        placeholders["GO_VERSION"] = ver
        template = template.replace(
            f"golang:{ver}{variant}",
            f"golang:{{{{GO_VERSION}}}}{variant}",
        )

    # Node version: "node:20", "node:20-alpine"
    for m in re.finditer(r'node:(\d+)(-\w+)?', template):
        ver = m.group(1)
        variant = m.group(2) or ""
        placeholders["NODE_VERSION"] = ver
        template = template.replace(
            f"node:{ver}{variant}",
            f"node:{{{{NODE_VERSION}}}}{variant}",
        )

    # Python version: "python:3.12", "python:3.12-slim"
    for m in re.finditer(r'python:(\d+\.\d+)(-\w+)?', template):
        ver = m.group(1)
        variant = m.group(2) or ""
        placeholders["PYTHON_VERSION"] = ver
        template = template.replace(
            f"python:{ver}{variant}",
            f"python:{{{{PYTHON_VERSION}}}}{variant}",
        )

    # Go version in setup-go: "go-version: '1.22'" or "go-version: 1.22"
    for m in re.finditer(r"go-version:\s*['\"]?(\d+\.\d+)['\"]?", template):
        ver = m.group(1)
        if "GO_VERSION" not in placeholders:
            placeholders["GO_VERSION"] = ver
        template = template.replace(m.group(0), f"go-version: '{{{{GO_VERSION}}}}'")

    # EXPOSE port in Dockerfile
    for m in re.finditer(r'EXPOSE\s+(\d+)', template):
        port = m.group(1)
        placeholders["APP_PORT"] = port
        template = template.replace(f"EXPOSE {port}", "EXPOSE {{APP_PORT}}")

    # Branch names in CI: "branches: [main]", "branches: [main, develop]"
    for m in re.finditer(r'branches:\s*\[([^\]]+)\]', template):
        branches = m.group(1)
        placeholders["MAIN_BRANCH"] = branches.split(",")[0].strip().strip("'\"")

    # git-town main branch
    for m in re.finditer(r'main\s*=\s*"(\w+)"', template):
        branch = m.group(1)
        placeholders["MAIN_BRANCH"] = branch
        template = template.replace(f'main = "{branch}"', 'main = "{{MAIN_BRANCH}}"')

    # Perennial branches in git-town
    for m in re.finditer(r'perennials\s*=\s*\[([^\]]+)\]', template):
        branches = m.group(1)
        placeholders["PERENNIAL_BRANCHES"] = branches.strip()

    # rm -rf paths in clean targets
    for m in re.finditer(r'rm\s+-rf\s+([\w/ ]+)', template):
        paths = m.group(1).strip()
        placeholders["CLEAN_PATHS"] = paths
        template = template.replace(
            f"rm -rf {paths}", "rm -rf {{CLEAN_PATHS}}"
        )

    # ── Build template filename ──────────────────────────────────
    template_name = f.path.replace("/", "-").replace("\\", "-").lstrip(".-")
    template_name = f"{template_name}.hbs"

    # ── Add template header ──────────────────────────────────────
    ext = Path(f.path).suffix
    comment_char = "#"
    if ext in (".json",):
        header = ""  # JSON has no comments
    else:
        placeholder_docs = "\n".join(
            f"{comment_char}   {{{{{k}}}}} = {v}"
            for k, v in sorted(placeholders.items())
        )
        header = (
            f"{comment_char} Template: {f.path}\n"
            f"{comment_char} Generated by stack-enforcer-creator\n"
            f"{comment_char}\n"
            f"{comment_char} Placeholders detected:\n"
            f"{placeholder_docs}\n"
            f"{comment_char}\n\n"
        ) if placeholders else (
            f"{comment_char} Template: {f.path}\n"
            f"{comment_char} No project-specific values detected — review manually.\n\n"
        )

    return template_name, header + template, placeholders


def generate_scaffold_plan(analysis: StackAnalysis) -> dict:
    """Generate a machine-readable scaffold blueprint as JSON."""
    plan = {
        "stack_summary": analysis.stack_summary,
        "categories": {},
        "scaffold_order": [],
        "cross_references": [],
        "files": [],
    }

    order = [
        "packages", "linting", "git-workflow", "git-hooks", "build",
        "testing", "containers", "ci", "k8s", "infra", "deploy",
        "docs", "security", "release", "observability",
    ]
    for cat in order:
        if cat in analysis.categories:
            plan["scaffold_order"].append(cat)

    for cat, cat_files in analysis.categories.items():
        cat_name = CATEGORY_META.get(cat, (cat.title(), ""))[0]
        plan["categories"][cat] = {
            "display_name": cat_name,
            "file_count": len(cat_files),
            "files": [f.path for f in cat_files],
        }

    for cr in analysis.cross_refs:
        plan["cross_references"].append({
            "source": cr.source_file,
            "target": cr.target_file,
            "relationship": cr.relationship,
            "detail": cr.detail,
        })

    for f in analysis.files:
        file_entry = {
            "path": f.path,
            "role": f.role,
            "category": f.category,
            "line_count": f.line_count,
            "action": "create",  # Default action for scaffolding
            "targets": [
                {"name": t.name, "description": t.description}
                for t in f.targets
            ],
        }
        plan["files"].append(file_entry)

    return plan


def write_output(analysis: StackAnalysis, output_dir: Path, json_mode: bool = False) -> None:
    """Write all generated output to the output directory."""
    if json_mode:
        # JSON mode: print the scaffold plan to stdout
        plan = generate_scaffold_plan(analysis)
        plan["files_detail"] = []
        for f in analysis.files:
            plan["files_detail"].append({
                "path": f.path,
                "role": f.role,
                "category": f.category,
                "line_count": f.line_count,
                "summary": f.summary,
                "patterns": f.patterns,
                "targets": [asdict(t) for t in f.targets],
                "cross_refs": f.references_files,
            })
        print(json.dumps(plan, indent=2, ensure_ascii=False))
        return

    # Create output directories
    refs_dir = output_dir / "references"
    refs_dir.mkdir(parents=True, exist_ok=True)
    res_dir = output_dir / "resources" / "templates"
    res_dir.mkdir(parents=True, exist_ok=True)

    # 1. Stack anatomy (top-level reference)
    anatomy = generate_stack_anatomy(analysis)
    (refs_dir / "stack-anatomy.md").write_text(anatomy, encoding="utf-8")
    print(f"  Created: {refs_dir}/stack-anatomy.md")

    # 2. Per-category reference documents
    for cat, cat_files in sorted(analysis.categories.items()):
        ref_content = generate_category_reference(cat, cat_files)
        ref_filename = f"{cat}.md"
        (refs_dir / ref_filename).write_text(ref_content, encoding="utf-8")
        print(f"  Created: {refs_dir}/{ref_filename}")

    # 3. Templates (templatized versions of key files)
    template_count = 0
    all_placeholders: dict[str, dict] = {}  # filename → {placeholder: detected_value}
    for f in analysis.files:
        result = generate_template(f, Path(analysis.root_path))
        if result:
            tpl_name, tpl_content, placeholders = result
            (res_dir / tpl_name).write_text(tpl_content, encoding="utf-8")
            print(f"  Created: {res_dir}/{tpl_name}")
            template_count += 1
            if placeholders:
                all_placeholders[tpl_name] = {
                    "source_file": f.path,
                    "placeholders": placeholders,
                }

    # 3b. Template context (documents all detected placeholders)
    if all_placeholders:
        # Collect unique placeholders across all templates
        unique_placeholders: dict[str, str] = {}
        for tpl_info in all_placeholders.values():
            unique_placeholders.update(tpl_info["placeholders"])

        context_doc = {
            "description": (
                "Placeholder values detected from the source project. "
                "When scaffolding, the agent asks the user for values "
                "or infers them from the target project."
            ),
            "placeholders": {
                k: {"detected_value": v, "description": f"TODO: describe what {k} means"}
                for k, v in sorted(unique_placeholders.items())
            },
            "templates": all_placeholders,
        }
        ctx_path = output_dir / "resources" / "template_context.json"
        ctx_path.write_text(
            json.dumps(context_doc, indent=2, ensure_ascii=False) + "\n",
            encoding="utf-8",
        )
        print(f"  Created: {ctx_path} ({len(unique_placeholders)} placeholders)")

    # 4. Scaffold plan (JSON blueprint)
    plan = generate_scaffold_plan(analysis)
    plan_path = output_dir / "resources" / "scaffold_plan.json"
    plan_path.write_text(
        json.dumps(plan, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    print(f"  Created: {plan_path}")

    # 5. Selective reading table (paste into SKILL.md)
    reading_table_path = output_dir / "resources" / "selective_reading_table.md"
    table_lines = [
        "## Selective Reading Rule",
        "",
        "Route to the reference matching the current task:",
        "",
        "| Reference | When to read |",
        "|-----------|-------------|",
        "| `references/stack-anatomy.md` | Always read first — provides the overall stack map and scaffold order |",
    ]
    for cat in sorted(analysis.categories.keys()):
        cat_name = CATEGORY_META.get(cat, (cat.title(), ""))[0]
        cat_files_list = ", ".join(f.filename for f in analysis.categories[cat])
        table_lines.append(
            f"| `references/{cat}.md` | When working with {cat_name.lower()} ({cat_files_list}) |"
        )
    table_lines.extend([
        "",
        "**Do NOT read all reference files.** Read `stack-anatomy.md` first,",
        "then load only the category reference matching the current task.",
    ])
    reading_table_path.write_text("\n".join(table_lines) + "\n", encoding="utf-8")
    print(f"  Created: {reading_table_path}")

    # Summary
    print(f"\nReverse-engineered {len(analysis.files)} files across "
          f"{len(analysis.categories)} categories.")
    print(f"Generated {len(analysis.categories) + 1} reference docs, "
          f"{template_count} templates, 1 scaffold plan.")
    print(f"\nOutput at: {output_dir}/")
    print("\nNext steps:")
    print("  1. Review references/ for accuracy — the parser extracts")
    print("     structure but the agent adds domain understanding")
    print("  2. Edit templates in resources/templates/ — replace")
    print("     project-specific values with {{PLACEHOLDERS}}")
    print("  3. Copy selective_reading_table.md content into your SKILL.md")
    print("  4. Add scaffold steps to your SKILL.md that reference these files")


# ── CLI ──────────────────────────────────────────────────────────


def main():
    parser = argparse.ArgumentParser(
        description="Reverse-engineer a project's tooling stack into skill knowledge",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=(
            "Examples:\n"
            "  # Scan an entire project\n"
            "  python reverse_engineer.py ./my-project --output ./skill-output\n"
            "\n"
            "  # Scan specific files and directories\n"
            "  python reverse_engineer.py ./my-project \\\n"
            "    --paths Makefile .github/ lefthook.yml \\\n"
            "    --output ./skill-output\n"
            "\n"
            "  # JSON output for programmatic use\n"
            "  python reverse_engineer.py ./my-project --json\n"
        ),
    )
    parser.add_argument(
        "root",
        type=Path,
        help="Project root directory to scan",
    )
    parser.add_argument(
        "--paths",
        nargs="*",
        type=Path,
        help="Specific files or directories to scan (relative to root). "
        "If omitted, scans the entire root directory.",
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=None,
        help="Output directory for generated references and templates. "
        "Required unless using --json.",
    )
    parser.add_argument(
        "--json",
        action="store_true",
        help="Print scaffold plan as JSON to stdout (no files written)",
    )

    args = parser.parse_args()

    if not args.root.exists():
        print(f"ERROR: Root path does not exist: {args.root}", file=sys.stderr)
        sys.exit(1)

    if not args.json and not args.output:
        parser.error("--output is required (or use --json for stdout)")

    # Resolve specific paths relative to root
    specific = None
    if args.paths:
        specific = []
        for p in args.paths:
            resolved = (args.root / p) if not p.is_absolute() else p
            if not resolved.exists():
                print(f"WARNING: Path does not exist, skipping: {resolved}", file=sys.stderr)
            else:
                specific.append(resolved)
        if not specific:
            print("ERROR: No valid paths to scan", file=sys.stderr)
            sys.exit(1)

    print(f"Scanning: {args.root}" + (f" ({len(specific)} specific paths)" if specific else ""))
    analysis = analyze_stack(args.root, specific)

    if not analysis.files:
        print("No recognized tooling/config files found.", file=sys.stderr)
        print("The scanner looks for Makefiles, CI configs, git hooks, linters, etc.", file=sys.stderr)
        sys.exit(1)

    write_output(analysis, args.output, json_mode=args.json)


if __name__ == "__main__":
    main()
