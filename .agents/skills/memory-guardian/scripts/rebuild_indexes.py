#!/usr/bin/env python3
# /// script
# requires-python = ">=3.10"
# dependencies = []
# ///
"""
rebuild_indexes.py — the ONE script in memory-guardian.

Handles only the multi-file operations the agent can't do reliably:
  rebuild-indexes  Walk .memory/ tree, regenerate all _index.md + conscience TOC
  search "query"   Cross-file grep as a fallback for ambiguous recall

Everything else is done by the agent using native Read/Write/Edit tools.
"""

import sys, re
from pathlib import Path
from datetime import datetime

CATEGORIES = [
    "debugging-findings", "project-conventions",
    "api-quirks", "architecture-decisions", "mistakes",
]
QUICK_REF = 8

H_RE = re.compile(r"^### (.+?) — (\d{4}-\d{2}-\d{2})$", re.MULTILINE)
FN_RE = re.compile(r"\*\*Finding:\*\*\s*(.+)", re.MULTILINE)
MK_RE = re.compile(r"\*\*Mistake:\*\*\s*(.+)", re.MULTILINE)
CA_RE = re.compile(r"\*\*Correct approach:\*\*\s*(.+)", re.MULTILINE)

def find_root():
    cur = Path(__file__).resolve().parent
    for _ in range(10):
        if (cur / ".agents").exists() or (cur / ".git").exists():
            return cur
        cur = cur.parent
    return Path.cwd()

ROOT = find_root()
MEMDIR = ROOT / ".memory"
RULES_DIR = ROOT / ".agents" / "rules"


def parse(path):
    """Extract entries from a topic file."""
    if not path.exists(): return []
    text = path.read_text("utf-8")
    ms = list(H_RE.finditer(text))
    out = []
    for i, m in enumerate(ms):
        s, e = m.start(), ms[i+1].start() if i+1 < len(ms) else len(text)
        blk = text[s:e].strip()
        fn = FN_RE.search(blk); mk = MK_RE.search(blk); ca = CA_RE.search(blk)
        out.append({
            "title": m.group(1), "date": m.group(2), "blk": blk,
            "finding": fn.group(1).strip() if fn else "",
            "mistake": mk.group(1).strip() if mk else "",
            "correct": ca.group(1).strip() if ca else "",
        })
    return out


# ── Rebuild ───────────────────────────────────────────────────────────

def rebuild():
    """Rebuild every _index.md in the tree + update conscience TOC."""
    if not MEMDIR.exists():
        print("No .memory/ directory"); return
    now = datetime.now().strftime("%Y-%m-%d %H:%M")
    toc_rows, grand = [], 0

    # Root index
    root = [f"# Memory Index\n\n_Updated {now}_\n\n"]
    for cat in CATEGORIES:
        d = MEMDIR / cat
        if not d.is_dir(): continue
        n, topics = _rebuild_cat(d, now)
        grand += n
        title = cat.replace("-", " ").title()
        root.append(f"- **[{title}]({cat}/_index.md)** — {n} entries\n")
        if topics:
            tstr = ", ".join(f"{t}({c})" for t, c in topics)
            toc_rows.append(f"| `{cat}` | {tstr} | {n} |")
        else:
            toc_rows.append(f"| `{cat}` | _(empty)_ | 0 |")
    root.append(f"\n_Total: {grand}_\n")
    (MEMDIR / "_index.md").write_text("".join(root), "utf-8")

    _update_toc(toc_rows, grand)
    print(f"OK: Rebuilt all indexes ({grand} entries), conscience TOC updated")


