#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.12,<3.14"
# dependencies = [
#     "fugashi[unidic-lite]>=1.4",
#     "rank-bm25>=0.2",
#     "sentence-transformers>=4.0",
#     "jamdict>=0.1a11",
#     "jamdict-data>=1.5",
#     "nltk>=3.9",
#     "torch>=2.0",
#     "transformers>=4.40",
#     "sentencepiece>=0.1",
#     "abbreviation-extractor>=0.1",
#     "llama-cpp-python>=0.3",
#     "huggingface-hub>=0.20",
#     "numpy>=1.24",
#     "ahocorasick-rs>=0.22",
#     "unidic-lite",
# ]
# ///
import sys
from pathlib import Path

# Add project root to sys.path so we can import the module correctly
sys.path.insert(0, str(Path.cwd()))

import json
from experiments.exp4_idf_pollution import SearchEngine, BM25Index, BM25F_FIELD_CONFIGS

def run_grid_search(data_dir, queries_file):
    # Load queries
    with open(queries_file, 'r', encoding='utf-8') as f:
        data = json.load(f)
        queries = data.get("queries", data) if isinstance(data, dict) else data

    # Initialize Engine (it builds Tokenizer, Expander, PreTokInjector)
    print("Building engine to parse chunks and get dependencies...")
    engine = SearchEngine.build(Path(data_dir))
    
    chunks = engine.chunks
    tokenizer = engine._tokenizer
    pretok = engine._pretok
    
    # Store default parameters
    k1_vals = [0.9, 1.2, 1.5]
    b_body_vals = [0.3, 0.5, 0.75]
    b_title_vals = [0.5, 0.75, 0.9]
    delta_vals = [0.5, 1.0, 1.5]
    
    best_hit5 = -1
    best_mrr = -1
    best_params = None
    
    total_iters = len(k1_vals) * len(b_body_vals) * len(b_title_vals) * len(delta_vals)
    iter_idx = 0
    
    print(f"Starting Grid Search space: {total_iters} configurations")
    
    for k1 in k1_vals:
        for b_body in b_body_vals:
            for b_title in b_title_vals:
                for delta in delta_vals:
                    iter_idx += 1
                    
                    # Create custom configs
                    configs = [
                        {"name": "title", "weight": 3.0, "b": b_title},
                        {"name": "breadcrumb", "weight": 2.0, "b": 0.3},
                        {"name": "body", "weight": 1.0, "b": b_body},
                    ]
                    
                    pretok_dict = pretok._index_dict if pretok else None
                    
                    # Build a new BM25 index with current hyperparameters
                    bm25 = BM25Index(
                        chunks, tokenizer, 
                        field_configs=configs, 
                        k1=k1, 
                        delta=delta,
                        pretok_dict=pretok_dict
                    )
                    
                    # Update engine's BM25 index
                    engine._bm25 = bm25
                    
                    hits_5 = 0
                    mrr_sum = 0.0
                    
                    for q in queries:
                        doc_id = q.get("source_doc") or q.get("doc_id")
                        query_text = q["query"]
                        
                        hits = engine.query(
                            query_text,
                            no_translate=True,
                            no_rerank=True,
                            no_dense=True,
                            top_k=5
                        )
                        
                        target_substring = q.get("target_substring", q.get("target", "")).lower()
                        
                        rank = -1
                        for i, hit in enumerate(hits):
                            body = hit.get("text", "").lower()
                            title = hit.get("title", "").lower()
                            if target_substring in body or target_substring in title:
                                rank = i + 1
                                break
                                
                        if rank != -1:
                            hits_5 += 1
                            mrr_sum += 1.0 / rank
                            
                    avg_mrr = mrr_sum / len(queries)
                    acc_5 = hits_5 / len(queries)
                    
                    print(f"[{iter_idx}/{total_iters}] k1={k1:.1f}, b_body={b_body:.2f}, b_title={b_title:.2f}, delta={delta:.1f} => Hit@5: {acc_5*100:.1f}% ({hits_5}/{len(queries)}), MRR: {avg_mrr:.4f}")
                    
                    if hits_5 > best_hit5 or (hits_5 == best_hit5 and avg_mrr > best_mrr):
                        best_hit5 = hits_5
                        best_mrr = avg_mrr
                        best_params = (k1, b_body, b_title, delta)
                        
    print("====================================")
    print(f"BEST PARAMS: k1={best_params[0]}, b_body={best_params[1]}, b_title={best_params[2]}, delta={best_params[3]}")
    print(f"BEST SCORE: Hit@5 {best_hit5/len(queries)*100:.1f}%, MRR {best_mrr:.4f}")

if __name__ == "__main__":
    run_grid_search("test_data", "benchmarks/queries.json")
