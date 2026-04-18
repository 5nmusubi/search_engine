#!/usr/bin/env python3
# /// script
# requires-python = ">=3.10"
# dependencies = []
# ///
"""
memory-guardian: single script for persistent agent memory.

Creates and manages both .memory/ (storage) and .agents/rules/ (triggers).
Auto-bootstraps on any command — no manual setup required.

Commands:
  setup                                              Init .memory/ + rules
  setup-rules                                        Regenerate rules only
  append <cat> <topic> "title" "content" [--tags]    Save entry
  search "query"                                     Search everything
  learn "<domain>" "<mistake>" "<correct>" [--triggers "..."]
  generate-rules                                     Sync learned-* rules
  update-context "summary"                           Session bridge
  rebuild-indexes                                    Rebuild all TOCs
  stats                                              Health check
  prune <category> [<topic>]                         Force compact
  refactor [--dry-run]                               Reorganize
"""

import sys, os, re, tempfile, shutil
from datetime import datetime, timedelta
from pathlib import Path
from collections import defaultdict

# ── Config ─────────────────────────────────────────────────────────────

MAX_LINES = 120
SPLIT_THRESHOLD = 80
PRUNE_AGE_DAYS = 30
MAX_DEPTH = 5
MERGE_THRESHOLD = 2
QUICK_REF_COUNT = 8

CATEGORIES = [
    "debugging-findings",
    "project-conventions",
    "api-quirks",
    "architecture-decisions",
    "mistakes",
]

SCRIPT_PATH = ".agents/skills/memory-guardian/scripts/memory_manager.py"

def find_root():
    cur = Path(__file__).resolve().parent
    for _ in range(10):
        if (cur / ".agents").exists() or (cur / ".git").exists():
            return cur
        p = cur.parent
        if p == cur: break
        cur = p
    return Path.cwd()

ROOT = find_root()
MEMDIR = ROOT / ".memory"
RULES_DIR = ROOT / ".agents" / "rules"

# ── Helpers ────────────────────────────────────────────────────────────

def atomic_write(path: Path, content: str):
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=path.parent, suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(content)
        shutil.move(tmp, path)
    except Exception:
        if os.path.exists(tmp): os.unlink(tmp)
        raise

def lc(p: Path) -> int:
    return len(p.read_text("utf-8").splitlines()) if p.exists() else 0

def san(name: str) -> str:
    s = re.sub(r"[^a-z0-9-]", "-", name.lower()).strip("-")
    return s or "general"

# ── Entry parsing ──────────────────────────────────────────────────────

H_RE  = re.compile(r"^### (.+?) — (\d{4}-\d{2}-\d{2})$", re.MULTILINE)
T_RE  = re.compile(r"\*\*Tags:\*\*\s*(.+)", re.MULTILINE)
TR_RE = re.compile(r"\*\*Triggers:\*\*\s*(.+)", re.MULTILINE)
MK_RE = re.compile(r"\*\*Mistake:\*\*\s*(.+)", re.MULTILINE)
CA_RE = re.compile(r"\*\*Correct approach:\*\*\s*(.+)", re.MULTILINE)
FN_RE = re.compile(r"\*\*Finding:\*\*\s*(.+)", re.MULTILINE)

def parse(path: Path) -> list[dict]:
    if not path.exists(): return []
    text = path.read_text("utf-8")
    ms = list(H_RE.finditer(text))
    out = []
    for i, m in enumerate(ms):
        s = m.start()
        e = ms[i+1].start() if i+1 < len(ms) else len(text)
        blk = text[s:e].strip()
        def _get(rx): mm = rx.search(blk); return mm.group(1).strip() if mm else ""
        tm = T_RE.search(blk)
        tags = [t.strip().lower() for t in tm.group(1).split(",")
                if t.strip()] if tm else []
        out.append({"title": m.group(1).strip(), "date": m.group(2),
                     "tags": tags, "triggers": _get(TR_RE),
                     "mistake": _get(MK_RE), "correct": _get(CA_RE),
                     "finding": _get(FN_RE), "content": blk})
    return out

def edt(e):
    try: return datetime.strptime(e["date"], "%Y-%m-%d")
    except: return datetime.now()

