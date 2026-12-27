"""Read-only access to a versioned development library of supervision observations."""
from __future__ import annotations

import hashlib
from pathlib import Path
import sqlite3
import json

import numpy as np


def normalized(matrix):
    a = np.asarray(matrix, dtype=np.float32)
    if a.ndim != 2 or a.shape[1] != 1024 or not np.isfinite(a).all():
        raise ValueError("Expected finite 1024-dimensional BGE-M3 embeddings")
    lengths = np.linalg.norm(a, axis=1, keepdims=True)
    if not np.isfinite(lengths).all() or (lengths <= 0).any():
        raise ValueError("Invalid embedding norm")
    return a / lengths


def local_embeddings(texts):
    from domains.theraskill.theraskill_llm import OpenAICompatibleEmbeddingClient
    from theraskill_agent.indexing.embedding import resolve
    cfg = resolve()
    if cfg["name"] != "bge-m3" or cfg["endpoint"] != "http://127.0.0.1:18193/v1/embeddings":
        raise ValueError("The supervision library uses only the pinned local BGE-M3 service")
    matrix = normalized(OpenAICompatibleEmbeddingClient(cfg).embed(texts))
    if len(matrix) != len(texts):
        raise ValueError("Embedding response has the wrong length")
    return matrix


class SupervisionCore:
    """One SQLite file per immutable build. Search finds candidates only."""

    def __init__(self, path):
        self.path = Path(path).resolve()
        self.db = sqlite3.connect(self.path.as_uri() + "?mode=ro", uri=True)
        self.db.row_factory = sqlite3.Row
        meta = dict(self.db.execute("SELECT name, value FROM metadata"))
        if meta.get("model") != "bge-m3" or meta.get("format") != "supervision-v1":
            self.db.close()
            raise ValueError("Unsupported supervision library")
        self.version = meta["version"]

    def __enter__(self):
        return self

    def __exit__(self, *args):
        self.db.close()

    def list_cards(self, area=None):
        rows = self.db.execute("SELECT * FROM cards WHERE ? IS NULL OR area=? ORDER BY id", (area,area))
        result = [dict(r) for r in rows]
        if not result:
            raise ValueError("No cards in the specified area")
        return result

    def get(self, card_id, *, evidence=False):
        row = self.db.execute("SELECT * FROM cards WHERE id=?", (card_id,)).fetchone()
        if row is None:
            raise KeyError(card_id)
        card = dict(row)
        if evidence:
            refs = self.db.execute("""SELECT e.*,s.file,s.sha256 FROM evidence AS e
                JOIN sources AS s ON s.id=e.source WHERE e.card=? ORDER BY e.kind,e.id""",(card_id,))
            card["evidence"] = [dict(r) for r in refs]
        return card

    def references(self, selected):
        """Pass only an explicitly selected teaching card to LearningJudge. None means abstain."""
        if selected is None:
            return []
        card = self.get(selected)
        text = "\n".join(card[k] for k in ("title","applies","boundary","practice"))
        return [dict(unit_id=f"study-{self.version}-{selected}", text=text,
                     source_kind="development_supervision_card", label=card["title"],
                     allowed_use="开发用解释线索。逐项核实本轮说话人、对象、时间和语气。",
                     forbidden_use="不得追加评分标准、替当前来访者补充事实或推断效果。",
                     text_sha256=hashlib.sha256(text.encode()).hexdigest())]

    def rank(self, queries, *, area=None, method="combined"):
        ids = [c["id"] for c in self.list_cards(area)]
        q = normalized(queries)
        scores = {}
        for key in ids:
            grouped = {}
            for kind, data in self.db.execute("SELECT kind,vector FROM vectors WHERE card=? ORDER BY id",(key,)):
                grouped.setdefault(kind, []).append(np.frombuffer(data,dtype="<f4"))
            sims = {k:(q @ normalized(v).T).max(axis=1) for k,v in grouped.items()}
            scores[key] = (0.5*sims["key"] + 0.5*sims["cue"] if method=="combined" else sims[method])
        matrix = np.stack([scores[k] for k in ids], axis=1)
        return [[(ids[j], float(row[j])) for j in np.argsort(-row,kind="stable")] for row in matrix]

    def search(self, text, *, area=None, limit=3, method="combined"):
        if not text.strip() or limit < 1:
            raise ValueError("Provide a query and positive limit")
        ranked = self.rank(local_embeddings([text]), area=area, method=method)[0]
        return [dict(self.get(key), similarity=score) for key,score in ranked[:limit]]
