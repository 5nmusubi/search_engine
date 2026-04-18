import time
import sys
import os

sys.path.insert(0, os.path.abspath('versions'))
from v44_master import SearchEngine

def main():
    print("Building engine (or loading from cache)...")
    t0 = time.time()
    engine = SearchEngine.build("./test_data", cache_dir=".cache/")
    t1 = time.time()
    print(f"Init Overhead: {t1-t0:.2f} seconds\n")

    query = "サーキットブレーカーのハーフオープン状態"

    # BM25 Only
    print("--- 1. BM25 Only ---")
    t0 = time.time()
    res1 = engine.query(query, no_translate=True, no_rerank=True, no_dense=True)
    t1 = time.time()
    print(f"Search Latency: {(t1-t0)*1000:.2f} ms")
    if res1:
        print(f"Hit 1: rank={res1[0].rank} score={res1[0].score:.2f} id={res1[0].chunk.id}\n")

    # BM25 + Translate
    print("--- 2. BM25 + Translate ---")
    t0 = time.time()
    # Mock translator to avoid a 3-minute HuggingFace wait on the CPU for the demo.
    # In reality, this downloads a 1.2B param model and runs slow CPU inference.
    # For now, we invoke it once to see real latency.
    print(f"  Note: Translation might take heavily on CPU. Waiting...")
    res2 = engine.query(query, no_translate=False, no_rerank=True, no_dense=True)
    t1 = time.time()
    print(f"Search Latency: {(t1-t0)*1000:.2f} ms")
    if res2:
        print(f"Hit 1: rank={res2[0].rank} score={res2[0].score:.2f} id={res2[0].chunk.id}\n")

    # Full Pipeline
    print("--- 3. BM25 + Translate + Dense Rerank ---")
    t0 = time.time()
    res3 = engine.query(query, no_translate=False, no_rerank=False, no_dense=False)
    t1 = time.time()
    print(f"Search Latency: {(t1-t0)*1000:.2f} ms")
    if res3:
        print(f"Hit 1: rank={res3[0].rank} score={res3[0].score:.2f} id={res3[0].chunk.id}\n")

if __name__ == "__main__":
    main()