def get_header(p: Path) -> str:
    if not p.exists(): return ""
    t = p.read_text("utf-8")
    m = H_RE.search(t)
    return (t[:m.start()].rstrip() + "\n\n") if m else (t.rstrip() + "\n\n")

# ── Index rebuild with Quick Reference ────────────────────────────────

def rebuild_all():
    now = datetime.now().strftime("%Y-%m-%d %H:%M")
    total = 0
    rl = [f"# Memory Index\n\n_Updated {now}_\n\n"]
    for cat in CATEGORIES:
        d = MEMDIR / cat
        if not d.is_dir(): continue
        n = _rebuild(d, 0)
        total += n
        t = cat.replace("-", " ").title()
        rl.append(f"- **[{t}]({cat}/_index.md)** — {n} entries\n")
    rl.append(f"\n_Total: {total}_\n")
    atomic_write(MEMDIR / "_index.md", "".join(rl))
    return total

def _rebuild(d: Path, depth: int) -> int:
    now = datetime.now().strftime("%Y-%m-%d %H:%M")
    title = d.name.replace("-", " ").title()
    rows, total = [], 0
    all_entries = []

    for f in sorted(d.iterdir()):
        if f.suffix == ".md" and f.name != "_index.md" and f.is_file():
            es = parse(f)
            n = len(es); total += n
            lt = max((e["date"] for e in es), default="—")
            rows.append(f"| [{f.stem}]({f.name}) | {n} | {lt} |")
            for e in es:
                all_entries.append({**e, "_src": f.stem})
    for sd in sorted(d.iterdir()):
        if sd.is_dir() and not sd.name.startswith("."):
            sn = _rebuild(sd, depth + 1)
            total += sn
            rows.append(f"| [{sd.name}/]({sd.name}/_index.md) | {sn} | — |")
            for sf in sd.rglob("*.md"):
                if sf.name != "_index.md":
                    for e in parse(sf):
                        all_entries.append({**e, "_src": f"{sd.name}/{sf.stem}"})

    idx = [f"# {title}\n\n_Updated {now}_\n\n"]
    if all_entries:
        recent = sorted(all_entries, key=lambda e: e["date"], reverse=True)[:QUICK_REF_COUNT]
        idx.append("## Quick Reference\n\n_If these answer your question, stop here._\n\n")
        for e in recent:
            src = e["_src"]
            if e.get("mistake") and e.get("correct"):
                idx.append(f"- **{e['title']}** ({src}) — ❌ {e['mistake'][:80]} → ✅ {e['correct'][:80]}\n")
            elif e.get("finding"):
                idx.append(f"- **{e['title']}** ({src}) — {e['finding'][:120]}\n")
            else:
                idx.append(f"- **{e['title']}** ({src}, {e['date']})\n")
        idx.append("\n")
    idx.append("## Topics\n\n| Topic | Entries | Latest |\n|-------|---------|--------|\n")
    for r in rows: idx.append(r + "\n")
    idx.append(f"\n_Total: {total}_\n")
    atomic_write(d / "_index.md", "".join(idx))
    return total

# ── Auto-compact ──────────────────────────────────────────────────────

def compact(path: Path, depth: int = 0) -> list[str]:
    if lc(path) <= MAX_LINES: return []
    entries = parse(path)
    if not entries: return []
    acts, cutoff = [], datetime.now() - timedelta(days=PRUNE_AGE_DAYS)
    seen, dupes = {}, 0
    for e in entries:
        k = e["title"].lower().strip()
        if k in seen:
            dupes += 1
            if edt(e) > edt(seen[k]): seen[k] = e
        else: seen[k] = e
    surv = list(seen.values())
    if dupes: acts.append(f"deduped {dupes}")
    b4 = len(surv)
    surv = [e for e in surv if edt(e) >= cutoff]
    if b4 - len(surv): acts.append(f"aged-out {b4 - len(surv)}")
    h = get_header(path) or f"# {path.stem.replace('-', ' ').title()}\n\n"
    atomic_write(path, h + "\n".join(e["content"] for e in surv) + "\n")
    if lc(path) > SPLIT_THRESHOLD and len(surv) > 3 and depth < MAX_DEPTH:
        n = _split(path, surv, depth)
        if n > 0: acts.append(f"split→{n}")
    return acts

