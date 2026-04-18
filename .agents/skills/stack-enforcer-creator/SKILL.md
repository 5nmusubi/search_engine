---
name: stack-enforcer-creator
description: >-
  Creates self-contained stack-enforcer skills from existing projects.
  Point it at a project with Makefiles, CI workflows, git hooks,
  linters, Docker configs, or any dev tooling — it reverse-engineers
  the stack and produces a portable skill that can scaffold the same
  stack elsewhere, answer questions about it, diagnose errors, and
  generate .agents/rules/ for compliance. Use when the user wants to
  create a skill from an existing stack, package a project's tooling
  as a reusable skill, turn their DevOps/GitOps/CI setup into
  something other projects can adopt, or says "create a skill to
  enforce our stack." Also activate when the user mentions enforcer
  skill, stack scaffolding skill, or tooling standardization.
metadata:
  author: team
  version: "1.0.0"
  category: skill-authoring
  complexity: advanced
compatibility: >-
  Google Antigravity 1.14.2+, Claude Code 1.0+, Gemini CLI 2.0+.
  Requires Python 3.11+ for analysis and generation scripts.
---

# Stack Enforcer Creator

Creates portable, self-contained stack-enforcer skills from existing
projects. Like `rag-skill-forge` creates skills with built-in RAG
retrieval, this creator produces skills with built-in stack knowledge
— the ability to scaffold, explain, self-repair, and enforce a
specific development tooling stack.

**What goes in → what comes out:**

The user provides a project directory containing tooling configs
(Makefile, Justfile, .github/workflows/, lefthook.yml, .golangci.yml,
Dockerfile, git-town.toml, etc.). The creator analyzes these files,
extracts targets, commands, cross-references, and patterns, then
produces a complete Level 5 skill that can:

