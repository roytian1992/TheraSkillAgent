"""Mathematical and file-contract tests. No human scores or study material."""
from __future__ import annotations

import csv
import hashlib
from pathlib import Path

import pytest

from benchmarks.retrieval.run import Case, paired, summarize
from benchmarks import report, review_pool as audit, runtime_check as runtime
from theraskill_agent.indexing.common import identity, read_json, write_json


def demo_row(case, rank, method, *, expected='u', gate=''):
    return dict(method=method, group=case.split('.')[0], case=case, expected=expected, expected_gate=gate,
                rank=rank, rr=1 / rank if rank else 0, ndcg=0., valid_top=rank == 1, abstained=not rank,
                foils=['v'], reason=gate, foil_top=False, foil_first=False)


def test_group_resampling_and_denominators():
    a = [demo_row(f'{x}.{lang}', 2, 'a') for x in (1, 2) for lang in ('zh', 'en')]
    b = [demo_row(f'{x}.{lang}', 1, 'b') for x in (1, 2) for lang in ('zh', 'en')]
    check = paired(a + b, 'a', 'b')
    assert (check['n'], check['groups']) == (4, 2)
    assert check['hit@1'] == dict(delta=1, interval95=[1, 1])
    assert check['mrr10']['delta'] == .5
    with pytest.raises(ValueError, match='Unpaired'):
        paired(a + b[:-1], 'a', 'b')
    info = summarize([*a, demo_row('3.zh', 0, 'a'),
                      demo_row('reject.en', 0, 'a', expected='', gate='outside_routine_scope')])
    assert info['n'] == 5 and info['hits'][5] == 4 and info['coverage'] == .8
    assert info['negative']['outside_routine_scope'] == dict(n=1, empty=1, correct_gate=1)


def test_compressed_trace_is_verified(tmp_path):
    import gzip
    raw = b'{"id": "x"}\n'
    expected = hashlib.sha256(raw).hexdigest()
    case = tmp_path / 'rows.jsonl'
    Path(str(case) + '.gz').write_bytes(gzip.compress(raw, mtime=0))
    assert report.trace(case, expected) == [{'id': 'x'}]
    case.write_bytes(b'{}')
    with pytest.raises(ValueError, match='checksum'):
        report.trace(case, expected)
    assert report.sheet_value('  +0') == "'  +0"


def test_runtime_consistency_flags_changes():
    previous = {('x', 'served'): {'expected': 'A', 'top': ['A', 'B']}}
    rows = [dict(case='x', method='served', top=['B', 'A']),
            dict(case='x', method='served_context', top=[], reason='context_mismatch')]
    changed, = runtime.audit(rows, previous)
    assert changed['changed_top1'] and not changed['changed_hit5']
    with pytest.raises(ValueError, match='missing'):
        runtime.audit(rows[:-1], previous)
    with pytest.raises(ValueError, match='changed ranking'):
        runtime.audit([rows[0], {**rows[1], 'top': ['A']}], previous)


def toy_packet(tmp_path):
    questions = [Case(f'X.{l}', l, 'one' if l == 'en' else '一', 'X', area='demo', group='X')
                 for l in ('en', 'zh')]
    labels = {k: dict(canonical_label=k, retrieval_text=k + '\ntext') for k in ('X', 'Y')}
    mapping = {m: {c.name: dict(top=['X', 'Y'] if m == 'body' else ['Y']) for c in questions}
               for m in audit.METHODS}
    selected = audit.draw({c.name: c for c in questions}, 1, 11)
    assert selected == questions
    queries, forms = audit.materialize(selected, mapping, labels, 42)
    payload = dict(info=dict(schema=audit.VERSION), forms=forms, queries=queries)
    write_json(tmp_path / 'coordinator.json', dict(payload=payload, sha256=identity(payload)))
    assert len(forms['A']) == 4 and not forms['A'].keys() & forms['B'].keys()
    return forms


def test_masked_tasks_refuse_incomplete_or_changed_items(tmp_path):
    forms = toy_packet(tmp_path)
    values = [r['record'] for r in forms['A'].values()]
    assert all(set(r) == set(audit.FIELDS) and r['grade'] == r['comment'] == '' for r in values)
    rows = [dict(v, grade='1') for v in values]
    for j, (tasks, error) in enumerate([
            (values, 'explicit grade'), (rows[1:], 'Incomplete sheet'), (rows + rows[:1], 'Repeated task'),
            ([{**rows[0], 'item': 'B'}], 'Unexpected task'), ([{**rows[0], 'title': 'new'}], 'changed')]):
        path = tmp_path / f'{j}.csv'
        report.csv_report(path, tasks, audit.FIELDS)
        with pytest.raises(ValueError, match=error):
            audit.read_sheet(path, forms['A'])
    assert audit.agreement({'x': 1}, {'x': 1})['quadratic_kappa'] is None
    assert audit.agreement({'x': 0, 'y': 2}, {'x': 2, 'y': 0})['quadratic_kappa'] == -1


def test_disagreement_needs_resolution_before_scoring(tmp_path):
    forms = toy_packet(tmp_path)
    for author in ('A', 'B'):
        rows = []
        for v in forms[author].values():
            grade = 2 if v['link'].endswith('/X') else 0
            if author == 'B' and v['link'] == 'X.en/Y':
                grade = 1
            rows.append({**v["record"], "grade": grade})
        report.csv_report(tmp_path / f'{author}.csv', rows, audit.FIELDS)
    args = (tmp_path, tmp_path / 'A.csv', tmp_path / 'B.csv')
    audit.resolve(*args, tmp_path / 'pending')
    assert not (tmp_path / 'pending/metrics.json').exists()
    with (tmp_path / 'pending/adjudicate.csv').open(encoding='utf-8-sig') as f:
        task, = list(csv.DictReader(f))
    assert task['grade'] == '' and task['title'] == 'Y'
    verdict = tmp_path / 'verdict.csv'
    report.csv_report(verdict, [{**task, 'grade': 0}], audit.FIELDS)
    audit.resolve(*args, tmp_path / 'done', decisions=verdict)
    res = read_json(tmp_path / 'done/metrics.json')
    assert res['before_adjudication']['exact'] == .75
    assert res['measures']['body']['usable_first'] == res['measures']['body']['pooled_ndcg3'] == 1.
    assert res['measures']['reranked']['usable_top3'] == 0.
    assert res['pooled_grades'] == 4 and res['disagreements'] == 1


def test_unknown_or_empty_run_cannot_look_good():
    q = {'q': dict(methods={m: [] for m in audit.METHODS})}
    result = audit.pooled_metrics(q, {})
    assert result['body']['pooled_ndcg3'] == 0. and result['body']['nonempty'] == 0.
    q['q']['methods']['body'].append('Z')
    with pytest.raises(KeyError):
        audit.pooled_metrics(q, {})