def _split(path, entries, depth):
    grp = defaultdict(list)
    for e in entries:
        b = san(e["tags"][0]) if e["tags"] else "misc"
        grp[b].append(e)
    if len(grp) <= 1: return 0
    sub = path.parent / path.stem
    sub.mkdir(exist_ok=True)
    for bk, es in grp.items():
        t = bk.replace("-", " ").title()
        atomic_write(sub / f"{bk}.md", f"# {t}\n\n" + "\n".join(e["content"] for e in es) + "\n")
    atomic_write(path, f"# {path.stem.replace('-', ' ').title()}\n\n"
                 f"_Split. See [{path.stem}/]({path.stem}/_index.md)_\n")
    _rebuild(sub, depth + 1)
    return len(grp)

def resolve(cat_dir, topic, tags):
    sub = cat_dir / topic
    md = cat_dir / f"{topic}.md"
    if sub.is_dir():
        tl = [t.strip().lower() for t in tags.split(",") if t.strip()]
        nxt = san(tl[0]) if tl else "misc"
        deeper = sub / nxt
        if deeper.is_dir():
            rem = ",".join(tl[1:]) if len(tl) > 1 else ""
            return resolve(sub, nxt, rem)
        return sub / f"{nxt}.md"
    return md

# ── Rule templates (created by setup) ────────────────────────────────

def _rule_templates() -> dict[str, str]:
    S = SCRIPT_PATH
    return {
        "memory-conscience.md": f"""\
---
trigger: always_on
---

# Memory Protocol

You have persistent memory at `.memory/`. Rules govern when to save and
recall. Use @memory-guardian for setup, refactoring, or deep maintenance.

## Selective Reading (MANDATORY)

| File | When to Read |
|------|--------------|
| `.memory/active-context.md` | 🔴 ALWAYS at session start |
| `.memory/_index.md` | 🔴 ALWAYS before any recall |
| `.memory/<category>/_index.md` | ⚪ When working in that domain |
| `.memory/<category>/<topic>.md` | ⚪ When the index points here |

**Never load all memory files. Follow the index chain.**

## When to SAVE (automatic, never ask)

- Discover a bug root cause or non-obvious fix
- Learn undocumented or surprising API/SDK behavior
- Observe or establish a project convention
- Make or encounter an architecture decision
- Receive a user correction
- **Make a mistake — save it with the `learn` command**

## When to RECALL

- Before modifying files you haven't touched this session
- Before debugging unfamiliar code
- Before making architectural choices

## Commands

```bash
python {S} append <category> <topic> "<title>" "<content>" --tags "t1,t2"
python {S} search "<query>"
python {S} learn "<domain>" "<mistake>" "<correct>" --triggers "verb phrases"
python {S} update-context "<summary>"
```

## How to Write --triggers for Learned Rules

Good triggers use **specific task verbs and concrete nouns**.

**Bad:** `--triggers "database stuff"`
**Good:** `--triggers "prisma migrate, prisma db push, edit schema.prisma, drop column, alter table"`

Include CLI commands, filenames, action verbs, error keywords.
5–15 phrases, comma-separated, developer vocabulary.

## Categories

`debugging-findings`, `project-conventions`, `api-quirks`,
`architecture-decisions`, `mistakes`
""",
        "memory-debugging.md": f"""\
---
trigger: model_decision
description: debug error, fix bug, investigate crash, traceback, failing test, unexpected behavior, troubleshoot, broken build
---

# Debugging Memory

When debugging, troubleshooting, investigating errors, or fixing bugs:

## Before debugging

```bash
python {S} search "<error or subsystem>"
```

Also read `.memory/debugging-findings/_index.md` and follow to the relevant topic.

## After resolving

```bash
python {S} \\
  append debugging-findings <subsystem> "<root cause title>" \\
  "**Context:** <how discovered>\\n**Finding:** <root cause + fix>" \\
  --tags "<tech,subsystem,error-type>"
```

## Save: root causes, misleading errors, env-specific issues, race conditions, silent failures
## Skip: typos, WIP bugs, issues already in docs
""",
        "memory-conventions.md": f"""\
---
trigger: model_decision
description: naming convention, file structure, import order, test pattern, git workflow, code style, new module, project layout
---

# Conventions Memory

When establishing, following, or questioning naming, structure, or style:

## Before creating new patterns

```bash
python {S} search "<pattern>"
```

Also read `.memory/project-conventions/_index.md`.

## After establishing

```bash
python {S} \\
  append project-conventions <domain> "<convention>" \\
  "**Context:** <how established>\\n**Finding:** <rule + rationale>" \\
  --tags "<domain,language,pattern-type>"
```

## Save: naming, directory structure, imports, testing patterns, git workflow
## Skip: linter-enforced rules, documented conventions
""",
        "memory-api-quirks.md": f"""\
---
trigger: model_decision
description: integrate API, SDK bug, auth error, rate limit, undocumented behavior, silent failure, API quirk, weird response
---

# API Quirks Memory

When working with external APIs, SDKs, or third-party services:

## Before integration

```bash
python {S} search "<api>"
```

Also read `.memory/api-quirks/_index.md`.

## After discovering

```bash
python {S} \\
  append api-quirks <service> "<quirk>" \\
  "**Context:** <how discovered>\\n**Finding:** <behavior + workaround>" \\
  --tags "<service,endpoint,behavior>"
```

## Save: undocumented behaviors, rate limits, auth edge cases, silent failures, version diffs
## Skip: standard documented usage, temporary outages
""",
        "memory-architecture.md": f"""\
---
trigger: model_decision
description: choose tech stack, design system, add dependency, refactor architecture, select database, split service, evaluate trade-off
---

# Architecture Decisions Memory

When making structural choices, evaluating trade-offs, or selecting tools:

## Before deciding

```bash
python {S} search "<tech or domain>"
```

Also read `.memory/architecture-decisions/_index.md`.

## After deciding

```bash
python {S} \\
  append architecture-decisions <domain> "<decision>" \\
  "**Context:** <prompt>\\n**Finding:** <choice + rationale + rejected alternatives>" \\
  --tags "<domain,technology>"
```

## Save: tech selection rationale, data model decisions, service boundaries, trade-offs
## Skip: implementation details for code comments, existing ADR docs
""",
        "memory-maintenance.md": f"""\
---
trigger: model_decision
description: memory stats, prune memory, rebuild index, clean up memory, memory warning, update context, session summary
---

# Memory Maintenance

When memory operations report warnings or files grow large:

## Health check
```bash
python {S} stats
```

## Force-prune
```bash
python {S} prune <category> [<topic>]
```

## Rebuild indexes
```bash
python {S} rebuild-indexes
```

## Session context
```bash
python {S} update-context "<focus and next steps>"
```

## Deep refactoring — use @memory-guardian
""",
    }

