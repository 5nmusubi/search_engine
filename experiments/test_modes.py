import time
import os
import sys

# ensure we import v44_master
sys.path.insert(0, os.path.abspath('versions'))
from v44_master import SearchEngine

corpus = "test_data/"
query_text = "サーキットブレーカーのハーフオープン状態" # "circuit breaker half-open state"

print("=== MODE: bm25_only ===")
t0 = time.time()
engine_bm25 = SearchEngine.build(corpus, use_translation=False, dense_fallback=False, rerank_top_k=0)
t_init_bm25 = time.time() - t0
print(f"Init Overhead: {t_init_bm25:.2f}s")
t1 = time.time()
res1 = engine_bm25.query(query_text)
t_query_bm25 = time.time() - t1
print(f"Query Latency: {t_query_bm25*1000:.2f}ms")
print(f"Top Hit: {res1[0].chunk.title if res1 else 'None'}\n")

print("=== MODE: bm25_translate ===")
t0 = time.time()
engine_trans = SearchEngine.build(corpus, use_translation=True, dense_fallback=False, rerank_top_k=0)
t_init_trans = time.time() - t0
print(f"Init Overhead: {t_init_trans:.2f}s")
t1 = time.time()
res2 = engine_trans.query(query_text)
t_query_trans = time.time() - t1
print(f"Query Latency: {t_query_trans*1000:.2f}ms")
print(f"Top Hit: {res2[0].chunk.title if res2 else 'None'}\n")

print("=== MODE: full (Translate + Dense + Rerank) ===")
t0 = time.time()
engine_full = SearchEngine.build(corpus, use_translation=True, dense_fallback=True, rerank_top_k=30)
t_init_full = time.time() - t0
print(f"Init Overhead: {t_init_full:.2f}s")
t1 = time.time()
res3 = engine_full.query(query_text)
t_query_full = time.time() - t1
print(f"Query Latency: {t_query_full*1000:.2f}ms")
print(f"Top Hit: {res3[0].chunk.title if res3 else 'None'}\n")
