"""Export the editorial supervision corpus. No text is read from raw conversations."""
from __future__ import annotations

import argparse
import json
from collections import Counter, defaultdict
from pathlib import Path

from domains.theraskill.skill_grounding import STEPS
from theraskill_agent.indexing.common import digest, identity, read_json, write_json
from theraskill_agent.indexing.supervision import (
    ALLOWED, AREAS, CARD_FILE, FAMILY, FORBIDDEN, PROFILE, RESTRICTED, ROLE, ROUTE, UNIT_FORMAT,
)
from theraskill_agent.paths import resource_root

FIXTURES = Path(__file__).parent / 'fixtures'
REWORD = {
    'application_0560': '回想一次直率表达时忽略了听者的感受',
    'application_0582': '情绪激动时说了令对方难受的重话',
    'application_0890': '面对他人的示好，拿不准怎样回应才不会被误解',
    'application_1108': '与已婚同事彼此有好感，对关系将来没有把握',
    'application_1154': '犹豫是否追求对方，既怕错过又怕给对方带来伤害',
    'application_1559': '刚毕业家人就希望自己承担弟弟读书的生活费',
    'application_1659': '临近毕业时看不清将来也提不起动力',
    'application_2228': '情绪上来时容易把话说得太重',
    'application_2822': '自己的物品被家人随意挪动，怀疑对方有敌意',
}
QUESTIONS = {
    'application_1154': '请先弄清对伤害的担心具体指什么，保留对方说不的权利。若涉及安全，暂停一般选择练习并请督导复核。',
    'application_2375': '先选一个已经做过的尝试。学员能否说清本人最期望改善的地方，以及这次尝试留下的困难？',
}


def keyed_rows(path, width):
    data = {}
    for n, row in enumerate(path.read_text(encoding='utf-8').splitlines(), 1):
        if not row or row.startswith('#'):
            continue
        parts = [field.strip() for field in row.split('|')]
        if len(parts) != width or not all(parts) or parts[0] in data:
            raise ValueError(f'{path.name} line {n} is ambiguous or incomplete')
        data[parts[0]] = parts[1:]
    return data


def records(path):
    with path.open(encoding='utf-8') as handle:
        return [json.loads(line) for line in handle if line.strip()]


def emit(path, records):
    content = ''.join(json.dumps(r, ensure_ascii=False, sort_keys=True, separators=(',', ':')) + '\n'
                      for r in records)
    path.write_text(content, encoding='utf-8')


def catalog(path):
    names = keyed_rows(FIXTURES / 'supervision_skills.psv', 2)
    raw = read_json(path)
    if list(names) != list(STEPS) or [r['id'] for r in raw] != list(STEPS):
        raise ValueError('Skill IDs or order differ from the runtime')
    result = []
    for card in raw:
        if card['lane'] != 'candidate' or len(card['steps']) != len(STEPS[card['id']]):
            raise ValueError(f"Unexpected Skill variant for {card['id']}")
        clean = {key: card[key] for key in ('id', 'title', 'goal', 'enter', 'skip', 'steps', 'exit',
                                             'repair', 'lane', 'branches', 'state')}
        clean['enter_en'] = names[card['id']][0]
        if 'ret_' in json.dumps(clean):
            raise ValueError('Old source link detected')
        result.append(clean)
    return result


def reference(position, cards):
    if position == '0':
        return []
    number, step = map(int, position.split('.'))
    if number < 1 or step < 1:
        raise ValueError(f'Links use 1-based indices: {position}')
    key = cards[number - 1]['id']
    return [dict(id=key, step=step, move=STEPS[key][step - 1],
                 relation='editorial_reference', automatic_activation=False)]


def render_unit(p, scenes, distribution, cards, card_sha, tags, choice):
    code = p['code']
    area, ref, en = choice
    restricted = code in RESTRICTED
    if (area == 'safeguarding') != restricted or not p['retrieval_eligible']:
        raise ValueError(f'Wrong lane for {code}')
    if not scenes or sum(distribution.values()) != p['reviewed_material_count']:
        raise ValueError(f'Incorrect scenario ownership for {code}')
    if p['human_reviewed'] or p['release'] or p['authorship'] != 'Codex_manual_editorial':
        raise ValueError(f'Unrecognized editorial status {code}')
    zh = p['tags']
    heading = p['title']
    summary = '。'.join([p['cue'], p['coaching_action'], '核对要点：' + p['observable_check'],
                         '界限：' + p['boundary']]) + '。'
    return dict(
        release_unit_id=p['id'], release_unit_type='candidate', member_count=1,
        dedup_family=FAMILY, canonical_knowledge_type=ROLE,
        content={'canonical_label': heading, 'summary': summary},
        dataset_distribution=dict(distribution), knowledge_type_distribution={ROLE: 1},
        language_distribution={'zh': 1},
        evidence_tier_distribution={'editorial_candidate': 1},
        license_constraints_distribution={'development': 1},
        quality={'registry_status': 'candidate', 'authorship': p['authorship'],
                 'human_reviewed': False, 'release': False},
        retrieval_policy={'retrieval_eligible': not restricted, 'embedding_eligible': not restricted,
                          'default_route': 'restricted_review' if restricted else ROUTE},
        supervision=dict(
            schema=UNIT_FORMAT, code=code, area=area, area_zh=AREAS[area], search_en=en,
            audience='psychological_training_supervision', allowed_use=ALLOWED, forbidden_use=FORBIDDEN,
            risk_scope='safeguard' if restricted else 'routine_supervision',
            tags_zh=zh, tags_en=[tags[t][0] for t in zh],
            synonyms={t: [a.strip() for a in tags[t][1].split(',')] for t in zh},
            skill_links=reference(ref, cards), catalog_sha256=card_sha,
            situations=scenes, situations_are_evidence=False,
        ),
    )
