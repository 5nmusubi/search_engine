---
trigger: model_decision
description: When working on qwen translation hallucination — specifically when detect_language, language detection, PreTokInjector, query augmentation, translation LLM, augmented query, SearchEngine.query, orig_query_text, mixed language...
---

# Learned: Qwen Translation Hallucination

**READ:** `.memory/mistakes/qwen-translation-hallucination.md`

## Past Mistakes (1 total)
- ❌ Run detect_language() on augmented query (after PreTokInjector) → ✅ Preserve orig_query_text before augmentation, run detect_language on original only

**Log new:** `python .agents/skills/memory-guardian/scripts/memory_manager.py learn "qwen-translation-hallucination" "<wrong>" "<right>"`
