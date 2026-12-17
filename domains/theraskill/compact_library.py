"""Opt-in research retrieval. Examples deliberately do not implement the scoring reference format."""
from pathlib import Path
import hashlib
import json
import sqlite3

import numpy as np

from .supervision_core import local_embeddings, normalized


class CompactLibrary:
    def __init__(self, folder):
        self.folder=Path(folder).resolve()
        path=self.folder/"compact.sqlite"
        audit=json.loads((self.folder/"database.json").read_text())
        if hashlib.sha256(path.read_bytes()).hexdigest()!=audit["sha256"]:
            raise ValueError("Compact collection checksum mismatch")
        self.db=sqlite3.connect(path.as_uri()+"?mode=ro",uri=True)
        self.db.row_factory=sqlite3.Row
        self.policy=dict(self.db.execute("SELECT lane,purpose FROM use_policy"))
        self.cache={}

    def __enter__(self):
        return self

    def __exit__(self,*args):
        self.db.close()

    def catalog(self):
        return [dict(r) for r in self.db.execute("SELECT * FROM library_catalog ORDER BY lane,n DESC,topic")]

    def get(self, example_id):
        hit=self.db.execute("SELECT * FROM examples WHERE id=?",(example_id,)).fetchone()
        if hit is None:
            raise KeyError(example_id)
        result=dict(hit)
        del result["vector"]
        for k in ("tags","location"):
            result[k]=json.loads(result[k])
        result["purpose"]=self.policy[result["lane"]]
        return result

    def rank(self, vectors, *, lane, topic=None, limit=3, exclude_sources=()):
        if lane not in self.policy or not 1<=limit<=30:
            raise ValueError("Specify a valid purpose and a result limit of 1 to 30")
        key=(lane,topic)
        if key not in self.cache:
            rows=list(self.db.execute(
                "SELECT id,source_group,vector FROM examples WHERE lane=? AND (? IS NULL OR topic=?) ORDER BY id",
                (lane,topic,topic)))
            if not rows:
                raise ValueError("No candidates for this topic")
            self.cache[key]=([(r[0],r[1]) for r in rows],normalized([np.frombuffer(r[2],dtype="<f4") for r in rows]))
        ids,v=self.cache[key]
        result=[]
        banned=set(exclude_sources)
        for scores in normalized(vectors)@v.T:
            seen=set(banned)
            hits=[]
            for i in np.argsort(-scores,kind="stable"):
                rid,group=ids[i]
                if group in seen:
                    continue
                seen.add(group)
                hits.append((rid,float(scores[i])))
                if len(hits)==limit:
                    break
            result.append(hits)
        return result

    def search(self, text, *, lane, topic=None, limit=3, exclude_sources=()):
        if not text.strip() or lane not in self.policy:
            raise ValueError("Provide a nonempty query and one knowledge purpose")
        ranked,=self.rank(local_embeddings([text]),lane=lane,topic=topic,limit=limit,exclude_sources=exclude_sources)
        return [dict(self.get(key),similarity=score) for key,score in ranked]