# ── Auto-bootstrap ───────────────────────────────────────────────────

def ensure_ready():
    """Silently create .memory/ and rules if they don't exist."""
    created = False
    if not MEMDIR.exists():
        MEMDIR.mkdir(exist_ok=True); created = True
    for cat in CATEGORIES:
        d = MEMDIR / cat; d.mkdir(exist_ok=True)
        g = d / "general.md"
        if not g.exists():
            atomic_write(g, f"# {cat.replace('-', ' ').title()} — General\n\n")
            created = True
    ctx = MEMDIR / "active-context.md"
    if not ctx.exists():
        atomic_write(ctx, "# Active Context\n\n_No active context yet._\n")
        created = True
    RULES_DIR.mkdir(parents=True, exist_ok=True)
    for name, content in _rule_templates().items():
        rp = RULES_DIR / name
        if not rp.exists():
            atomic_write(rp, content); created = True
    if created:
        rebuild_all()

# ── Commands ──────────────────────────────────────────────────────────

def cmd_setup():
    """Full setup: create .memory/ + force-write all base rules."""
    MEMDIR.mkdir(exist_ok=True)
    for cat in CATEGORIES:
        d = MEMDIR / cat; d.mkdir(exist_ok=True)
        g = d / "general.md"
        if not g.exists():
            atomic_write(g, f"# {cat.replace('-', ' ').title()} — General\n\n")
    ctx = MEMDIR / "active-context.md"
    if not ctx.exists():
        atomic_write(ctx, "# Active Context\n\n_No active context yet._\n")
    _write_rules()
    rebuild_all()
    print("OK: .memory/ + rules initialized")
    cmd_stats()

