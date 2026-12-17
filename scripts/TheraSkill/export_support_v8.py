"""Export a private V8 research resource directory from verified local builds."""
import argparse
import json
from pathlib import Path
import numpy as np
import faiss
from domains.theraskill.skill_grounding import STEPS
from domains.theraskill.support_v8 import FILES, Library, digest
from domains.theraskill.supervision_core import local_embeddings


def export(clean, catalog, dest):
    report = json.loads((clean/'tags-v2/report.json').read_text())
    manifest = json.loads((clean/'manifest.json').read_text())
    tagged = clean/'tags-v2/knowledge.jsonl'
    if (digest(tagged) != report['knowledge'] or digest(clean/'knowledge.jsonl') != report['base']
            or report['base'] != manifest['files']['knowledge.jsonl']
            or digest(clean/'index.faiss') != manifest['files']['index.faiss']
            or manifest['model'] != 'bge-m3'):
        raise ValueError('Stale source files')
    docs = [json.loads(s) for s in tagged.read_text().splitlines()]
    idx = faiss.read_index(str(clean/'index.faiss'))
    original = (clean/'knowledge.jsonl').read_text().splitlines()
    if idx.ntotal != len(docs) or idx.d != 1024:
        raise ValueError('Invalid vector count')
    keep = []
    for i, (row, line) in enumerate(zip(docs, original, strict=True)):
        base = json.loads(line)
        if any(row[k] != base[k] for k in ('id','retrieval_text','group')):
            raise ValueError('Wrong metadata order')
        if not row['flags']:
            keep.append(i)
    fields = ('id','title','goal','enter','skip','steps','exit','repair','lane')
    cards = [{k:c[k] for k in fields} for c in json.loads(catalog.read_text())['cards']
             if c['lane']=='candidate']
    source = {c['id']:c for c in json.loads(catalog.read_text())['cards']}
    for c in cards:
        c['branches'] = [{k:b[k] for k in ('condition','response','target')}
                         for b in source[c['id']]['branches']]
        c['state'] = source[c['id']]['state']
    inputs = [c['title']+' '+c['enter']+' '+c['goal'] for c in cards]
    vectors = np.vstack([idx.reconstruct_n(0,idx.ntotal)[keep]] +
                        [local_embeddings(inputs[i:i+16]) for i in range(0,len(inputs),16)])
    samples = [docs[i] for i in keep]
    steps = [s for c in cards for s in c['steps']]
    mat = np.vstack([local_embeddings(steps[i:i+16]) for i in range(0,len(steps),16)])
    similarity = mat @ vectors[:len(keep)].T
    offset = 0
    for card in cards:
        card['links'] = []
        for move, step in zip(STEPS[card['id']],card['steps'],strict=True):
            matches = {}
            for j in np.argsort(-similarity[offset]):
                row = samples[j]
                if similarity[offset,j] < .52 or len(matches) == 4:
                    break
                if row['move'].get(move) == 'editor':
                    matches.setdefault(row['group'],row['id'])
            card['links'].append(list(matches.values()))
            offset += 1
    dest.mkdir(mode=0o700,parents=True,exist_ok=False)
    (dest/FILES[0]).write_text(''.join(json.dumps(docs[i],ensure_ascii=False)+'\n' for i in keep))
    (dest/FILES[1]).write_text(json.dumps(cards,ensure_ascii=False))
    np.save(dest/FILES[2],vectors)
    (dest/FILES[3]).write_text(Path(__file__).with_name('support_v8_rules.json').read_text())
    info = dict(format='support-v8-joint',model='bge-m3',examples=len(keep),cards=len(cards),
                files={f:digest(dest/f) for f in FILES})
    (dest/'manifest.json').write_text(json.dumps(info,indent=2))
    print(Library(dest).identity,len(keep),len(cards))


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    for arg in ('clean','catalog','dest'):
        parser.add_argument(arg,type=Path)
    export(**vars(parser.parse_args()))
