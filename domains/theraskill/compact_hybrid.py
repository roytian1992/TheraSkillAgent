"""Fuse topical character bigrams and BGE-M3 similarity within the requested evidence type."""
from collections import Counter
import math
import re

from .compact_library import CompactLibrary, local_embeddings


def terms(text):
    text=re.sub(r"心理咨询师|咨询师|来访者|问答|对话|例子|一条|一段|请找|查找|一例"," ",text)
    tokens=set()
    for chunk in re.findall(r"[\u4e00-\u9fff]+|[a-z]+",text.lower()):
        if chunk.isascii():
            tokens.add(chunk)
        else:
            tokens.update(chunk[i:i+2] for i in range(len(chunk)-1))
    return tokens


class HybridLibrary(CompactLibrary):
    def search(self,text,*,lane,topic=None,limit=3,exclude_sources=()):
        if not text.strip() or lane not in self.policy or not 1<=limit<=30:
            raise ValueError("Invalid scoped request")
        matrix=local_embeddings([text])
        return [dict(self.get(key),score=score) for key,score in self.fuse(
            text,matrix,lane=lane,topic=topic,limit=limit,exclude_sources=exclude_sources)]

    def fuse(self, text, matrix, *, lane, topic=None,limit=3,exclude_sources=()):
        self.rank(matrix,lane=lane,topic=topic,limit=limit)
        ids,v=self.cache[(lane,topic)]
        dense=matrix[0]@v.T
        words=terms(text)
        index={}
        df=Counter()
        for key,a,b in self.db.execute("SELECT id,input,example FROM examples WHERE lane=? AND (? IS NULL OR topic=?)",
                                       (lane,topic,topic)):
            index[key]=words & terms(a if lane=="qa" else a+" "+b)
            df.update(index[key])
        weights={w:math.log((1+len(index))/(1+df[w])) for w in words if df[w]}
        scale=max(1,sum(weights.values()))
        scores=[(key,group,float(dense[i])+0.32*sum(weights[w] for w in sorted(index[key]))/scale)
                for i,(key,group) in enumerate(ids)]
        seen=set(exclude_sources)
        result=[]
        for key,group,score in sorted(scores,key=lambda item:-item[2]):
            if group not in seen:
                seen.add(group)
                result.append((key,score))
            if len(result)==limit:
                break
        return result