def cmd_setup_rules():
    """Regenerate base rules (overwrites existing)."""
    _write_rules()
    print("OK: Base rules regenerated")
    for name in sorted(_rule_templates()):
        print(f"  {name}: {len((RULES_DIR / name).read_text('utf-8'))}c")

def _write_rules():
    RULES_DIR.mkdir(parents=True, exist_ok=True)
    for name, content in _rule_templates().items():
        atomic_write(RULES_DIR / name, content)

def cmd_append(cat, topic, title, content, tags=""):
    if cat not in CATEGORIES:
        print(f"ERROR: Invalid '{cat}'\nValid: {', '.join(CATEGORIES)}"); sys.exit(1)
    ensure_ready()
    today = datetime.now().strftime("%Y-%m-%d")
    fp = resolve(MEMDIR / cat, san(topic), tags)
    if not fp.exists():
        atomic_write(fp, f"# {fp.stem.replace('-', ' ').title()}\n\n")
    tl = f"\n**Tags:** {tags}" if tags else ""
    cur = fp.read_text("utf-8")
    if not cur.endswith("\n"): cur += "\n"
    atomic_write(fp, cur + f"\n### {title} — {today}\n\n{content}{tl}\n")
    print(f"OK: {fp.relative_to(MEMDIR)} ({lc(fp)} lines)")
    acts = compact(fp, len(fp.relative_to(MEMDIR / cat).parts) - 1)
    if acts: print(f"AUTO-COMPACT: {'; '.join(acts)}")
    print(f"Indexes rebuilt ({rebuild_all()} total)")

def cmd_search(query):
    ensure_ready()
    q = query.lower(); res = []
    for md in sorted(MEMDIR.rglob("*.md")):
        if md.name in ("_index.md", "active-context.md"): continue
        for e in parse(md):
            if q in e["content"].lower():
                res.append({"loc": str(md.relative_to(MEMDIR).with_suffix("")), **e})
    ctx = MEMDIR / "active-context.md"
    if ctx.exists() and q in ctx.read_text("utf-8").lower():
        res.append({"loc": "active-context", "title": "Active Context",
                     "date": "current", "tags": [], "content": ctx.read_text("utf-8").strip()})
    if not res: print(f"No matches for '{query}'."); return
    print(f"Found {len(res)}:\n")
    for r in res:
        tg = f" [{', '.join(r['tags'])}]" if r.get("tags") else ""
        print(f"[{r['loc']}] {r['title']} ({r['date']}){tg}")
        body = " ".join(l for l in r["content"].split("\n")[1:] if l.strip())[:200]
        if body: print(f"  {body}")
        print()

def cmd_learn(domain, mistake, correct, triggers=""):
    ensure_ready()
    dc = san(domain); today = datetime.now().strftime("%Y-%m-%d")
    fp = MEMDIR / "mistakes" / f"{dc}.md"
    fp.parent.mkdir(exist_ok=True)
    if not fp.exists():
        atomic_write(fp, f"# Mistakes: {dc.replace('-', ' ').title()}\n\n")
    tl = f"\n**Triggers:** {triggers}" if triggers else ""
    cur = fp.read_text("utf-8")
    if not cur.endswith("\n"): cur += "\n"
    atomic_write(fp, cur + f"\n### {mistake[:80]} — {today}\n\n"
                 f"**Mistake:** {mistake}\n**Correct approach:** {correct}{tl}\n")
    entries = parse(fp)
    print(f"OK: mistakes/{dc}.md ({len(entries)} lessons)")
    acts = compact(fp)
    if acts: print(f"AUTO-COMPACT: {'; '.join(acts)}")
    _generate_learned_rule(dc, fp)
    rebuild_all()
    print(f"Rule: learned-{dc}.md")

