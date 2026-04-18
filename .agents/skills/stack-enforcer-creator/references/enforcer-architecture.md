# Enforcer Architecture Reference

This reference explains the anatomy of a created stack-enforcer skill
and how its four operating modes work. Read this FIRST before creating
or reviewing any enforcer skill.

## What an Enforcer Skill Is

An enforcer skill is a self-contained Level 5 skill that encodes
deep knowledge about a specific development tooling stack. It is
not a generic "devops helper" — it knows the exact Makefile targets,
CI job structure, hook configuration, linter rules, and cross-file
dependencies of a specific project's stack, and it can reproduce
that stack elsewhere.

The enforcer sits in `.agents/skills/<name>/` and activates
automatically when the agent detects stack-related work. Once
active, it provides four capabilities through its mode router.

## The Four Modes

**Mode A (Scaffold)** handles creating, editing, and deleting stack
configuration files. When scaffolding a new project, the enforcer
reads `references/stack-anatomy.md` for the overall map, then reads
the relevant category reference for detailed conventions, then uses
templates from `resources/templates/` to create files. For editing
existing files, it reads the current file first and merges changes
without overwriting user customizations. For deletions, it checks
cross-references before removing anything.

**Mode B (Context)** answers questions about the stack. When the user
asks "why does our Makefile have `test: lint`?", the enforcer reads
the build-tools reference to explain the dependency chain. When the
user asks "how does CI connect to hooks?", it reads stack-anatomy.md
to explain the cross-reference flow. Context mode is purely
informational — it reads and explains, it does not modify files.

**Mode C (Self-Repair)** activates when the user reports an error
after a stack change. It runs `scripts/diagnose_error.py` to match
the error against known failure patterns, identifies the root cause,
checks for cross-reference breaks, and applies the minimal fix. The
critical constraint is "never apply the same fix twice" — if a fix
didn't work, the enforcer must try a fundamentally different approach.

**Mode D (Rules)** generates `.agents/rules/*.md` files that enforce
stack conventions even when the enforcer skill is not active. Rules
are the agent's passive constraints — they shape behavior on every
prompt (Always On) or when contextually relevant (Model Decision,
Glob Pattern). The enforcer runs `scripts/generate_rules.py` to
produce rules from the project's actual stack configuration.

## File Structure

Every enforcer skill follows the same directory structure. The
references contain stack knowledge, the resources contain templates,
the scripts contain operational tools, and the evals contain
trigger tests.

The SKILL.md is the control center — it contains the mode router,
the selective reading table, and the step-by-step instructions for
each mode. The agent reads SKILL.md first, then loads references
on demand based on the selective reading table.

## Cross-References Are the Key Insight

The most valuable part of an enforcer is not the individual file
references — it's the cross-reference map in `stack-anatomy.md`.
This map shows how files depend on each other: CI workflows call
Makefile targets, hooks run the same linters as CI, git-town branch
conventions affect CI branch filters.

Without cross-reference awareness, the agent can scaffold individual
files correctly but break the system as a whole. With it, the agent
knows that renaming a Makefile target also requires updating the CI
workflow and lefthook config that call it.

## How Enforcers Differ from Direct Skills

A direct skill (like a "Makefile helper") does the work immediately
when triggered. An enforcer was *created from* a specific project's
actual configuration, so it carries institutional knowledge — not
just "how to write a Makefile" but "how THIS team's Makefile works,
why it's structured this way, and what other files depend on it."

This is why the creation process (Phase 3: Review and Enrich) is so
important. The reverse-engineer script captures structure; the human
and agent together add the WHY. An enforcer without WHY is just a
template system. An enforcer with WHY is organizational knowledge
encoded as agent instructions.
