# Formatting Guide

## Trigger Decision Matrix

Every rule file **MUST** begin with a YAML frontmatter block. Use `model_decision` by default — only fall back to `always_on` for truly universal rules.

| Trigger | `description` field | When the rule is loaded | Use when |
|---|---|---|---|
| `model_decision` | **REQUIRED** | Only when the model selects it as relevant | Topic-specific rules (GitOps, Poetry, LLM stack, test structure…) |
| `always_on` | Not required | On every single request | Universal invariants: language/comment style, TDD mandate |
| *(missing frontmatter)* | **REQUIRED** | Falls back to `model_decision` — if description is also missing, rule is **never** loaded | — fix immediately |

### "Should this be `always_on`?" Test

> "Is there any coding request where this rule should NOT apply?"
> - If **yes** → `model_decision` with a smart description
> - If **no** → `always_on`

Current `always_on` rules in this project (these are correct):
- `language.md` — language/comment style applies to every response
- `principle.md` — core TDD mandate and testing discipline applies to every implementation

Everything else must be `model_decision`.

---

## Writing a Description That Always Activates When Needed

The `description` is the only thing the model reads to decide whether to load a `model_decision` rule. A poor description means the rule silently never fires.

### Core Principle: Trigger Phrases, Not Attributes

> **The description must answer: "What would the user say when they have this problem?"**  
> NOT: "What does this rule cover?" or "What capabilities does this rule provide?"

This is the single most important distinction:

| Kind | Sounds like | Example |
|---|---|---|
| ✅ **Trigger phrase** | User's words when hitting a problem | `font too small`, `text overflows`, `layout broken` |
| ❌ **Attribute / outcome** | Rule author describing the rule | `typography, readability, CSS design principles` |

Ask yourself before writing each keyword:
> *"Would a user type this word when asking for help?"*  
> If yes → include it. If it describes the rule's domain from the outside → drop it.

### Concrete Before / After

```yaml
# ❌ Attribute-style — describes what the rule covers
description: CSS design, font size, typography, readability, layout, mathematical optimization

# ✅ Trigger-style — phrases users actually say
description: fix layout, text overflow, font too small, hard to read, slide design, CSS fix, spacing, design review
```

```yaml
# ❌ Attribute-style
description: LangGraph agentic workflow primitives, StateGraph topology

# ✅ Trigger-style
description: LangGraph guardrail, StateGraph loop, agentic workflow
```

### Keyword Source: Where To Mine Trigger Phrases

1. **Problem reports** — what users say when something is broken:  
   `"the text is too small"`, `"it overflows"`, `"layout is broken"`, `"hard to read"`
2. **Action requests** — verbs the user would type:  
   `fix layout`, `optimize spacing`, `add guardrail`, `build agent`
3. **File / tool names they mention**:  
   `guardrail_nodes.py`, `StateGraph`, `CSS fix`, `slide design`
4. **Error messages or symptoms**:  
   `text overflow`, `overlap`, `font too small`

Avoid: capability nouns (`typography`, `mathematical optimization`, `readability principles`) that describe the rule's *subject matter* but not the user's *words*.

### Reference Examples

| Rule | Correct description |
|---|---|
| `commit.md` | `git commit` |
| `gitops-cicd.md` | `GitOps lifecycle, deploy, terraform, justfile, lefthook, git-town, CI/CD, generate-env, .env, branch promotion, feat/*, dev, main, ephemeral environments, IaC` |
| `llm.md` | `LangChain, LangGraph, Gemini, LLM agents, MLflow, LLMOps` |
| `poetry-unified-guide.md` | `Poetry, pyproject.toml, import errors, Settings injection, Docker builds, --no-root pitfall, apps/tests virtualenv, poetry-plugin-dotenv, CI install order` |
| `testing-ladder.md` | `test order, where to start testing, new feature, new node, bug fix` |
| `test-structure.md` | `test directory structure, where to put tests, pytest markers, conftest` |
| `design.md` | `fix layout, text overflow, font too small, hard to read, slide design, CSS fix, spacing, design review, LangGraph guardrail, StateGraph loop, agentic workflow` |

### Anti-Patterns to Avoid

| Anti-Pattern | Problem | Fix |
|---|---|---|
| No `description` on `model_decision` | Rule is **never** loaded | Add a short natural phrase |
| Attribute keywords: `typography, readability, CSS design` | User never types these exact words | Replace with problem-report words: `font too small, hard to read, fix layout` |
| Keyword dump: 5 lines of comma-separated tokens | Noisy, still doesn't match natural language | Condense to 1 line of intent |
| Prose sentences: "Activate when the user asks…" | Describes the rule, doesn't index it | Just name the topic/intent directly |
| Using `always_on` for topic-specific rules | Wastes context on every request | Convert to `model_decision` with short description |
| Exceeding character limits | Rule crashes or doesn't trigger | Keep `description` and `content` text < 250 characters each |

---

## Content Limitations

For **`model_decision`** rules, the framework explicitly limits sizes:
- The YAML `description` must be **under 250 characters**.
- The markdown body (`content`) must be **under 250 characters**.

This means `model_decision` rules cannot contain detailed guides. They should contain a minimal pointer to other files or only one tiny instruction.

---

## Other Formatting Rules

- **Header Structure**: Use distinct Markdown headings (`#`, `##`, `###`) to create a clear hierarchy.
- **Constraints Summary**: Provide a "Constraints" section using bullet points starting with "ALWAYS" or "NEVER" for strict boundaries.
- **Code Blocks**: Use properly syntax-highlighted code blocks for CLI commands or configuration snippets.

---

## Language Enforcement

All files under `.agents/rules/` **must be written in English.** This is a hard constraint enforced by the rules-guardian skill.

| Scope | Requirement |
|---|---|
| File body (headings, bullet points, prose) | English only |
| YAML `description` field | English trigger phrases only — no kanji, no romaji |
| Inline code comments inside rule files | English only |
| Examples and before/after snippets | English only |

### How to audit rule files for language violations

When reviewing or creating rule files, check:
1. Does any heading, bullet, or paragraph contain non-ASCII characters (kanji, hiragana, katakana)?
2. Does the YAML `description` field contain non-English words?
3. Are inline comments inside code blocks in English?

If any of these checks fail, **rewrite the offending content in English before saving.**

### Anti-patterns

| Anti-Pattern | Problem | Fix |
|---|---|---|
| `description: 秩序を保つ` | Non-English frontmatter | `description: maintain rule order` |
| Heading `## 制約` | Japanese in body | `## Constraints` |
| Parenthetical `order (秩序)` | Mixed-language annotation | Remove kanji; use English only |