def _generate_learned_rule(dc, mistake_file):
    title = dc.replace("-", " ").title()
    entries = parse(mistake_file)
    trigs = set()
    for e in entries:
        if e.get("triggers"):
            for t in e["triggers"].split(","):
                if t.strip(): trigs.add(t.strip())
    trigs.add(dc.replace("-", " "))
    tlist = ", ".join(sorted(trigs))
    desc = (f"When working on {title.lower()} — specifically when "
            f"{tlist}. Read past mistakes before proceeding to avoid "
            f"repeating known errors in this area.")
    if len(desc) > 900: desc = desc[:897] + "..."
    lines = []
    for e in entries[-15:]:
        mk = e.get("mistake") or e["title"]
        ca = e.get("correct")
        lines.append(f"- ❌ {mk} → ✅ {ca}" if ca else f"- ❌ {mk}")
    summary = "\n".join(lines) or "- (see file)"
    atomic_write(RULES_DIR / f"learned-{dc}.md", f"""\
---
trigger: model_decision
description: {desc}
---

# Learned: {title}

**Before working on {title.lower()}, review these past mistakes.**

## Mistakes and corrections ({len(entries)})

{summary}

## Full context

`.memory/mistakes/{dc}.md`

## New mistakes

```bash
python {SCRIPT_PATH} \\
  learn "{dc}" "<what went wrong>" "<correct approach>" \\
  --triggers "<specific verbs, commands, filenames>"
```
""")

def cmd_generate_rules():
    ensure_ready()
    mdir = MEMDIR / "mistakes"
    if not mdir.is_dir(): print("No mistakes/"); return
    gen, rem, active = 0, 0, set()
    for f in sorted(mdir.rglob("*.md")):
        if f.name == "_index.md": continue
        entries = parse(f)
        if not entries: continue
        domain = f.stem; active.add(domain)
        _generate_learned_rule(domain, f); gen += 1
        trs = set()
        for e in entries:
            if e.get("triggers"):
                for t in e["triggers"].split(","):
                    if t.strip(): trs.add(t.strip())
        q = "✓" if len(trs) >= 5 else "⚠ weak triggers"
        print(f"  {domain}: {len(entries)} lessons, {len(trs)} triggers [{q}]")
    for r in sorted(RULES_DIR.glob("learned-*.md")):
        d = r.stem.replace("learned-", "", 1)
        if d not in active: r.unlink(); rem += 1; print(f"  ✗ orphan: {r.name}")
    print(f"\n{gen} generated, {rem} removed")

def cmd_context(summary):
    ensure_ready()
    now = datetime.now().strftime("%Y-%m-%d %H:%M")
    atomic_write(MEMDIR / "active-context.md",
        f"# Active Context\n\n_Updated: {now}_\n\n## Current Focus\n\n{summary}\n")
    print(f"OK: Context updated ({now})")

def cmd_rebuild():
    ensure_ready()
    print(f"OK: Rebuilt ({rebuild_all()} entries)")

def cmd_prune(cat, topic=None):
    if cat not in CATEGORIES: print(f"Invalid '{cat}'"); sys.exit(1)
    ensure_ready()
    cd = MEMDIR / cat; targets = []
    if topic:
        t = san(topic); f = cd / f"{t}.md"
        if f.exists(): targets.append(f)
        sd = cd / t
        if sd.is_dir(): targets.extend(sorted(sd.rglob("*.md")))
    else:
        targets = [f for f in sorted(cd.rglob("*.md")) if f.name != "_index.md"]
    if not targets: print("Nothing to prune"); return
    cutoff = datetime.now() - timedelta(days=PRUNE_AGE_DAYS)
    for t in targets:
        es = parse(t)
        if not es: continue
        seen, dupes = {}, 0
        for e in es:
            k = e["title"].lower().strip()
            if k in seen:
                dupes += 1
                if edt(e) > edt(seen[k]): seen[k] = e
            else: seen[k] = e
        surv = list(seen.values()); b4 = len(surv)
        surv = [e for e in surv if edt(e) >= cutoff]
        rem = dupes + (b4 - len(surv))
        if rem:
            h = get_header(t) or f"# {t.stem.replace('-', ' ').title()}\n\n"
            atomic_write(t, h + "\n".join(e["content"] for e in surv) + "\n")
            print(f"  {t.relative_to(MEMDIR)}: -{rem}")
    print(f"Rebuilt ({rebuild_all()} entries)")