def _rebuild_cat(d, now):
    """Rebuild a category's _index.md with Quick Reference."""
    all_entries, rows, total, topics = [], [], 0, []
    # Topic files
    for f in sorted(d.iterdir()):
        if f.suffix == ".md" and f.name != "_index.md" and f.is_file():
            es = parse(f)
            n = len(es); total += n
            lt = max((e["date"] for e in es), default="—")
            rows.append(f"| [{f.stem}]({f.name}) | {n} | {lt} |")
            if n > 0: topics.append((f.stem, n))
            for e in es: all_entries.append({**e, "_src": f.stem})
    # Subdirectories (auto-split topics)
    for sd in sorted(d.iterdir()):
        if sd.is_dir() and not sd.name.startswith("."):
            sub_n = _rebuild_sub(sd, now)
            total += sub_n
            rows.append(f"| [{sd.name}/]({sd.name}/_index.md) | {sub_n} | — |")
            if sub_n > 0: topics.append((sd.name, sub_n))
            for sf in sd.rglob("*.md"):
                if sf.name != "_index.md":
                    for e in parse(sf):
                        all_entries.append({**e, "_src": f"{sd.name}/{sf.stem}"})
    # Build index with Quick Reference
    title = d.name.replace("-", " ").title()
    idx = [f"# {title}\n\n_Updated {now}_\n\n"]
    if all_entries:
        recent = sorted(all_entries, key=lambda e: e["date"], reverse=True)[:QUICK_REF]
        idx.append("## Quick Reference\n\n_If these answer your question, stop here._\n\n")
        for e in recent:
            s = e["_src"]
            if e["mistake"] and e["correct"]:
                idx.append(f"- **{e['title']}** ({s}) — "
                           f"❌ {e['mistake'][:80]} → ✅ {e['correct'][:80]}\n")
            elif e["finding"]:
                idx.append(f"- **{e['title']}** ({s}) — {e['finding'][:120]}\n")
            else:
                idx.append(f"- **{e['title']}** ({s}, {e['date']})\n")
        idx.append("\n")
    idx.append("## Topics\n\n| Topic | Entries | Latest |\n|-------|---------|--------|\n")
    for r in rows: idx.append(r + "\n")
    idx.append(f"\n_Total: {total}_\n")
    (d / "_index.md").write_text("".join(idx), "utf-8")
    return total, topics


def _rebuild_sub(sd, now):
    """Rebuild a subdirectory's _index.md."""
    rows, total = [], 0
    for f in sorted(sd.iterdir()):
        if f.suffix == ".md" and f.name != "_index.md":
            es = parse(f); n = len(es); total += n
            lt = max((e["date"] for e in es), default="—")
            rows.append(f"| [{f.stem}]({f.name}) | {n} | {lt} |")
    title = sd.name.replace("-", " ").title()
    idx = [f"# {title}\n\n_Updated {now}_\n\n",
           "| Topic | Entries | Latest |\n|-------|---------|--------|\n"]
    for r in rows: idx.append(r + "\n")
    idx.append(f"\n_Total: {total}_\n")
    (sd / "_index.md").write_text("".join(idx), "utf-8")
    return total


def _update_toc(toc_rows, grand):
    """Replace the TOC in the installed conscience rule."""
    p = RULES_DIR / "memory-conscience.md"
    if not p.exists(): return
    content = p.read_text("utf-8")
    toc = "| Category | Topics (entries) | Total |\n"
    toc += "|----------|-----------------|-------|\n"
    for r in toc_rows: toc += r + "\n"
    toc += f"\n_Total: {grand} entries_\n"
    if "{{MEMORY_TOC}}" in content:
        content = content.replace("{{MEMORY_TOC}}", toc)
    else:
        pat = re.compile(r"(## Memory TOC[^\n]*\n\n)(.*?)((?=\n## )|$)", re.DOTALL)
        m = pat.search(content)
        if m: content = content[:m.start(2)] + toc + "\n" + content[m.end(2):]
    p.write_text(content, "utf-8")


# ── Search ────────────────────────────────────────────────────────────

def search(query):
    """Cross-file search as fallback when TOC doesn't help."""
    if not MEMDIR.exists():
        print("No .memory/"); return
    q = query.lower(); results = []
    for md in sorted(MEMDIR.rglob("*.md")):
        if md.name in ("_index.md", "active-context.md"): continue
        for e in parse(md):
            if q in e["blk"].lower():
                loc = str(md.relative_to(MEMDIR).with_suffix(""))
                results.append((loc, e))
    if not results:
        print(f"No matches for '{query}'."); return
    print(f"Found {len(results)}:\n")
    for loc, e in results:
        print(f"[{loc}] {e['title']} ({e['date']})")
        body = " ".join(l for l in e["blk"].split("\n")[1:] if l.strip())[:200]
        if body: print(f"  {body}")
        print()


# ── CLI ───────────────────────────────────────────────────────────────

if __name__ == "__main__":
    if len(sys.argv) < 2 or sys.argv[1] not in ("rebuild-indexes", "search"):
        print("Usage:")
        print("  rebuild_indexes.py rebuild-indexes")
        print('  rebuild_indexes.py search "query"')
        sys.exit(1)
    if sys.argv[1] == "rebuild-indexes":
        rebuild()
    elif sys.argv[1] == "search":
        if len(sys.argv) < 3: print('search "query"'); sys.exit(1)
        search(sys.argv[2])