1. **Scaffold** the same stack in new projects (create/edit/delete)
2. **Provide context** about conventions and design decisions
3. **Self-repair** when its advice causes build, CI, or hook errors
4. **Generate .agents/rules/** to enforce conventions when the skill
   is not active

The created skill recognizes 100+ config file types across 15
categories (build, CI, git hooks, linting, testing, packages,
containers, Kubernetes, infrastructure, deployment, docs, security,
release, observability).

---

## When to use this skill

- User wants to create a skill from their project's existing tooling
- User wants to package a DevOps/GitOps/CI stack as a reusable skill
- User mentions "create a skill to enforce our stack/framework"
- User wants to standardize tooling across multiple projects
- User says "turn our tooling into a skill that other projects can use"
- User mentions "enforcer skill", "stack skill", or "tooling skill"

## When NOT to use this skill

- User wants to scaffold tooling directly (use an existing enforcer)
- User wants to create a RAG skill from documentation (use @rag-skill-forge)
- User wants to run an existing enforcer's scripts
- User is asking about rules or workflows, not creating skills

---

## Selective Reading Rule

| Reference | Status | When to read |
|-----------|--------|-------------|
| `references/enforcer-architecture.md` | REQUIRED | Always read first — explains what a created enforcer skill contains and how its 4 modes work |
| `references/analysis-guide.md` | Optional | When analyzing the source project or reviewing reverse_engineer.py output |
| `references/rule-generation-guide.md` | Optional | When discussing how the created skill will generate compliance rules |
| `references/customization-guide.md` | Optional | When the user wants to customize the created skill beyond defaults |

**Do NOT read all references upfront.**

---

## Phase 1: Understand What the User Wants

### 1.1 Identify the source material

The user provides stack knowledge through one or more of these methods:

**Method A — @ mentioned files or directories.** The user @ mentions
files in the Antigravity chat (e.g., `@Makefile`, `@.github/workflows/`,
`@lefthook.yml`). These files exist on disk and the agent can both
read their contents and pass their filesystem paths to scripts. This
is the preferred method — the reverse-engineer script can parse
targets, detect cross-references, and categorize files automatically.

**Method B — Pasted or described content.** The user pastes config
file contents, shares snippets from documentation, describes a stack
they want to adopt but haven't implemented yet, or provides sample
configs from a blog post or another project. This content exists only
in the conversation context, not on disk.

**Method C — Both.** The user @ mentions some files from their current
project AND pastes additional samples or documentation for tools they
want to add.

Determine which method applies, then ask (or infer from context):

1. **What files or content represent the stack?** Collect all sources.
2. **Which tools/files to include?** The user may want to focus on
   specific tools (e.g., "just learn from our Makefile and CI").
3. **What should the enforcer be named?** Must be kebab-case, under
   64 characters. Convention: `<stack-name>-enforcer` (e.g.,
   `gitops-enforcer`, `fullstack-cicd-enforcer`, `go-devtools-enforcer`).
4. **Custom description?** If the user provides one, use it. If not,
   the creator auto-generates from detected categories.

### 1.2 Confirm the plan

Before running the analysis, summarize what will happen:

"I'll analyze your [files / pasted configs / project], learning from
the [list the tools detected]. The output will be a complete skill
called `<n>` that can scaffold this same stack in other projects,
answer questions about it, fix errors when things break, and generate
compliance rules. Sound good?"

---

## Phase 2: Analyze the Source Material

### 2.0 Route by input method

**If the user @ mentioned files or pointed to a directory (Method A):**
-> Go to **2.1** — run the script directly against the filesystem.

**If the user pasted content or described configs (Method B):**
-> Go to **2.1b** — materialize the content to disk first.

**If both (Method C):**
-> Go to **2.1b** first to save the pasted content alongside the
existing files, then run **2.1** against the combined directory.

### 2.1 Run the reverse-engineer script (Method A)

**Do not manually read and analyze the config files.** The
reverse-engineer script parses targets, detects cross-references,
categorizes files, and generates structured references systematically.

```bash
python .agents/skills/stack-enforcer-creator/scripts/create_enforcer.py \
  --name <skill-name> \
  --source <project-path> \
  --output <output-parent-dir>
```

To analyze only specific @ mentioned files:

```bash
python .agents/skills/stack-enforcer-creator/scripts/create_enforcer.py \
  --name <skill-name> \
  --source <project-path> \
  --source-paths Makefile .github/ lefthook.yml
```

The script runs the full pipeline automatically:
1. Analyzes the source project with `reverse_engineer.py`
2. Generates stack-anatomy and per-category references
3. Creates templatized config files in `resources/templates/`
4. Writes the enforcer's SKILL.md with 4-mode workflow
5. Copies operational scripts (validate, diagnose, generate-rules)
6. Generates trigger test prompts and AGENTS.md companion

### 2.1b Materialize pasted content (Method B)

When the user provides config content inline (pasted text, code
blocks, described configurations) rather than @ mentioned files:

1. **Create a temporary directory** to hold the materialized files:
   ```bash
   mkdir -p /tmp/stack-source
   ```

2. **Write each pasted config to a file** with its correct filename.
   The filename matters — `reverse_engineer.py` identifies tools by
   filename (e.g., `Makefile`, `lefthook.yml`, not `config1.txt`):
   ```bash
   # Write the user's pasted Makefile content
   cat > /tmp/stack-source/Makefile << 'EOF'
   <pasted content>
   EOF
   ```

3. **Recreate the directory structure** if the user pasted CI
   workflows or nested configs:
   ```bash
   mkdir -p /tmp/stack-source/.github/workflows
   # Write workflow content to the correct path
   ```

4. **Then run 2.1** against the temporary directory:
   ```bash
   python .agents/skills/stack-enforcer-creator/scripts/create_enforcer.py \
     --name <skill-name> \
     --source /tmp/stack-source \
     --output <output-parent-dir>
   ```

For **Method C** (both @ mentioned files and pasted content), copy
the @ mentioned files into the temp directory alongside the pasted
content so the script sees everything in one place.

### 2.2 If the script fails

If `reverse_engineer.py` finds no recognized files, it means the
source content uses tooling not in the taxonomy (100+ types are
recognized). In this case:

1. Ask the user which files are their stack config files
2. Read them directly from context and understand their structure
3. Create the enforcer skill by hand following the architecture in
   `references/enforcer-architecture.md`

---

## Phase 3: Review and Enrich the Output

The script extracts structure but the agent adds understanding.
This phase is where the skill goes from mechanical to valuable.

### 3.1 Read the generated stack-anatomy.md

Open `<output>/<name>/references/stack-anatomy.md` and check:

- Does the cross-reference section capture all file dependencies?
- Is the scaffold order correct? (packages → linting → build → hooks → CI)
- Are there implicit dependencies the parser missed?

Add any missing cross-references or ordering notes.

### 3.2 Enrich category references

For each category reference (`build.md`, `ci.md`, etc.), the parser
captured targets, commands, and patterns. Now add the **WHY**:

- **Why does the Makefile have `test: lint` as a dependency?** The
  parser sees the dependency chain. The reference should explain
  that lint runs first to catch style issues before expensive tests.

- **Why does the CI workflow pin actions to `@v4` not `@latest`?**
  The parser notes the pinning pattern. The reference should explain
  that floating refs break without warning.

- **Why does lefthook use `parallel: true` for pre-commit but not
  pre-push?** The parser detects the setting. The reference should
  explain that independent checks (lint go, lint yaml) can run
  concurrently, but sequential dependencies need ordered execution.

### 3.3 Customize templates

Review `resources/templates/`. The reverse-engineer script captures
the literal content of each config file. For the templates to be
reusable across projects, replace project-specific values:

- Repository names → `{{PROJECT_NAME}}`
- Team names → `{{TEAM_NAME}}`
- Specific versions → `{{GO_VERSION}}`, `{{NODE_VERSION}}`
- Hardcoded paths → `{{APP_PATH}}`, `{{OUTPUT_DIR}}`

### 3.4 Write the description

If the auto-generated description is too generic, write a specific
one following the "pushy description" pattern:

```yaml
description: >-
  Scaffolds and enforces a Go+Docker GitOps stack with Makefile
  build targets, GitHub Actions CI/CD with lint→test→build chain,
  lefthook pre-commit hooks with golangci-lint, and git-town
  branching config. Creates, edits, or deletes stack files and
  generates .agents/rules/ for compliance. Also fixes broken CI,
  build failures, and hook errors. Activate when the user mentions
  stack setup, CI pipeline, git hooks, Makefile targets, or asks
  to fix broken builds — even for quick changes.
```

---

## Phase 4: Generate Compliance Rules

The enforcer skill can generate `.agents/rules/` files. Test this
capability now so the user sees the full output.

```bash
python <output>/<name>/scripts/generate_rules.py \
  --root <source-project> \
  --output <output>/<name>/examples/sample-rules/ \
  --check-size
```

This produces sample rules showing what the enforcer will generate
when installed in a project. Review the output:

- Are activation modes correct? (Always On for universal rules,
  Glob Pattern for file-scoped, Model Decision for contextual)
- Are all rules under 12,000 characters?
- Do Always On rules stay under 3,000 characters?
- Does each rule explain WHY, not just WHAT?

---

## Phase 5: Present to the User

Show the user the complete created skill:

1. **Directory tree** — show all files in the created skill
2. **SKILL.md summary** — the description and 4 operating modes
3. **Category coverage** — which tools were analyzed and referenced
4. **Sample rules** — what compliance rules the enforcer generates
5. **AGENTS.md snippet** — for the user to add to their project
6. **Installation instructions** — copy to `.agents/skills/<name>/`
7. **Test prompts** — 2–3 prompts the user can try to verify it works

Suggest the user test the enforcer in a clean project to verify
scaffolding works end-to-end.

---

## Phase 6: Iterate if Needed

If the user wants changes:

- **More categories** → re-run with different `--source-paths`
- **Better references** → edit the generated references directly
- **Different rules** → edit `generate_rules.py` in the created skill
- **Custom scripts** → add scripts to the created skill's `scripts/`

The created skill is a complete, self-contained directory. The user
owns it and can modify anything — it doesn't depend on the creator
after generation.

---

## Constraints

- **NEVER** overwrite an existing skill directory without confirming
  with the user first.
- **ALWAYS** run `create_enforcer.py` rather than manually building
  the enforcer — the script ensures structural consistency.
- **ALWAYS** enrich the generated references with WHY explanations
  in Phase 3 — mechanical output alone is not enough.
- **NEVER** hardcode project-specific values in the SKILL.md body.
  Those belong in `resources/templates/` as `{{PLACEHOLDERS}}`.

---

## Quick Reference: What the Creator Produces

```
<name>/                          # The created enforcer skill
├── SKILL.md                     # 4-mode workflow (scaffold/context/repair/rules)
├── README.md                    # Installation and usage guide
├── AGENTS_MD_SNIPPET.md         # Paste into project's AGENTS.md
├── references/
│   ├── stack-anatomy.md         # Overall stack map + cross-references
│   ├── <category>.md            # Per-category deep reference (build, ci, etc.)
│   └── rule-authoring.md        # How to write .agents/rules/ files
├── resources/
│   ├── templates/               # Templatized config files (.hbs)
│   ├── scaffold_plan.json       # Machine-readable blueprint
│   └── selective_reading_table.md  # For pasting into SKILL.md
├── scripts/
│   ├── validate_stack.py        # Cross-ref and convention checker
│   ├── generate_rules.py        # Compliance rule generator
│   └── diagnose_error.py        # Error diagnosis engine
└── evals/
    └── trigger_prompts.json     # Trigger test prompts
```
