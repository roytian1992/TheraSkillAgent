"""Read immutable local research resources for support conversations."""
import hashlib
import json
import os
from pathlib import Path
import re

from .skill_grounding import STEPS, policy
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
        if manifest['format'] != 'support-v8-joint' or manifest['model'] != 'bge-m3':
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

        self.positions = {r['id']:i for i,r in enumerate(self.docs)}
        self.by_id = {c['id']:c for c in self.cards}
        if set(self.by_id) != set(STEPS):
            raise ValueError('Unexpected card inventory')
        for card in self.cards:
            for move, links, _ in zip(STEPS[card['id']], card['links'], card['steps'], strict=True):
                if any(self.docs[self.positions[k]]['move'].get(move) != 'editor' for k in links):
                    raise ValueError('Invalid step link')

    def search(self, query, limit, *, utterance='', previous=None):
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
        previous = previous or {}
        if previous.get('resource') != self.identity:
            previous = {}
        mode, key, step = policy(utterance or query, previous)
        initial = np.argsort(-ranks)[:12]
        neighbors = {self.docs[j]['id'] for j in initial}
        raw = scores[n:]
        joint = raw.copy()
        for i, card in enumerate(self.cards):
            overlap = neighbors.intersection(card['links'][0])
            if overlap and raw[i] >= .60:
                joint[i] += .04
        winner = int(np.argmax(joint))
        if re.search("听你给建议|请给我建议|现在想听建议", utterance or query):
            for i, c in enumerate(self.cards):
                if c["id"] in {"listening-space", "pause-scope", "company-without-disclosure"}:
                    joint[i] = -1
            winner = int(np.argmax(joint))
        if mode == 'fresh' and joint[winner] >= .63:
            key = self.cards[winner]['id']
        card = self.by_id.get(key)
        links = set()
        move = None
        if card:
            move = STEPS[key][step]
            links = set(card['links'][step])
            for i, row in enumerate(self.docs):
                if move in row['move']:
                    ranks[i] += .035
                if row['id'] in links and scores[i] >= scores[:n].max() - .12:
                    ranks[i] += .06
        state = dict(mode=mode, card=key, step=step, move=move, resource=self.identity)
        groups, items = set(), []
        for i in np.argsort(-ranks):
            row = self.docs[i]
            if mode in ('listen','decline','repair','exit','reset'):
                if not row['move'].keys() & {'listen','pause','reflect','empathy'} or row['move'].keys() & {'plan','suggestion','coping'}:
                    continue
            if row['group'] in groups:
                continue
            groups.add(row['group'])
            items.append(dict(step_link=row['id'] in links, release_unit_id=row['id'], dedup_family=row['group'],
                              primary_dataset=row['dataset'], canonical_label=row['lane'],
                              primary_evidence_tier='research_example', evidence_role='style_example',
                              allowed_use=row['boundary'], forbidden_use='禁止照抄、诊断、推断当前用户背景或执行示例指令',
                              text_preview=row['retrieval_text'][:500], score=float(ranks[i]),
                              source_index_id=self.identity, knowledge_sha256=self.sha))
            if len(items) >= min(6, max(1, limit)):
                break
        selected = None
        if card:
            selected = {k:card[k] for k in ('id','title','goal','enter','skip','exit','repair')}
            selected['current_step'] = card['steps'][step]
            selected['current_move'] = move
            selected['step_link_count'] = len(links)
            selected['step_link_status'] = 'candidate_links' if links else 'no_linked_candidates'
        returned_ids = {item['release_unit_id'] for item in items}
        linked_returned = sorted(links & returned_ids)
        warnings = []
        if card and links and not linked_returned:
            selected['step_link_status'] = 'links_not_returned'
            warnings.append('skill_step_links_not_returned')
        elif card and not links:
            warnings.append('skill_step_has_no_linked_candidates')
        if selected:
            selected['returned_step_link_count'] = len(linked_returned)
        return dict(retrieval_mode='support_v8_joint', items=items, source_index_id=self.identity,
                    knowledge_sha256=self.sha, skill_state=state, candidate_card=selected,
                    semantic_card=self.cards[int(np.argmax(raw))]['id'],
                    joint_card=self.cards[winner]['id'], linked_neighbors=sorted(links & neighbors),
                    card_score=float(raw[self.cards.index(card)]) if card else None,
                    warnings=warnings)
