"""Paired offline comparison on frozen retrieval traces. No new model calls."""
import json
import sys
from pathlib import Path
from pilot_report import evaluate, load, read_rows, ROOT, DATA

sys.path.insert(0, str(ROOT/'src/backend'))
from core.advisor.build_rank import rerank_parts


def main():
    results = ROOT/'results'
    catalog = load(results/'approved180-catalog.json')
    cases = read_rows(DATA/'advisor_reviewed.jsonl')
    focus = load(DATA/'relevance18.json')
    rows = read_rows(results/'full180/combined.jsonl')
    groups = {'focus': focus, 'other_builds': [k for k in cases if k.startswith('complete-') and k not in focus],
              'all_labeled': [k for k,r in cases.items() if r['relevant_product_ids']]}
    def measure():
        output = {}
        for name, keys in groups.items():
            report = evaluate(rows, {k:cases[k] for k in keys}, catalog)
            output[name] = dict(count=report['count'], **report['ir'])
        return output
    before = measure()
    changed = 0
    for row in rows.values():
        if row['stage'] != 'recommendation':
            continue
        result = row['result']
        for group in result.get('retrieval', {}).get('groups', []):
            if group.get('reranker'):
                ids = group['retrieved_ids']
                new = rerank_parts(ids, catalog, result['requirements'])
                changed += new != ids
                group['retrieved_ids'] = new
    report = dict(mode='offline_rerank_only', changed_groups=changed, before=before, after=measure())
    for name in groups:
        print(name, [(k,round(before[name][k],4),round(report['after'][name][k],4))
                     for k in ('P@5','R@5','MRR','NDCG@5')])
    (results/'rerank18.json').write_text(json.dumps(report,indent=2)+'\n',encoding='utf8')


if __name__ == '__main__':
    main()
