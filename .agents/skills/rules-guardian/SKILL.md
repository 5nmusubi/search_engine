---
name: rules-guardian
description: Creates, modifies, and ensures the order and coherence of project rules in .agents/rules/. Use to keep rules unified, consistent, and strictly non-redundant. Guarantees new workflow adjustments do not conflict with existing boundaries.
# allowed-tools: Read, Write, Edit, Glob, Grep, Bash
metadata:
  author: team
  version: "1.5.0"
---

# Rules Guardian

This skill manages, creates, and maintains the order and coherence of AI agent instructions inside the `.agents/rules/` directory. As the project ecosystem evolves, it acts as a guardian — ensuring new capabilities are documented with maximum consistency and zero redundancy, while preserving critical operations like GitOps and TDD patterns.

## Language Requirement

All files under `.agents/rules/` **MUST be written in English.** This applies to:
- Every rule file (`*.md`) — titles, headings, body text, bullet points, code comments
- YAML frontmatter `description` fields — English trigger phrases only (no kanji, no romaji)
- Inline examples and constraint summaries

When creating or editing a rule file, **reject any non-English content** and rewrite it in English before saving.
This SKILL.md itself is written in English as the authoritative reference for that standard.

## When to use this skill

- To consolidate multiple small rule files into a comprehensive one.
- To format `.agents/rules/*.md` files following markdown best practices.
- To remove deprecated or conflicting instructions from the ruleset.
- When the user asks to "refactor rules" or "clean up agent instructions".

## When NOT to use this skill

- When editing application source code or tests.
- When configuring actual CI/CD YAML files (like `.github/workflows/`), unless specifically extracting rules from them.

## Steps

1. **Analyze existing rules:** Read the `.agents/rules/` directory to identify overlapping or outdated markdown files.

2. **Audit YAML frontmatter — apply `model_decision`-first policy:**

   The default trigger for any new or updated rule is **`model_decision`**. Only keep `always_on` for rules that are truly universal across *every* request (e.g., language/comment style, core TDD mandate). Ask yourself:

   > "Is there any coding request where this rule should NOT apply?"
   > - If **yes** → `model_decision` with a smart description
   > - If **no** → `always_on`

   | Trigger | Use when |
   |---|---|
   | `always_on` | Applies to literally every request: language rules, TDD mandate, core testing principles |
   | `model_decision` | Topic-specific: GitOps, Poetry architecture, LLM stack, test structure, research workflow |

   **Writing a description that always activates when needed:**

   The `description` must answer **"What would the user say when they have this problem?"** — not what the rule covers or its capabilities. This is the most common authoring mistake.

   Two kinds of keywords — only one belongs in `description`:

   | Kind | Example | Include? |
   |---|---|---|
   | ✅ **Trigger phrase** (user's words when hitting a problem) | `font too small`, `text overflows`, `fix layout`, `agentic workflow` | YES |
   | ❌ **Attribute / outcome** (rule author describing the rule) | `typography`, `readability`, `CSS design principles`, `mathematical optimization` | NO |

   Self-test before writing each keyword:
   > *"Would a user type this word when asking for help?"*
   > - If **yes** → include it.
   > - If it describes the rule's domain from the outside → drop it.

   Structural rules (from `references/formatting-guide.md`):

   ```yaml
   # ✅ Correct: user-facing trigger phrases, single line
   description: fix layout, text overflow, font too small, hard to read, slide design, CSS fix

   # ❌ Wrong: attribute nouns, rule author's perspective
   description: CSS design, typography, readability, mathematical optimization

   # ❌ Wrong: > block scalar causes the description to render as ">"
   description: >
     GitOps lifecycle — activate when working with…
   ```

   - **Keep it to one line** — never use `>` or `|` block scalars.
   - **Mine trigger phrases from**: problem reports (`"text is too small"`), action requests (`fix layout`), error messages/symptoms (`text overflow`, `overlap`), file/tool names users mention.
   - See `references/formatting-guide.md` for the full decision matrix and before/after examples.


3. **Draft the refactor:** Use `resources/template.md` (if applicable) to structure the unified rule file.

4. **Verify Constraints:** Ensure that core workflows (like TDD, GitOps deployment rules, and Poetry structures) are not lost during the consolidation.

5. **Run coverage audit:** Check if the new combined rules still cover all necessary prompts by evaluating `evals/coverage_queries.json` if available.

## Constraints

- **NEVER** delete a rule without confirming that its core constraints are preserved in the new consolidated file.
- **ALWAYS** use standard markdown formatting (e.g., proper header levels, lists, and code blocks).
- **ALWAYS** write every `.agents/rules/*.md` file in English — including headings, body text, YAML `description` fields, and inline comments. Non-English content in rules is a defect; fix it immediately.
- **NEVER** introduce Japanese or any other non-English language into rule files, even as parenthetical notes or partial annotations.
- **NEVER** exceed 250 characters for a `model_decision` rule's `description`, and ALWAYS keep its `content` under 250 characters as well.

---

## Self-Improvement

This skill improves its own documentation over time through two
mechanisms: reactive repair (when something breaks) and proactive
audit (testing whether references answer expected questions).

### Gap Tracking

When you cannot answer a user's question from the Selective Reading
table or the search results, **log the unanswered question**:

1. Add the question to `evals/coverage_queries.json` with the
   appropriate category and the reference file you expected to
   contain the answer (or `null` if no reference seemed relevant).
2. Note the gap in your response to the user: "This topic isn't
   covered in the current references. I've logged it for future
   documentation."

This turns every unanswered question into a future improvement.

### Coverage Audit

**Run the coverage audit proactively** — not just when something
breaks, but after adding references, after logging new gaps, or
when the user asks to improve the skill:

`uv run .agents/skills/rules-guardian/scripts/audit_coverage.py .agents/skills/rules-guardian --log`

The audit runs every query in `evals/coverage_queries.json` through
the search script and reports:
- **COVERED**: references answer this question well
- **WEAK**: references mention the topic but don't answer clearly
- **GAP**: references don't cover this topic at all
- **MISROUTED**: answer found, but in a different file than expected

For each GAP, research the topic and add a new section to the
appropriate reference file (or create a new reference file if the
topic doesn't fit existing ones). For each WEAK result, expand the
relevant section with more specific detail. For MISROUTED results,
update the Selective Reading table to route correctly.

### Reactive Repair

When the user reports that this skill's guidance doesn't work, is
outdated, or produces wrong results:

1. **Run the health check:**

   `uv run .agents/skills/rules-guardian/scripts/check_references.py .agents/skills/rules-guardian --log`

   This checks for stale files, dead references, outdated version
   pins, and URLs that may have changed.

3. **Identify the root cause.** Common patterns:
   - API/CLI commands changed → update the relevant reference file
   - Version numbers outdated → update pins in references and scripts
   - URL moved or broken → find the new URL and update
   - Pattern no longer recommended → research the current best practice

4. **Fix the affected files directly.** Edit the references/,
   resources/, or scripts/ files in place. The agent has permission
   to modify this skill's own files when the user confirms a fix.

5. **Bump the version** in the YAML frontmatter `metadata.version`.

6. **Run the coverage audit** after fixing to verify the fix
   actually improves coverage:

   `uv run .agents/skills/rules-guardian/scripts/audit_coverage.py .agents/skills/rules-guardian --log`

**Scope rule:** Self-improvement applies ONLY to this skill's own files.
Never modify sibling skills, rules, or workflow files during repair.
