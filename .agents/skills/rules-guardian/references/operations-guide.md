# Operations Guide

## Running a Coverage Audit
To run a coverage audit for the rules-guardian skill, execute the following command:

```bash
uv run .agents/skills/rules-guardian/scripts/audit_coverage.py .agents/skills/rules-guardian --log
```

If `uv` is unavailable, standard `python3` can also be used.
The coverage audit verifies that queries defined in `evals/coverage_queries.json` are answered by the files in the `references/` directory using BM25 search matching.
If there are gaps, you should update these reference files to cover the missing topics.
