"""Build and verify auxiliary search keys under the managed index's lifecycle.

One principle remains one knowledge unit. A search key never becomes a separate
evidence item, even if it retrieves the same principle through several views.
"""
from __future__ import annotations

import json
import shutil
import sqlite3
from contextlib import closing
from pathlib import Path

from ..common import identity, read_json, safe_path
from ..knowledge import project
from ...paths import resource_root
from . import (ALLOWED, AREAS, CARD_FILE, FAMILY, FORBIDDEN, PROFILE, RESTRICTED, ROLE,
               ROUTE, UNIT_FORMAT, is_profile)

SNAPSHOT = 'supervision-units.jsonl'
KEY_MATRIX = 'supervision-keys.f32'
DIM = 1024


def _read(path):
    with Path(path).open(encoding='utf-8-sig') as handle:
        for line in handle:
            if line.strip():
                yield json.loads(line)


def detect(path):
    first = next(_read(path), {})
    if isinstance(first, dict) and ('supervision' in first or first.get('canonical_knowledge_type') == ROLE):
        return PROFILE
    return None


def _texts(values, label):
    if (not isinstance(values, list) or not values
            or any(not isinstance(s, str) or not s.strip() for s in values)):
        raise ValueError(f'Empty or malformed supervision {label}')


def load_units(path):
    from domains.theraskill.skill_grounding import STEPS
    cards = read_json(resource_root() / CARD_FILE)
    catalog_sha = identity(cards)
    if ([c['id'] for c in cards] != list(STEPS)
            or any(c['lane'] != 'candidate' or 'links' in c or len(c['steps']) != len(STEPS[c['id']])
                   or not c['enter_en'].strip() for c in cards)):
        raise ValueError('Invalid candidate Skill catalog')
    units, terms, reverse = [], {}, {}
    parents, ids, queries = set(), set(), set()
    for line, raw in enumerate(_read(path), 1):
        row = project(raw, line)
        s = raw.get('supervision') or {}
        uid = row['release_unit_id']
        code = s.get('code')
        area = s.get('area')
        quality = raw.get('quality', {})
        if (s.get('schema') != UNIT_FORMAT or uid in parents or not isinstance(code, str)
                or not code.isascii() or not code.isalnum() or code.upper() != code
                or uid != 'principle_' + code.lower()
                or s.get('catalog_sha256') != catalog_sha
                or row['dedup_family'] != FAMILY or row['default_route'] != ROUTE
                or row['canonical_knowledge_type'] != ROLE or row['primary_language'] != 'zh'
                or row['primary_evidence_tier'] != 'editorial_candidate'
                or row['release_unit_type'] != 'candidate' or row['registry_status'] != 'candidate'
                or s.get('audience') != 'psychological_training_supervision'
                or quality.get('release') is not False or quality.get('human_reviewed') is not False
                or quality.get('authorship') != 'Codex_manual_editorial'
                or not row['retrieval_eligible'] or not row['embedding_eligible']
                or code in RESTRICTED or area not in AREAS or area == 'safeguarding'
                or s.get('area_zh') != AREAS[area] or s.get('risk_scope') != 'routine_supervision'
                or s.get('situations_are_evidence') is not False
                or s.get('allowed_use') != ALLOWED or s.get('forbidden_use') != FORBIDDEN):
            raise ValueError(f'Invalid or restricted supervision unit: {uid}')
        parents.add(uid)
        _texts([row['canonical_label'], s.get('search_en')], 'heading')
        if not s['search_en'].isascii():
            raise ValueError(f'English search description required for {uid}')
        zh, en = s.get('tags_zh'), s.get('tags_en')
        _texts(zh, 'Chinese tags')
        _texts(en, 'English tags')
        synonyms = s.get('synonyms') or {}
        if len(zh) != len(en) or len(set(zh)) != len(zh) or set(zh) != set(synonyms):
            raise ValueError(f'Unpaired tags for {uid}')
        for term, translation in zip(zh, en):
            aliases = synonyms[term]
            _texts(aliases, 'aliases')
            entry = (translation, aliases)
            if (not translation.isascii() or not any(c.isalpha() for c in translation)
                    or term.isascii() or len(set(aliases)) != len(aliases)
                    or terms.setdefault(term, entry) != entry
                    or reverse.setdefault(translation.casefold(), term) != term):
                raise ValueError(f'Inconsistent translation or synonyms for {term}')
        if not isinstance(s.get('skill_links'), list):
            raise ValueError(f'Missing explicit Skill links array for {uid}')
        seen = set()
        for link in s['skill_links']:
            k, step = link.get('id'), link.get('step')
            if (k not in STEPS or type(step) is not int or not 1 <= step <= len(STEPS[k])
                    or link.get('move') != STEPS[k][step - 1] or (k, step) in seen
                    or link.get('relation') != 'editorial_reference'
                    or link.get('automatic_activation') is not False):
                raise ValueError(f'Invalid or automatic Skill reference for {uid}')
            seen.add((k, step))
        if not s.get('situations'):
            raise ValueError(f'Missing situations for {uid}')
        for story in s['situations']:
            _texts([story.get(k) for k in ['id', 'query', 'supervisor_prompt']], 'situation')
            if (story.get('evidence') is not False or story['id'] in ids or story['query'] in queries
                    or set(story) != {'id', 'query', 'supervisor_prompt', 'evidence'}):
                raise ValueError(f'Ambiguous or misclassified scenario key for {uid}')
            ids.add(story['id'])
            queries.add(story['query'])
        units.append((row, s))
    if not units:
        raise ValueError('Empty supervision corpus')
    from .terms import canonical
    reserved = {canonical(k) for k in (*terms, *reverse)}
    aliases = [canonical(a) for _, names in terms.values() for a in names]
    if (len(reserved) != 2 * len(terms) or len(aliases) != len(set(aliases))
            or '' in aliases or reserved.intersection(aliases)):
        raise ValueError('A normalized tag or alias has more than one meaning')
    return units, cards