def cmd_refactor(dry_run=False):
    ensure_ready()
    pf = "[DRY-RUN] " if dry_run else ""
    actions = []
    for cat in CATEGORIES:
        cd = MEMDIR / cat
        if not cd.is_dir(): continue
        gen = cd / "general.md"
        # Merge sparse
        for tf in sorted(cd.iterdir()):
            if tf.suffix == ".md" and tf.name not in ("_index.md", "general.md") and tf.is_file():
                es = parse(tf)
                if 0 < len(es) < MERGE_THRESHOLD:
                    actions.append(f"{pf}MERGE: {cat}/{tf.name} ({len(es)}) → general.md")
                    if not dry_run:
                        gc = gen.read_text("utf-8") if gen.exists() else f"# {cat.replace('-', ' ').title()} — General\n\n"
                        if not gc.endswith("\n"): gc += "\n"
                        for e in es: gc += "\n" + e["content"] + "\n"
                        atomic_write(gen, gc); tf.unlink()
        # Cross-dedup
        all_e = {}; xd = []
        for m in sorted(cd.rglob("*.md")):
            if m.name == "_index.md": continue
            for e in parse(m):
                k = e["title"].lower().strip()
                if k in all_e:
                    pp, pe = all_e[k]
                    if edt(e) > edt(pe): xd.append((pp, pe)); all_e[k] = (m, e)
                    else: xd.append((m, e))
                else: all_e[k] = (m, e)
        if xd:
            actions.append(f"{pf}CROSS-DEDUP: {cat} — {len(xd)}")
            if not dry_run:
                rems = defaultdict(set)
                for p, e in xd: rems[p].add(e["title"].lower().strip())
                for p, titles in rems.items():
                    es = parse(p)
                    kept = [e for e in es if e["title"].lower().strip() not in titles]
                    h = get_header(p) or f"# {p.stem.replace('-', ' ').title()}\n\n"
                    atomic_write(p, h + "\n".join(e["content"] for e in kept) + "\n" if kept else h)
        # Age-out
        cutoff = datetime.now() - timedelta(days=PRUNE_AGE_DAYS)
        for m in sorted(cd.rglob("*.md")):
            if m.name == "_index.md": continue
            es = parse(m); old = [e for e in es if edt(e) < cutoff]
            if old:
                actions.append(f"{pf}AGE-OUT: {m.relative_to(MEMDIR)} — {len(old)}")
                if not dry_run:
                    kept = [e for e in es if edt(e) >= cutoff]
                    h = get_header(m) or f"# {m.stem.replace('-', ' ').title()}\n\n"
                    atomic_write(m, h + "\n".join(e["content"] for e in kept) + "\n")
        # Split overloaded
        for m in sorted(cd.rglob("*.md")):
            if m.name == "_index.md": continue
            if lc(m) > SPLIT_THRESHOLD:
                es = parse(m)
                if len(es) > 3:
                    dp = len(m.relative_to(cd).parts) - 1
                    if dp < MAX_DEPTH:
                        actions.append(f"{pf}SPLIT: {m.relative_to(MEMDIR)} ({lc(m)}L)")
                        if not dry_run: _split(m, es, dp)
        # Clean empties
        for m in sorted(cd.rglob("*.md"), reverse=True):
            if m.name == "_index.md": continue
            if len(parse(m)) == 0:
                if (m.parent / m.stem).is_dir(): continue
                actions.append(f"{pf}REMOVE: {m.relative_to(MEMDIR)}")
                if not dry_run: m.unlink()
        for dd in sorted(cd.rglob("*"), reverse=True):
            if dd.is_dir() and not any(dd.iterdir()):
                actions.append(f"{pf}RMDIR: {dd.relative_to(MEMDIR)}/")
                if not dry_run: dd.rmdir()
    # Sync learned-* rules
    if not dry_run:
        mist = MEMDIR / "mistakes"
        if mist.is_dir():
            active = set()
            for f in mist.rglob("*.md"):
                if f.name != "_index.md" and parse(f):
                    active.add(f.stem); _generate_learned_rule(f.stem, f)
            for r in RULES_DIR.glob("learned-*.md"):
                d = r.stem.replace("learned-", "", 1)
                if d not in active: r.unlink(); actions.append(f"ORPHAN: {r.name}")
        total = rebuild_all()
        actions.append(f"REBUILT: {total} entries")
    if not actions: print("Clean.")
    else:
        print(f"{'Plan:' if dry_run else 'Done:'}\n")
        for a in actions: print(f"  {a}")
    if dry_run and actions: print(f"\nRun without --dry-run to apply.")

