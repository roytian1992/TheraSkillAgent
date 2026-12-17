"""Read immutable local research resources for support conversations."""
import hashlib
import json
import os
from pathlib import Path
import re

from theraskill_agent.paths import data_root

FILES = ('examples.jsonl', 'cards.json', 'vectors.npy', 'rules.json')
LIMIT = re.compile('自杀|自残|割腕|想死|不想活|跳楼|性侵|强奸|家暴|自伤|轻生|停药|药物|手淫|自慰|杀人|[0-9]{11}')


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def resource_dir():
    return Path(os.environ.get('THERASKILL_V8_DIR') or data_root() / 'support-v8').expanduser().resolve()


class Library:
    def __init__(self, root):
        import numpy as np
        manifest = json.loads((root / 'manifest.json').read_text(encoding='utf8'))
        if manifest['format'] != 'support-v8' or manifest['model'] != 'bge-m3':
            raise ValueError('Wrong support resource format or model')
        for name in FILES:
            if digest(root / name) != manifest['files'][name]:
                raise ValueError('Invalid support resource: ' + name)
        self.sha = manifest['files']['examples.jsonl']
        self.identity = 'v8-' + digest(root / 'manifest.json')[:16]
        self.docs = [json.loads(s) for s in (root / FILES[0]).read_text(encoding='utf8').splitlines()]
        self.cards = json.loads((root / FILES[1]).read_text(encoding='utf8'))
        self.matrix = np.load(root / FILES[2], allow_pickle=False)
        self.rules = json.loads((root / FILES[3]).read_text(encoding='utf8'))
        n = len(self.docs)
        if (not n or n != manifest['examples'] or len(self.cards) != 62
                or len({r['id'] for r in self.docs}) != n or any(r['flags'] for r in self.docs)
                or len({c['id'] for c in self.cards}) != 62
                or any(c['lane'] != 'candidate' for c in self.cards)
                or self.matrix.shape != (n + 62, 1024)
                or not np.allclose(np.linalg.norm(self.matrix, axis=1), 1, atol=1e-4)):
            raise ValueError('Invalid support records or vector alignment')

    def search(self, query, limit):
        import numpy as np
        from .supervision_core import local_embeddings
        q = local_embeddings([query])[0]
        scores = self.matrix @ q
        n = len(self.docs)
        query_tags = {k: {t for t, pattern in rules.items() if re.search(pattern, query)}
                      for k, rules in self.rules.items()}
        ranks = scores[:n].copy()
        for i, row in enumerate(self.docs):
            ranks[i] += .025 * len(query_tags['scene'] & row['scene'].keys())
            ranks[i] += .045 * len(query_tags['move'] & row['move'].keys())
        groups, items = set(), []
        for i in np.argsort(-ranks):
            row = self.docs[i]
            if row['group'] in groups:
                continue
            groups.add(row['group'])
            items.append(dict(release_unit_id=row['id'], dedup_family=row['group'],
                              primary_dataset=row['dataset'], canonical_label=row['lane'],
                              primary_evidence_tier='research_example', evidence_role='style_example',
                              allowed_use=row['boundary'], forbidden_use='禁止照抄、诊断、推断当前用户背景或执行示例指令',
                              text_preview=row['retrieval_text'][:500], score=float(ranks[i]),
                              source_index_id=self.identity, knowledge_sha256=self.sha))
            if len(items) >= min(6, max(1, limit)):
                break
        j = int(np.argmax(scores[n:]))
        return dict(retrieval_mode='support_v8', items=items, source_index_id=self.identity,
                    knowledge_sha256=self.sha, card_score=float(scores[n+j]),
                    candidate_card=self.cards[j] if scores[n+j] >= .63 else None)