def export(editorial, card_input, output, *, update_catalog=False):
    cards = catalog(card_input)
    path = resource_root() / CARD_FILE
    if update_catalog:
        write_json(path, cards)
    if cards != read_json(path):
        raise ValueError('Mismatched shipped Skill catalog. Verify any changes to the cards first.')
    card_sha = identity(cards)
    tags = keyed_rows(FIXTURES / 'supervision_tags.psv', 3)
    choices = keyed_rows(FIXTURES / 'supervision_units.psv', 4)
    principles = records(editorial / 'principles.jsonl')
    reviewed = records(editorial / 'editorial_principles.jsonl')
    if {p['code'] for p in principles} != set(choices) or len(principles) != len(choices):
        raise ValueError('Every eligible principle needs its own description')
    if {t for p in reviewed for t in p['tags']} != set(tags) or len(set(e for e, _ in tags.values())) != len(tags):
        raise ValueError('Each canonical tag needs a distinct English name')
    ledger = records(editorial / 'ledger.jsonl')
    eligible = {r['reading_order']: r for r in ledger if r['decision'] in {'+', '~'}}
    scenes, distribution = defaultdict(list), defaultdict(Counter)
    seen = set()
    for s in read_json(editorial / 'applications.json'):
        sid = s['id']
        entry = eligible.pop(s['origin_review_order'])
        pid = s['principle_id']
        if (s['evidence'] or s['release'] or s['human_reviewed'] or s['type'] != 'editorial_query'
                or s['origin_source_id'] != entry['source_id'] or pid != entry['principle_id']
                or sid in seen or sid != "application_%04d" % s['origin_review_order']):
            raise ValueError(f'Bad provenance or status for {sid}')
        if s['metadata']['risk_scope'] != 'routine_supervision' and pid.removeprefix('principle_').upper() not in RESTRICTED:
            raise ValueError(f'Restricted material in routine lane: {sid}')
        seen.add(sid)
        distribution[pid][entry['dataset']] += 1
        # This corpus stores no raw record pointer, example answer or client outcome.
        scenes[pid].append(dict(id=sid, query=REWORD.get(sid, s['query']),
                                supervisor_prompt=QUESTIONS.get(sid, s['supervisor_prompt']), evidence=False))
    if eligible or not set(REWORD | QUESTIONS) <= seen or set(scenes) != {p['id'] for p in principles}:
        raise ValueError('Material missing or attached to unknown parent')
    units = [render_unit(p, sorted(scenes[p['id']], key=lambda s: s['id']), distribution[p['id']],
                         cards, card_sha, tags, choices[p['code']]) for p in principles]
    routine, restricted = ([u for u in units if u['retrieval_policy']['retrieval_eligible'] == flag]
                           for flag in [True, False])
    output.mkdir(parents=True, exist_ok=True)
    emit(output / 'knowledge.jsonl', routine)
    emit(output / 'restricted-review.jsonl', restricted)
    links = [(l['id'], l['step']) for r in routine for l in r['supervision']['skill_links']]
    indexed = {t for r in routine for t in r['supervision']['tags_zh']}
    active = {t for r in units for t in r['supervision']['tags_zh']}
    emit(output / 'taxonomy.jsonl',
         [dict(zh=t, en=pair[0], aliases=pair[1].split(','), indexed=t in indexed,
               review_only=t in active and t not in indexed) for t, pair in tags.items()])
    counts = dict(input_materials=len(ledger), decisions=dict(Counter(r['decision'] for r in ledger)),
                  principles=len(principles), routine=len(routine), restricted=len(restricted),
                  situations=sum(len(u['supervision']['situations']) for u in routine),
                  restricted_situations=sum(len(u['supervision']['situations']) for u in restricted),
                  tags_all=len(tags), tags_indexed=len(indexed), tags_eligible=len(active),
                  aliases_indexed=len({a for t in indexed for a in tags[t][1].split(',')}),
                  skills=len(cards), steps=sum(map(len, STEPS.values())),
                  linked_skills=len({k for k, _ in links}), linked_steps=len(set(links)), linked_units=len(links),
                  edits=sorted(REWORD | QUESTIONS), restricted_codes=sorted(RESTRICTED))
    inputs = [editorial / f for f in ('principles.jsonl', 'applications.json', 'editorial_principles.jsonl',
                                     'ledger.jsonl')] + [card_input] + list(sorted(FIXTURES.glob('supervision_*.psv')))
    write_json(output / 'export.json', dict(profile=PROFILE, counts=counts, catalog_sha256=card_sha,
                                           inputs={f.name: digest(f) for f in inputs},
                                           outputs={f.name: digest(f) for f in sorted(output.glob('*.jsonl'))}))
    return counts


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--editorial', type=Path, required=True)
    parser.add_argument('--cards', dest='card_input', type=Path, required=True)
    parser.add_argument('--update-catalog', action='store_true')
    parser.add_argument('--output', type=Path, required=True)
    print(json.dumps(export(**vars(parser.parse_args())), indent=2))
