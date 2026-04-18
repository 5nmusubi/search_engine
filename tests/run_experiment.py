#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.12,<3.14"
# dependencies = []
# ///
"""
run_experiment.py — Run an experiment and capture its output.

Results are saved to:
  benchmarks/results/experiments/<experiment_name>_<timestamp>.txt

Usage:
  uv run --script tests/run_experiment.py experiments/001_test_idea.py
  # via Makefile:
  make exp-test E=001_test_idea
"""

from __future__ import annotations

import subprocess
import sys
import time
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
RESULTS_DIR = PROJECT_ROOT / "benchmarks" / "results" / "experiments"


def main() -> None:
    if len(sys.argv) < 2:
        print("Usage: run_experiment.py <experiment_script.py> [extra args...]")
        sys.exit(1)

    exp_path = Path(sys.argv[1]).resolve()
    extra_args = sys.argv[2:]

    if not exp_path.exists():
        print(f"ERROR: Experiment not found: {exp_path}", file=sys.stderr)
        sys.exit(1)

    exp_name = exp_path.stem
    ts = time.strftime("%Y%m%d_%H%M%S")

    print("=" * 60)
    print(f" Experiment Runner")
    print("=" * 60)
    print(f"  Script:  {exp_path.name}")
    print(f"  Name:    {exp_name}")
    print(f"  Args:    {extra_args or '(none)'}")
    print()

    # Run experiment via uv
    cmd = ["uv", "run", "--script", str(exp_path)] + extra_args
    print(f"  $ {' '.join(cmd)}")
    print("─" * 60)

    t0 = time.perf_counter()
    result = subprocess.run(
        cmd,
        capture_output=False,
        text=True,
        cwd=str(PROJECT_ROOT),
    )
    elapsed = time.perf_counter() - t0

    print("─" * 60)
    print(f"  Exit code: {result.returncode}")
    print(f"  Elapsed:   {elapsed:.1f}s")

    # Save output
    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    out_path = RESULTS_DIR / f"{exp_name}_{ts}.txt"

    with open(out_path, "w") as f:
        f.write(f"Experiment: {exp_name}\n")
        f.write(f"Script: {exp_path}\n")
        f.write(f"Timestamp: {ts}\n")
        f.write(f"Exit code: {result.returncode}\n")
        f.write(f"Elapsed: {elapsed:.1f}s\n")
        f.write(f"Args: {extra_args}\n")
        f.write("=" * 60 + "\n")
        # stdout/stderr went to terminal directly, note that in the file
        f.write("(output was streamed to terminal)\n")

    print(f"\n  ✓ Log saved to {out_path.relative_to(PROJECT_ROOT)}")


if __name__ == "__main__":
    main()
