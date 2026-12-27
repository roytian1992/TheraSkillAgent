"""Foreground, loopback-only BGE-M3 encoder for an isolated knowledge workspace."""
from __future__ import annotations

import argparse
import base64
import os
from pathlib import Path
from threading import Lock


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model-dir", type=Path, required=True)
    parser.add_argument("--port", type=int, default=8081)
    parser.add_argument("--threads", type=int, default=8)
    args = parser.parse_args()
    if not 1 <= args.threads <= 64 or not 1024 <= args.port <= 65535:
        parser.error("Invalid port or CPU thread count")
    os.environ.update(CUDA_VISIBLE_DEVICES="", HF_HUB_OFFLINE="1", TRANSFORMERS_OFFLINE="1",
                      TOKENIZERS_PARALLELISM="false", OMP_NUM_THREADS=str(args.threads),
                      MKL_NUM_THREADS=str(args.threads))
    import torch
    import uvicorn
    from fastapi import FastAPI, HTTPException
    from sentence_transformers import SentenceTransformer

    torch.set_num_threads(args.threads)
    model = SentenceTransformer(str(args.model_dir.resolve(strict=True)), device="cpu",
                                local_files_only=True, trust_remote_code=False)
    if model.get_sentence_embedding_dimension() != 1024:
        raise ValueError("Local BGE-M3 weights required")
    lock = Lock()
    app = FastAPI(docs_url=None, redoc_url=None)

    @app.get("/health")
    def health():
        return {"status": "ok", "model": "bge-m3", "dimensions": 1024, "device": "cpu"}

    @app.post("/v1/embeddings")
    def embeddings(payload: dict):
        texts = payload.get("input")
        texts = [texts] if isinstance(texts, str) else texts
        encoding = payload.get("encoding_format", "float")
        if (payload.get("model") != "bge-m3" or payload.get("dimensions", 1024) != 1024
                or encoding not in ("base64", "float") or not isinstance(texts, list)
                or not 1 <= len(texts) <= 128
                or any(not isinstance(t, str) or not t.strip() for t in texts)):
            raise HTTPException(status_code=400, detail="Bad BGE-M3 request")
        with lock:
            lens = model.tokenizer(texts, add_special_tokens=True, truncation=False,
                                   return_length=True)["length"]
            if max(lens) > model.max_seq_length or sum(lens) > 49152:
                raise HTTPException(status_code=413, detail="Input exceeds local encoder budget")
            batch = min(32, max(1, 8192 // max(lens)))
            with torch.inference_mode():
                vectors = model.encode(texts, normalize_embeddings=True, batch_size=batch,
                                       convert_to_numpy=True, show_progress_bar=False)
        data = [{"index": i, "object": "embedding",
                 "embedding": (base64.b64encode(v.astype("<f4").tobytes()).decode("ascii")
                               if encoding == "base64" else v.tolist())}
                for i, v in enumerate(vectors)]
        return {"object": "list", "model": "bge-m3", "data": data,
                "usage": {"prompt_tokens": sum(lens), "total_tokens": sum(lens)}}

    uvicorn.run(app, host="127.0.0.1", port=args.port, access_log=False)


if __name__ == "__main__":
    main()
