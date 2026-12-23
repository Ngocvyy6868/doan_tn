"""Publish a compact view of the 180 synthetic conversations, without the catalog or raw contexts."""
import hashlib
import json
import math
from pathlib import Path
from statistics import mean

root = Path(__file__).resolve().parents[1]
folder = root / 'results/full180'


def load(name):
    return json.loads((folder / name).read_text(encoding='utf8'))


def main():
    info = load('combined.summary.json')
    audit = load('combined.ragas.recall.json')
    ragas = load('combined.ragas.summary.json')
    measured = [json.loads(line) for line in (folder / 'combined.ragas.jsonl').read_text(encoding='utf8').splitlines()]
    assert ragas['judge_model'] == audit['judge_model'] and ragas['model'] == info['model']
    for metric, average in ragas['metrics'].items():
        values = [r[metric] for r in measured if r.get(metric) is not None]
        assert len(values) == ragas['scored_samples'][metric]
        assert math.isclose(mean(values), average)
    assert math.isclose(mean(ragas['metrics'].values()), ragas['ragas_mean'])
    trace = [json.loads(line) for line in (folder / 'combined.jsonl').read_text(encoding='utf8').splitlines()]
    data = (root / 'data/eval/advisor_eval.jsonl').read_bytes()
    cases = [json.loads(line) for line in data.decode('utf-8-sig').splitlines()]
    assert hashlib.sha256(data).hexdigest() == info['dataset_sha256'] == audit['dataset_sha256']
    assert info['catalog_sha256'] == audit['catalog_sha256']
    assert len(trace) == info['cases'] == len(cases) == len({c['id'] for c in cases}) == 180
    scores = {s['id']: s for s in audit['samples']}
    assert len(scores) == len(audit['samples'])
    for key, value in audit['averages'].items():
        assert all(0 <= s[key] <= 1 for s in scores.values())
        assert math.isclose(value, mean(s[key] for s in scores.values()))
    records = []
    expected = {'lookup': 'lookup', 'complete': 'recommendation', 'vague': 'clarification'}
    for case, row, points in zip(cases, trace, measured, strict=True):
        key = row['id']
        assert points['id'] == key and points['group'] == row['group']
        assert points.get('context_recall') == scores.get(key, {}).get('original')
        assert case['id'] == key and row['user_input'] == '\n'.join(case['messages'])
        assert bool(row['reference'] and row['retrieved_contexts']) == (key in scores)
        assert (key in scores) != (key in audit['excluded'])
        records.append({**{k: row[k] for k in ('id', 'group', 'stage', 'user_input', 'response',
                                              'reference', 'has_compatibility_error')},
                        'correct': row['stage'] == expected[row['group']],
                        'metrics': {name: points.get(name) for name in ragas['metrics']},
                        'excluded': audit['excluded'].get(key), 'scores': scores.get(key)})
    report = {'summary': info, 'judge': audit['judge_model'], 'averages': audit['averages'], 'ragas': ragas,
              'turns': sum(len(c['messages']) for c in cases), 'records': records}
    (folder / 'report.json').write_text(json.dumps(report, ensure_ascii=False, allow_nan=False, indent=2)
                                        + '\n', encoding='utf8')
    print(len(records), 'cases,', len(scores), 'scored,', sum(r['correct'] for r in records), 'correct routes')


if __name__ == '__main__':
    main()
