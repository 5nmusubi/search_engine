# Rules Consolidation Guide

The `rules-guardian` skill manages all rules located in the `.agents/rules/` directory.

## Consolidation
To consolidate multiple small rule files into a comprehensive one:
1. Identify overlapping or outdated markdown files in `.agents/rules/`.
2. Extract the non-redundant core rules and constraints from each file.
3. Use a unified naming convention (e.g., merging `IaC-CICD.md` and `dev-lifecycle.md` into `gitops-cicd.md`).
4. Ensure the new rule covers the domain comprehensively without overly long documents.

## Safety and Preservation
How do I ensure core workflows like TDD and GitOps are not lost?
When consolidating, you must:
- Never delete a rule without confirming its core constraints are preserved in the new file.
- Look at project-specific mandates (e.g., `-lock=false` for Terraform, or specific toolchain boundaries).
- Always ensure `principle.md` and `require-tdd.md` remain intact as the foundational rules.
