---
name: memory-guardian
description: >-
  Setup, health-check, prune, refactor, and repair the .memory/
  persistent memory system and its .agents/rules/ files. Use when
  initializing memory, when the user says "setup memory," "check
  memory health," "prune memory," "refactor memory," "clean up
  memory," "fix memory rules," "repair rules," "memory guardian,"
  when indexes are out of sync, or when generating learned-rules
  from past mistakes.
---

# Memory Guardian

Single skill for the memory lifecycle. Routine operations (save,
recall, update TOC) are handled by the agent using native
Read/Write/Edit tools as instructed by rules. This skill is
invoked explicitly for structural operations the rules don't cover.

## Selective Reading Rule (MANDATORY)

| Resource | When to Read |
|----------|--------------|
| `examples/topic-file.md` | Before saving your first entry — learn the format |
| `examples/category-index.md` | Before creating a new `_index.md` |
| `examples/learned-rule.md` | Before generating a learned-rule from mistakes |
| `resources/rules/learned-template.md` | When filling placeholders for a new learned-rule |
| `resources/rules/memory-conscience.md` | When repairing or regenerating the conscience rule |

**Read only the resource matching the current operation.**

---

## Operation 1: Setup

Create `.memory/` tree and copy all rule templates to `.agents/rules/`.
Run once per project.

### Steps

1. Use **Read** on this skill's `resources/rules/` directory to list
   all `memory-*.md` template files.
2. For each template, use **Read** to get its content, then use
   **Write** to copy it to `.agents/rules/<same-filename>`.
   (Write auto-creates parent directories.)
3. Create the `.memory/` directory tree using **Write**:
   - `.memory/active-context.md` → `# Active Context\n\n_No context yet._\n`
   - For each category (`debugging-findings`, `project-conventions`,
     `api-quirks`, `architecture-decisions`, `mistakes`):
     - `.memory/<category>/general.md` → `# General\n\n`
     - `.memory/<category>/_index.md` → use the format from
       `examples/category-index.md` but with empty tables
   - `.memory/_index.md` → links to each category's `_index.md`
4. Use **Edit** to replace `{{MEMORY_TOC}}` in the installed
   `.agents/rules/memory-conscience.md` with the initial empty TOC:
   ```
   | Category | Topics (entries) | Total |
   |----------|-----------------|-------|
   | `debugging-findings` | _(empty)_ | 0 |
   | `project-conventions` | _(empty)_ | 0 |
   | `api-quirks` | _(empty)_ | 0 |
   | `architecture-decisions` | _(empty)_ | 0 |
   | `mistakes` | _(empty)_ | 0 |

   _Total: 0 entries_
   ```
5. Add `.memory/` to the project's `.gitignore`.

---

## Operation 2: Rebuild Indexes

Regenerate all `_index.md` files and the conscience rule's TOC when
they are out of sync with actual memory contents. This is the ONE
operation that uses a script because it walks the entire tree atomically.

```bash
python .agents/skills/memory-guardian/scripts/rebuild_indexes.py rebuild-indexes
```

Use after: bulk pruning, deleting files, or when the TOC shows
counts that don't match what you see in the topic files.

---

## Operation 3: Refactor

Deep structural reorganization of `.memory/`. Use when memory has
grown messy over time.

### Steps

1. Use **Read** + **Glob** to scan all topic files across all categories.
2. **Merge sparse topics**: If a topic file has only 1 entry, use
   **Read** to get the entry, use **Edit** to append it to `general.md`
   in the same category, then delete the sparse file:
   ```bash
   rm .memory/<category>/<sparse-topic>.md
   ```
3. **Dedup across topics**: If the same entry title appears in multiple
   files within a category, keep the newest, use **Edit** to remove
   duplicates from the other files.
4. **Age-out**: Use **Read** on each topic file. Identify entries older
   than 30 days that are superseded by newer entries on the same subject.
   Use **Edit** to remove them.
5. Run rebuild-indexes to regenerate all indexes and the TOC:
   ```bash
   python .agents/skills/memory-guardian/scripts/rebuild_indexes.py rebuild-indexes
   ```

---

## Operation 4: Generate Learned Rules

Create or update Model Decision rules from accumulated mistakes so
the agent avoids repeating errors.

### Steps

1. Use **Glob** to find all `.md` files in `.memory/mistakes/`
   (excluding `_index.md` and `general.md` if empty).
2. For each mistake topic file with entries:
   a. Use **Read** to get all entries from the file.
   b. Use **Read** on `resources/rules/learned-template.md`.
   c. Collect all `**Triggers:**` values across entries — these become
      the `{{DESCRIPTION}}` field that determines when the rule fires.
   d. Build `{{SUMMARY}}` with `- ❌ <mistake> → ✅ <correct>` lines
      for the most recent 15 entries.
   e. Fill all `{{PLACEHOLDERS}}` in the template.
   f. Use **Write** to save to `.agents/rules/learned-<domain>.md`.
