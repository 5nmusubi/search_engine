---
trigger: always_on
---

# Memory Protocol

You have persistent memory at `.memory/`. This TOC shows what's stored.
Use your native **Read**, **Write**, and **Edit** tools to work with
memory files directly — do not use Bash for file operations.
Use @memory-guardian for initial setup, deep refactoring, or repair.

## Memory TOC (auto-updated)

{{MEMORY_TOC}}

## How to RECALL (TOC-first, never search-first)

1. Check the TOC above — find the category and topic matching your task.
2. Use **Read** on `.memory/<category>/_index.md` — the Quick Reference
   section may answer your question immediately. Stop if it does.
3. Use **Read** on ONLY the matching topic file from the Topics table.
4. **FALLBACK ONLY** — if the TOC has no matching category or topic,
   use **Grep** to search across `.memory/`:
   ```
   Grep(SearchDirectory=".memory/", Query="<keywords>")
   ```

**Never load all memory files. Never search when the TOC shows the path.**

## How to SAVE (automatic, never ask)

When you discover something worth remembering, use **Write** or **Edit**
to append an entry directly to the matching topic file.

### Entry format (follow exactly)

```markdown
### <Title under 80 chars> — YYYY-MM-DD

**Context:** <One sentence — how/where discovered>
**Finding:** <2-5 sentences — the knowledge, self-contained>
**Tags:** <lowercase, comma-separated keywords>
```

### Save procedure

1. Determine the category: `debugging-findings`, `project-conventions`,
   `api-quirks`, `architecture-decisions`, or `mistakes`.
2. Determine the topic: a lowercase keyword for the subsystem
   (e.g., `stripe`, `auth`, `docker`). Use `general` if unclear.
3. If `.memory/<category>/<topic>.md` does not exist, use **Write** to
   create it with a heading: `# <Topic Title>\n\n`
   (Write auto-creates parent directories.)
4. Use **Edit** to append the formatted entry to the end of the file.
   Set the TargetContent to the last line(s) of the file and include
   the new entry in ReplacementContent after the matched text.
5. After saving, use **Edit** to update `.memory/<category>/_index.md`:
   update the entry count and latest date in the Topics table row.
   Add a new row if the topic is new.
6. Use **Edit** to update the Memory TOC table in
   `.agents/rules/memory-conscience.md` with the new topic counts.

### When to save

- Discover a bug root cause or non-obvious fix
- Learn undocumented or surprising API/SDK behavior
- Observe or establish a project convention
- Make or encounter an architecture decision
- Receive a user correction
- Make a mistake (use the mistake format below)

### Mistake entry format

```markdown
### <What went wrong, under 80 chars> — YYYY-MM-DD

**Mistake:** <What happened>
**Correct approach:** <What should be done instead>
**Triggers:** <CLI commands, filenames, verbs that relate to this task>
```

Save mistakes to `.memory/mistakes/<domain>.md` where domain is a
lowercase keyword like `prisma-migrations` or `docker-compose`.

After saving a mistake, create or update a learned-rule at
`.agents/rules/learned-<domain>.md`. Use **Read** on the template at
`.agents/skills/memory-guardian/resources/rules/learned-template.md`,
fill the `{{PLACEHOLDERS}}` with actual values, and use **Write** to
save the rule. The description field must contain specific CLI commands,
filenames, and action verbs so the Model Decision triggers reliably.

Review the example at `.agents/skills/memory-guardian/examples/learned-rule.md`
to see the expected output format.

## Categories

`debugging-findings`, `project-conventions`, `api-quirks`,
`architecture-decisions`, `mistakes`