def key_records(units, cards):
    for row, s in units:
        yield ('english', row['release_unit_id'], s['search_en'])
    for _, s in units:
        for e in s['situations']:
            yield ('situation', e['id'], e['query'])
    for card in cards:
        yield ('skill_zh', card['id'], card['title'] + '。' + card['enter'])
    for card in cards:
        yield ('skill_en', card['id'], card['enter_en'])


def description(units, cards, keys, hybrid):
    links = [(l['id'], l['step']) for _, s in units for l in s['skill_links']]
    count = len(units)
    return dict(
        schema=PROFILE, catalog_sha256=identity(cards), key_order_sha256=identity(keys),
        principle_count=count, english_count=count, situation_count=sum(len(s['situations']) for _, s in units),
        tags=len({z for _, s in units for z in s['tags_zh']}),
        aliases=len({a for _, s in units for values in s['synonyms'].values() for a in values}),
        areas=len({s['area'] for _, s in units}), skills=len(cards), skill_steps=sum(len(c['steps']) for c in cards),
        linked_skills=len({k for k, _ in links}), linked_steps=len(set(links)),
        linked_units=sum(bool(s['skill_links']) for _, s in units),
        key_count=len(keys), key_vectors=len(keys) if hybrid else 0,
        total_vectors=(count + len(keys)) if hybrid else 0,
    )


def prepare(path, mapping, config):
    if mapping:
        raise ValueError('Supervision uses native structured knowledge. Remove field mappings.')
    if config and (config.get('name') != 'bge-m3' or int(config.get('dimensions') or DIM) != DIM):
        raise ValueError('The bilingual supervision profile requires the 1024-dimensional BGE-M3 encoder.')
    units, cards = load_units(path)
    keys = list(key_records(units, cards))
    return description(units, cards, keys, bool(config)), keys
def batches(keys, config):
    max_count = min(128, max(1, int(config.get('batch_size', 32))))
    max_chars = int(config.get('max_batch_chars') or 0)
    chunk, chars = [], 0
    for key in keys:
        if chunk and (len(chunk) >= max_count or max_chars and chars + len(key[2]) > max_chars):
            yield chunk
            chunk, chars = [], 0
        chunk.append(key)
        chars += len(key[2])
    if chunk:
        yield chunk


def _key_matrix(output, keys, config, notify, counts, check):
    import numpy as np
    from domains.theraskill.theraskill_llm import OpenAICompatibleEmbeddingClient

    cache = output / 'embedding-checkpoint.sqlite'
    matrix = output / KEY_MATRIX
    # Commit each request in the same resumable checkpoint as the main vectors,
    # but in a separate table so the main cursor counts only the principles.
    with closing(sqlite3.connect(cache)) as db:
        db.execute('CREATE TABLE IF NOT EXISTS key_vectors (pos INTEGER PRIMARY KEY, sha TEXT, data BLOB)')
        saved = db.execute('SELECT pos,sha,data FROM key_vectors ORDER BY pos').fetchall()
        if len(saved) > len(keys):
            raise ValueError('Unexpected key count in checkpoint')
        with matrix.open('wb') as dest:
            for i, (position, sha, data) in enumerate(saved):
                if (position != i or len(data) != DIM * 4 or sha != identity(keys[i])
                        or not np.isclose(np.linalg.norm(np.frombuffer(data, dtype='<f4')), 1, atol=1e-4)):
                    raise ValueError('Key embedding checkpoint is inconsistent')
                dest.write(data)
            start = len(saved)
            for chunk in batches(keys[start:], config):
                check()
                client = OpenAICompatibleEmbeddingClient(config)
                rows = np.array(client.embed([r[2] for r in chunk]), dtype='<f4')
                if rows.shape != (len(chunk), DIM) or not np.isfinite(rows).all():
                    raise ValueError('BGE-M3 returned invalid supervision key vectors')
                norms = np.linalg.norm(rows, axis=1)
                if not np.isfinite(norms).all() or (norms < 1e-10).any():
                    raise ValueError('Invalid supervision vector norms')
                rows /= norms[:, None]
                db.executemany('INSERT INTO key_vectors VALUES (?,?,?)',
                               [(start+i, identity(key), row.tobytes()) for i, (key, row) in enumerate(zip(chunk, rows))])
                db.commit()
                dest.write(rows.tobytes())
                start += len(chunk)
                notify('embedding_keys', counts, key_vectors=start, total_keys=len(keys))
                check()