3. Review `examples/learned-rule.md` for the expected output format.
4. Check for orphaned `learned-*.md` rules in `.agents/rules/` that
   no longer have a matching `.memory/mistakes/<domain>.md` file.
   Delete orphans:
   ```bash
   rm .agents/rules/learned-<orphan>.md
   ```

### Writing good trigger descriptions

The `description` field in the learned-rule's YAML frontmatter is
what makes the Model Decision fire. It must contain:
- CLI commands: `prisma migrate dev`, `docker compose up`
- Filenames: `schema.prisma`, `docker-compose.yml`
- Action verbs: `deploy`, `migrate`, `push`, `build`
- Error keywords if the mistake relates to a specific error
- 5–15 phrases, comma-separated, developer vocabulary

**Bad:** `"When working on database stuff"`
**Good:** `"When working on prisma migrations — specifically when
prisma migrate, prisma db push, schema.prisma, drop column, alter table"`

---

## Operation 5: Prune

Remove old or duplicate entries from a specific category or topic.
Unlike Refactor (which scans everything), Prune targets what the
user names.

### Steps

1. Determine the target from the user's request:
   - A specific topic: `.memory/<category>/<topic>.md`
   - An entire category: all topic files in `.memory/<category>/`
2. Use **Read** on the target file(s).
3. **Dedup**: If multiple entries share the same title (case-insensitive),
   keep only the one with the most recent date. Use **Edit** to remove
   the older duplicates.
4. **Age-out**: Identify entries older than 30 days. Use **Edit** to
   remove them. Skip entries that are the only entry on their topic —
   don't leave a file with zero entries unless the user explicitly asks.
5. Use **Edit** to update the entry count in the category `_index.md`.
6. Use **Edit** to update the Memory TOC in the conscience rule.
7. If you pruned multiple files, run rebuild-indexes instead of
   manually updating each index:
   ```bash
   python .agents/skills/memory-guardian/scripts/rebuild_indexes.py rebuild-indexes
   ```

---

## Operation 6: Health Check

Diagnostic scan of the memory system. Reports issues without
changing anything.

### Steps

1. Use **Read** on `.agents/rules/memory-conscience.md` to get the
   current Memory TOC.
2. Use **Glob** to find all `.md` files in `.memory/` recursively.
3. For each category, use **Read** on the `_index.md` to get the
   reported entry counts.
4. For each topic file listed in the index, use **Read** to count
   actual entries (count `### ... — YYYY-MM-DD` headings).
5. Report to the user:
   - **Healthy topics**: counts match, entries are recent
   - **Needs pruning**: topics with 10+ entries
   - **Stale**: topics where all entries are older than 30 days
   - **Empty**: topic files with zero entries (candidates for cleanup)
   - **TOC out of sync**: conscience rule TOC shows different counts
     than the actual `_index.md` files
   - **Missing indexes**: categories without an `_index.md` file
   - **Orphaned learned-rules**: `learned-*.md` in `.agents/rules/`
     with no matching `.memory/mistakes/` file
6. Suggest actions: "Run prune on X," "Run rebuild-indexes," etc.

**Do not modify any files during a health check.** Report only.

---

## Operation 7: Repair Rules

Re-copy corrupted or missing base rules from the templates in
`resources/rules/`.

### Steps

1. Use **Glob** to list all `memory-*.md` files in `.agents/rules/`.
2. Compare against the template list in `resources/rules/`:
   `memory-conscience.md`, `memory-debugging.md`, `memory-conventions.md`,
   `memory-api-quirks.md`, `memory-architecture.md`, `memory-maintenance.md`.
3. For each missing rule, use **Read** on the template in
   `resources/rules/`, then use **Write** to copy it to `.agents/rules/`.
4. For each existing rule, use **Read** to check for structural damage:
   - `memory-conscience.md` must contain `## Memory TOC`
   - Category rules must contain `## Before` and `## After` sections
   - All rules must have valid YAML frontmatter with `trigger:`
5. If a rule is structurally damaged, re-copy the template from
   `resources/rules/` using **Read** + **Write** (overwrite).
6. After re-copying the conscience rule, run rebuild-indexes to
   re-populate the `{{MEMORY_TOC}}` placeholder with current data:
   ```bash
   python .agents/skills/memory-guardian/scripts/rebuild_indexes.py rebuild-indexes
   ```
7. Verify learned-rules are intact: use **Glob** to list `learned-*.md`
   in `.agents/rules/` and check each has valid YAML frontmatter with
   a `description:` field.

---

## Constraints

- NEVER use a script for single-file read/write operations — use
  native Read/Write/Edit tools
- NEVER load all memory files at once during recall — follow the TOC
- The script `rebuild_indexes.py` is ONLY for multi-file index rebuilds
- All rules must stay under 12,000 characters
- When generating learned-rules, the `description` field must contain
  specific CLI commands, filenames, and action verbs
- Health checks are read-only — never modify files during a check
