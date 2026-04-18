# Customization Guide

How to customize a created enforcer skill beyond its defaults.
Read when the user wants to extend, modify, or adapt the enforcer
for their specific workflow.

## Adding New Config File Types

The reverse-engineer script recognizes 100+ file types. If the
source project uses a file the script doesn't recognize, you have
two options.

First, add a manual reference. Create a new file in the enforcer's
`references/` directory (e.g., `references/custom-tooling.md`) and
write the conventions manually. Update the selective reading table
in SKILL.md to include the new reference. Update `stack-anatomy.md`
to show how the custom file connects to the rest of the stack.

Second, extend the taxonomy. Open `reverse_engineer.py` in the
creator's scripts and add a new entry to `ROLE_PATTERNS`. The format
is `(glob_pattern, role_name, category_name)`. Add a parser function
in the `PARSERS` dict if the file has structured content worth
extracting (targets, commands, etc.).

## Adding Custom Validation Rules

The enforcer's `validate_stack.py` checks cross-references and
conventions. To add project-specific checks, edit the
`check_conventions()` function in the created skill's copy of the
script. For example, to enforce that all Makefile targets have
documentation comments, add a check that scans for `##` comments
above each target.

## Changing Rule Generation

The enforcer generates five rule categories by default. To change
what gets generated, edit `generate_rules.py` in the created skill.

To add a new rule: write a `rule_<name>()` function that returns
`(filename, content)`, then call it from `generate_rules()` with
an appropriate stack detection condition.

To remove a rule: delete or comment out the function call in
`generate_rules()`. The template function can remain for future use.

To change activation modes: edit the `<!-- activation: ... -->`
comment at the top of the rule template function.

## Multi-Stack Enforcers

An enforcer typically encodes one stack. For organizations with
multiple stack variants (e.g., Go+Docker for backend, Node+Vite for
frontend), create separate enforcers — `go-backend-enforcer` and
`node-frontend-enforcer`. Each enforcer's description should clearly
state its scope so the agent doesn't confuse them.

If variants share common elements (commit format, editorconfig),
extract those into Always On workspace rules outside any enforcer,
and have each enforcer's rules handle only the variant-specific
conventions.

## Keeping Enforcers Current

Stacks evolve. When the source project updates its tooling (new
CI actions, linter version bump, new make target), the enforcer's
references become stale. Two maintenance approaches exist.

Reactive: when the enforcer gives outdated advice, update the
affected reference file directly and bump the version in SKILL.md
frontmatter. This is the minimum viable maintenance.

Proactive: re-run the creator periodically against the source
project. Compare the new output with the existing enforcer and
merge changes. This catches drift before it causes errors.