def cmd_stats():
    ensure_ready()
    print("Memory Stats\n")
    gt, gl, md = 0, 0, 0
    for cat in CATEGORIES:
        d = MEMDIR / cat
        if not d.is_dir(): continue
        ce, cl, w = 0, 0, []
        for f in sorted(d.rglob("*.md")):
            if f.name == "_index.md": continue
            es = parse(f); l = lc(f); ce += len(es); cl += l
            if l > MAX_LINES: w.append(f"  ⚠ {f.relative_to(d)} ({l}L)")
            dp = len(f.relative_to(d).parts) - 1
            if dp > md: md = dp
        print(f"  {'⚠' if w else '✓'} {cat}: {ce} entries, {cl} lines")
        for x in w: print(x)
        gt += ce; gl += cl
    learned = list(RULES_DIR.glob("learned-*.md")) if RULES_DIR.exists() else []
    base = list(RULES_DIR.glob("memory-*.md")) if RULES_DIR.exists() else []
    print(f"\n  Total: {gt} entries, {gl} lines, depth={md}")
    print(f"  Base rules: {len(base)}, Learned rules: {len(learned)}")
    for r in sorted(learned):
        text = r.read_text("utf-8")
        dm = re.search(r"description:\s*(.+)", text)
        desc_val = dm.group(1).strip() if dm else ""
        # Skip YAML block scalar indicators that aren't real descriptions
        if desc_val in (">", ">-", "|", "|-"):
            desc_val = ""
        desc_len = len(desc_val)
        print(f"    → {r.name} [{'✓' if desc_len > 100 else '⚠ weak'}]")
    print(f"  Compact>{MAX_LINES}L  Split>{SPLIT_THRESHOLD}L  Age>{PRUNE_AGE_DAYS}d")

# ── CLI ───────────────────────────────────────────────────────────────

USAGE = """\
memory_manager.py <command>

  setup                                              Init .memory/ + rules
  setup-rules                                        Regenerate base rules
  append <cat> <topic> "title" "content" [--tags]    Save
  search "query"                                     Find
  learn "<domain>" "<mistake>" "<correct>" [--triggers "..."]
  generate-rules                                     Sync learned-* rules
  update-context "summary"                           Session bridge
  rebuild-indexes                                    Rebuild TOCs
  stats                                              Health check
  prune <category> [<topic>]                         Force compact
  refactor [--dry-run]                               Reorganize\
"""

def main():
    if len(sys.argv) < 2: print(USAGE); sys.exit(1)
    c = sys.argv[1]
    def flag(name):
        if name in sys.argv:
            i = sys.argv.index(name)
            if i + 1 < len(sys.argv): return sys.argv[i + 1]
        return ""
    if   c == "setup":          cmd_setup()
    elif c == "setup-rules":    cmd_setup_rules()
    elif c == "append":
        if len(sys.argv) < 6: print('append <cat> <topic> "title" "content" [--tags]'); sys.exit(1)
        cmd_append(sys.argv[2], sys.argv[3], sys.argv[4], sys.argv[5], flag("--tags"))
    elif c == "search":
        if len(sys.argv) < 3: print('search "q"'); sys.exit(1)
        cmd_search(sys.argv[2])
    elif c == "learn":
        if len(sys.argv) < 5: print('learn "<domain>" "<mistake>" "<correct>" [--triggers]'); sys.exit(1)
        cmd_learn(sys.argv[2], sys.argv[3], sys.argv[4], flag("--triggers"))
    elif c == "generate-rules": cmd_generate_rules()
    elif c == "update-context":
        if len(sys.argv) < 3: print('update-context "summary"'); sys.exit(1)
        cmd_context(sys.argv[2])
    elif c == "rebuild-indexes": cmd_rebuild()
    elif c == "stats":          cmd_stats()
    elif c == "prune":
        if len(sys.argv) < 3: print("prune <cat> [topic]"); sys.exit(1)
        cmd_prune(sys.argv[2], sys.argv[3] if len(sys.argv) > 3 else None)
    elif c == "refactor":       cmd_refactor("--dry-run" in sys.argv)
    else: print(f"Unknown: {c}\n{USAGE}"); sys.exit(1)

if __name__ == "__main__": main()
