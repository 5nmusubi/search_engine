# /// script
# requires = ["sentence-transformers", "optimum[onnxruntime]"]
# ///
import time
from sentence_transformers import CrossEncoder

def test_reranker():
    print("Testing ONNX backend on CrossEncoder...")
    
    q_docs = [("テストクエリ", "これはテストドキュメントです1")]*30
    
    try:
        t0 = time.time()
        # The user's doc claims CrossEncoder accepts backend="onnx" and this model_kwargs.
        ce_onnx = CrossEncoder(
            "hotchpotch/japanese-reranker-xsmall-v2",
            backend="onnx",
            model_kwargs={"file_name": "onnx/model_qint8_avx2.onnx"}
        )
        t1 = time.time()
        print(f"ONNX Load Time: {t1-t0:.2f}s")
        
        t0 = time.time()
        scores_onnx = ce_onnx.predict(q_docs)
        t1 = time.time()
        print(f"ONNX Inference Time (30 pairs): {t1-t0:.2f}s")
        print(f"Scores: {scores_onnx[:2]}")
    except Exception as e:
        print(f"ONNX Error: {e}")

if __name__ == "__main__":
    test_reranker()