def write_keys(source, output, keys, config, notify, counts, check):
    check()
    shutil.copyfile(source, output / SNAPSHOT)
    artifacts = {'supervision_units': SNAPSHOT}
    if config:
        _key_matrix(output, keys, config, notify, counts, check)
        artifacts['supervision_keys'] = KEY_MATRIX
    return artifacts


def load_matrix(root, manifest, units):
    import faiss
    import numpy as np

    directory = root / 'faiss_shards'
    shards = read_json(safe_path(directory, 'manifest.json'))['shards']
    if len(shards) != 1 or shards[0]['dimension'] != DIM:
        raise ValueError('Supervision requires one 1024-dimensional principle shard')
    pair = shards[0]['artifacts']
    for k in ['ids', 'index']:
        if 'faiss_shards/' + pair[k] not in manifest['files']:
            raise ValueError('Missing supervision shard file')
    expect = [{'retrieval_id': r['retrieval_id'], 'release_unit_id': r['release_unit_id']} for r, _ in units]
    if list(_read(safe_path(directory, pair['ids']))) != expect:
        raise ValueError('FAISS ID order differs from supervision unit order')
    main = faiss.read_index(str(safe_path(directory, pair['index'])))
    if (main.d != DIM or main.ntotal != len(units) or main.metric_type != faiss.METRIC_INNER_PRODUCT
            or not isinstance(main, faiss.IndexFlat)):
        raise ValueError('Expected BGE-M3 IndexFlatIP aligned to the supervision corpus')
    # The entire corpus is small. Scoring every eligible key avoids top-k
    # starvation after applying metadata filters or grouping by parent.
    aux = np.fromfile(safe_path(root, KEY_MATRIX), dtype='<f4')
    if aux.size != manifest['supervision']['key_vectors'] * DIM:
        raise ValueError('Wrong length for supervision key matrix')
    result = np.vstack([main.reconstruct_n(0, main.ntotal), aux.reshape(-1, DIM)])
    if not np.isfinite(result).all() or not np.allclose(np.linalg.norm(result, axis=1), 1, atol=1e-4):
        raise ValueError('Supervision vectors are non-finite or not normalized')
    result.flags.writeable = False
    return result


def verify(root, manifest):
    if not is_profile(manifest):
        raise ValueError('Invalid supervision profile')
    source = manifest['input']
    if manifest['index_id'] != 'idx_' + identity(source)[:24]:
        raise ValueError('Supervision index ID differs from immutable inputs')
    hybrid = source['mode'] == 'hybrid'
    expected = {'supervision_units': SNAPSHOT, **({'supervision_keys': KEY_MATRIX} if hybrid else {})}
    for key, name in expected.items():
        if manifest['artifacts'].get(key) != name or name not in manifest['files']:
            raise ValueError('Missing required supervision artifact')
    if (manifest['files'][SNAPSHOT]['sha256'] != source['knowledge_sha256']
            or hybrid != bool(manifest.get('embedding'))
            or hybrid and (manifest['embedding'].get('name') != 'bge-m3'
                           or manifest['embedding'].get('dimension') != DIM
                           or {k: v for k, v in manifest['embedding'].items() if k != 'dimension'} != source['embedding'])):
        raise ValueError('Supervision snapshot or BGE-M3 identity mismatch')
    units, cards = load_units(safe_path(root, SNAPSHOT))
    details = description(units, cards, list(key_records(units, cards)), hybrid)
    if (details != manifest.get('supervision') or manifest['counts']['indexed'] != len(units)
            or source['key_order_sha256'] != details['key_order_sha256']):
        raise ValueError('Search keys or Skill catalog changed')
    db_path = safe_path(root, manifest['artifacts']['sqlite_fts'])
    with closing(sqlite3.connect(f'{db_path.as_uri()}?mode=ro', uri=True)) as db:
        base = db.execute('SELECT retrieval_id,retrieval_text FROM retrieval_fts ORDER BY rowid').fetchall()
        if [(r['retrieval_id'], r['retrieval_text']) for r, _ in units] != base:
            raise ValueError('Supervision snapshot and searchable passages differ')
    if hybrid:
        load_matrix(root, manifest, units)
