"""Recompute binary IR metrics without calling the chatbot or the judge."""
import hashlib
import json
from math import log2
from pathlib import Path
from statistics import mean
from collections import Counter, defaultdict
from review_advisor_eval import read_rows

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT/'data/eval'
OUT = ROOT/'results/pilot7'


def load(path):
    return json.loads(path.read_text(encoding='utf8'))


def metrics(ranking, gold):
    gold = set(gold)
    if not gold:
        return {}
    ranks = [i for i,key in enumerate(dict.fromkeys(ranking),1) if key in gold]
    scores = {'MRR': 1/ranks[0] if ranks else 0}
    for k in (1,3,5,10):
        hits = [i for i in ranks if i <= k]
        scores[f'P@{k}'] = len(hits)/k
        scores[f'R@{k}'] = len(hits)/len(gold)
        scores[f'NDCG@{k}'] = (sum(1/log2(i+1) for i in hits) /
                                sum(1/log2(i+1) for i in range(1,min(k,len(gold))+1)))
    return scores


def average(rows):
    return {k:mean(r[k] for r in rows if k in r) for k in sorted({k for row in rows for k in row})}


def evaluate(rows, cases, catalog):
    detail, by_cat = [], defaultdict(list)
    for key, case in cases.items():
        row = rows[key]
        if row['user_input'] != '\n'.join(case['messages']):
            raise ValueError(key)
        gold = defaultdict(set)
        for pid in case['relevant_product_ids']:
            gold[catalog[pid]['cat']].add(pid)
        expected = {'complete':'recommendation','lookup':'lookup','vague':'clarification'}[case['group']]
        groups = row['result'].get('retrieval',{}).get('groups',[])
        ranking = list(dict.fromkeys(p for g in groups for p in g.get('retrieved_ids',[])))
        scores, evidence = [], []
        for cat, ids in gold.items():
            # Do not remove off-category false positives from a lookup list.
            order = ranking if expected == 'lookup' else [p for p in ranking if catalog[p]['cat']==cat]
            m = metrics(order if expected == row['stage'] else [], ids)
            evidence.append(dict(category=cat, relevant=len(ids), candidates=[
                dict(id=pid,hit=pid in ids) for pid in order[:10]]))
            by_cat[cat].append(m)
            scores.append(m)
        detail.append(dict(id=key, expected=expected, stage=row['stage'], gold=case['intent'],
                           predicted=row['result'].get('intent'), answer=row['response'],
                           ir=average(scores), evidence=evidence, errors=[
                               name for name, failed in [('Sai luồng',expected!=row['stage']),
                               ('Sai ý định',row['result'].get('intent',case['intent'])!=case['intent']),
                               ('Lỗi tương thích',row['has_compatibility_error']),
                               ('Vượt ngân sách',row['budget_not_exceeded'] is False),
                               ('Không trúng top 5',scores and not any(m['P@5'] for m in scores))]
                               if failed]))
    result = dict(detail=detail, ir=average([d['ir'] for d in detail]),
                  count=sum(bool(d['ir']) for d in detail),
                  categories=[dict(cat=k,n=len(v),**average(v)) for k,v in sorted(by_cat.items())])
    for prefix,a,b in [('route','expected','stage'),('intent','gold','predicted')]:
        if not all(d[b] for d in detail):
            continue
        matrix = Counter((d[a],d[b]) for d in detail)
        labels = sorted({v for pair in matrix for v in pair})
        result[prefix] = dict(correct=sum(matrix[k,k] for k in labels),
                              f1=mean(2*matrix[k,k]/sum((d[a]==k)+(d[b]==k) for d in detail) for k in labels),
                              matrix=[dict(label=k,**{v:matrix[k,v] for v in labels}) for k in labels])
    return result


def main():
    catalog = load(DATA/'catalog_snapshot.json')
    labels = read_rows(DATA/'advisor_standardized.jsonl')
    cases = read_rows(DATA/'advisor_pilot.jsonl')
    audit = load(DATA/'normalization.json')
    digest = hashlib.sha256((DATA/'advisor_pilot.jsonl').read_bytes()).hexdigest()
    runs = []
    for i in range(7):
        name = f'tn{i}' if i else 'combined'
        path = OUT if i else ROOT/'results/full180'
        rows = read_rows(path/f'{name}.jsonl')
        info = load(path/f'{name}.summary.json')
        if i and (len(cases)!=7 or any(cases[k]!=labels[k] or rows[k]['reference']!=cases[k]['reference'] for k in cases)):
            raise ValueError('Sample or reference mismatch')
        if info['catalog_sha256'] != audit['catalog_sha256'] or (i and
                (info['dataset_sha256'] != digest or rows.keys()!=cases.keys())):
            raise ValueError(name)
        run = evaluate(rows,cases,catalog)
        run.update(name=name.upper() if i else 'Cũ · cùng 7 câu', config=info if i else {})
        runs.append(run)
        print(name,run['route']['correct'],run['count'],round(run['ir']['P@5'],4),round(run['ir']['R@5'],4))
    judge = OUT/'tn6.ragas.summary.json'
    report = dict(audit=audit, runs=runs, labels=list(labels.values()),
                  products={k:p['name'] for k,p in catalog.items()},
                  ragas=load(judge) if judge.exists() else None,
                  scored=read_rows(OUT/'tn6.ragas.jsonl') if judge.exists() else {})
    (OUT/'report.json').write_text(json.dumps(report,ensure_ascii=False,allow_nan=False),encoding='utf8')


if __name__ == '__main__':
    main()
