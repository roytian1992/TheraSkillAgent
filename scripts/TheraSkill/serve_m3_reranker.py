"""Optional loopback-only BGE-M3 pair scorer for retrieval development."""
from __future__ import annotations

import argparse
import hashlib
import os
from pathlib import Path
import threading


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--model-dir', type=Path, required=True)
    parser.add_argument('--threads', type=int, default=8)
    parser.add_argument('--port', type=int, default=18194)
    args = parser.parse_args()
    if not 1 <= args.threads <= 64 or not 1024 <= args.port <= 65535:
        parser.error('Invalid CPU thread count or port number')
    os.environ.update(CUDA_VISIBLE_DEVICES='', TRANSFORMERS_OFFLINE='1', HF_HUB_OFFLINE='1',
                      TOKENIZERS_PARALLELISM='false', OMP_NUM_THREADS=str(args.threads),
                      MKL_NUM_THREADS=str(args.threads))
    import torch
    from transformers import AutoTokenizer, AutoModelForSequenceClassification
    import uvicorn
    from fastapi import FastAPI, HTTPException

    torch.set_num_threads(args.threads)
    root = args.model_dir.resolve(strict=True)
    with (root / 'model.safetensors').open('rb') as handle:
        sha = hashlib.file_digest(handle, 'sha256').hexdigest()
    tokenizer = AutoTokenizer.from_pretrained(root, local_files_only=True, trust_remote_code=False)
    model = AutoModelForSequenceClassification.from_pretrained(
        root, local_files_only=True, trust_remote_code=False, use_safetensors=True).eval()
    if model.config.num_labels != 1 or model.config.hidden_size != 1024:
        raise ValueError('An M3 single-logit cross-encoder is required')
    app = FastAPI(docs_url=None, redoc_url=None)
    lock = threading.Lock()

    @app.get('/health')
    def health():
        return dict(model='bge-m3-reranker', weights_sha256=sha, status='ok', device='cpu')

    @app.post('/v1/rerank')
    def rerank(payload: dict):
        items = payload.get('pairs')
        if (payload.get('weights_sha256') != sha or not isinstance(items, list)
                or not 1 <= len(items) <= 64 or any(
                    not isinstance(p, list) or len(p) != 2 or any(
                        not isinstance(t, str) or not t.strip() or len(t) > 4096 for t in p)
                    for p in items)):
            raise HTTPException(status_code=400, detail='Bad local reranking request')
        with lock, torch.inference_mode():
            features = tokenizer(items, padding=False, truncation=False, return_length=True)
            lengths = features.pop('length')
            if max(lengths) > 1536 or sum(lengths) > 24576:
                raise HTTPException(status_code=413, detail='Input exceeds reranker budget')
            order = sorted(range(len(items)), key=lengths.__getitem__)
            scores = [None] * len(items)
            batch = max(1, min(32, 6144 // max(lengths)))
            for start in range(0, len(order), batch):
                indices = order[start:start+batch]
                docs = [{k: v[i] for k, v in features.items()} for i in indices]
                inputs = tokenizer.pad(docs, padding=True, return_tensors='pt')
                vals = model(**inputs, return_dict=True).logits.view(-1).float().tolist()
                for i, val in zip(indices, vals, strict=True):
                    scores[i] = val
        return dict(weights_sha256=sha, logits=scores)

    uvicorn.run(app, host='127.0.0.1', port=args.port, access_log=False)


if __name__ == '__main__':
    main()
