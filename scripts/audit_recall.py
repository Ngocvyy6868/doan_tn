"""Replay Context Recall without changing historical traces or reading generated answers."""
import argparse
import hashlib
import json
import math
from pathlib import Path
import re
import statistics
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src' / 'backend'))
from core.advisor.evidence import build_evidence, evidence_contexts
from ragas_judge import run


def read_rows(path):
    return [json.loads(line) for line in path.read_text(encoding='utf-8-sig').splitlines() if line.strip()]


def reference_for(case, catalog):
    original = case['reference']
    if case['group'] != 'lookup' or not re.search(r'còn [0-9]+ sản phẩm', original):
        return original
    sku, = case['relevant_product_ids']
    item = catalog[sku]
    if item['name'] not in original or f"{item['price']:,}".replace(',', '.') not in original:
        raise ValueError(f'{sku}: review changed product name or price')
    updated, count = re.subn(r'còn [0-9]+ sản phẩm', f"còn {item['stock']} sản phẩm", original)
    if count != 1:
        raise ValueError(f'{sku}: review stock label')
    return updated


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('trace', type=Path)
    parser.add_argument('dataset', type=Path)
    parser.add_argument('catalog', type=Path)
    parser.add_argument('--base-url', default='http://localhost:11434/v1')
    parser.add_argument('--judge', help='Run Context Recall directly without a prior four-metric report.')
    parser.add_argument('--retry-json', action='store_true', help='Request valid JSON for unscored cases only.')
    args = parser.parse_args()
    info = json.loads(args.trace.with_suffix('.summary.json').read_text(encoding='utf8'))
    if hashlib.sha256(args.dataset.read_bytes()).hexdigest() != info['dataset_sha256']:
        raise ValueError('Dataset hash mismatch')
    cases = {row['id']: row for row in read_rows(args.dataset)}
    catalog = json.loads(args.catalog.read_text(encoding='utf8'))
    previous = {} if args.judge else {r['id']: r for r in read_rows(args.trace.with_suffix('.ragas.jsonl'))}
    judge = args.judge or json.loads(args.trace.with_suffix('.ragas.summary.json').read_text(encoding='utf8'))['judge_model']
    if judge == info['model']:
        raise ValueError('Judge must differ from chatbot')
    catalog_hash = hashlib.sha256('\n'.join(k + '\t' + json.dumps(v, ensure_ascii=False, sort_keys=True)
                                          for k, v in catalog.items()).encode()).hexdigest()
    if args.judge and catalog_hash != info['catalog_sha256']:
        raise ValueError('Catalog hash mismatch')
    excluded = {}
    samples, records, seen = [], [], {}
    for row in read_rows(args.trace):
        key = row['id']
        case = cases[key]
        original = case['reference']
        if original != row['reference'] or row['user_input'] != '\n'.join(case['messages']):
            raise ValueError(f'{key}: trace does not match dataset')
        if not original:
            excluded[key] = 'no_reference'
            continue
        ref = reference_for(case, catalog)
        raw = row['retrieved_contexts']
        if not raw:
            excluded[key] = 'no_retrieved_context'
            continue
        result = row['result']
        selected = evidence_contexts(result, raw)
        build = build_evidence(result)
        names = {json.loads(text)['name'] for text in raw}
        record = {'id': key, 'group': case['group'],
                  'reference': ref, 'missing_products': [p['name'] for p in result['products'] if p['name'] not in names]}
        records.append(record)
        variants = {'original': (raw, original), 'catalog': (raw, ref), 'products': (selected, ref),
                    'full': ([build, *selected] if build else selected, ref),
                    'full_original': ([build, *selected] if build else selected, original)}
        for variant, (contexts, reference) in variants.items():
            if key in previous and contexts == raw and reference == original:
                record[variant] = previous[key]['context_recall']
                continue
            signature = (key, reference, tuple(contexts))
            if signature not in seen:
                seen[signature] = key + '/' + variant
                samples.append({'id': seen[signature], 'user_input': row['user_input'],
                                'retrieved_contexts': contexts, 'reference': reference})
            record[variant] = seen[signature]

    from langchain_openai import ChatOpenAI
    from ragas.llms import LangchainLLMWrapper
    from ragas.metrics import LLMContextRecall
    from ragas.run_config import RunConfig
    kwargs = {'model_kwargs': {'response_format': {'type': 'json_object'}}} if args.retry_json else {}
    llm = LangchainLLMWrapper(ChatOpenAI(model=judge, base_url=args.base_url, api_key='local',
                                         temperature=0, timeout=1200, max_retries=2, **kwargs))
    if len(records) + len(excluded) != len(cases) or not records:
        raise ValueError('Incomplete trace or no eligible samples')
    cache = args.trace.with_suffix('.recall.progress.jsonl')
    def signature(sample):
        return hashlib.sha256(json.dumps([judge, sample], sort_keys=True).encode()).hexdigest()
    saved = {r['hash']: r['score'] for r in read_rows(cache)} if cache.exists() else {}
    scores = {s['id']: saved[signature(s)] for s in samples if signature(s) in saved}
    config = RunConfig(timeout=1200, max_workers=2, max_retries=3)
    for attempt in range(2):
        pending = [s for s in samples if s['id'] not in scores]
        for start in range(0, len(pending), 4):
            batch = pending[start:start+4]
            result = run(batch, [LLMContextRecall()], llm, None, config)
            with cache.open('a', encoding='utf8') as handle:
                for sample, item in zip(batch, result):
                    value = item['context_recall']
                    if math.isfinite(value):
                        scores[item['id']] = value
                        handle.write(json.dumps({'id': item['id'], 'hash': signature(sample), 'score': value,
                                                 'json_mode': args.retry_json}) + '\n')
            print(f'{len(scores)}/{len(samples)} scores saved', flush=True)
    missing = [s['id'] for s in samples if s['id'] not in scores]
    if missing:
        raise ValueError(f'Missing scores: {missing}. Retry with --retry-json.')
    for record in records:
        for field in variants:
            record[field] = scores.get(record[field], record[field])
    fields = list(variants)
    if not all(math.isfinite(row[field]) for row in records for field in fields):
        raise ValueError('Missing score. Review the judge log.')
    report = {'judge_model': judge, 'dataset_sha256': info['dataset_sha256'],
              'original_catalog_sha256': info['catalog_sha256'],
              'catalog_sha256': catalog_hash, 'excluded': excluded, 'cases': len(cases),
              'json_retries': [r['id'] for r in read_rows(cache) if r.get('json_mode')],
              'averages': {field: statistics.mean(r[field] for r in records) for field in fields},
              'samples': records}
    args.trace.with_suffix('.ragas.recall.json').write_text(
        json.dumps(report, ensure_ascii=False, indent=2, allow_nan=False) + '\n', encoding='utf8')
    print(report['averages'])


if __name__ == '__main__':
    main()
