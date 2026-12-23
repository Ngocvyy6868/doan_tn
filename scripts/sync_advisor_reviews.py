"""Export approved Admin labels from the running advisor PostgreSQL backend."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import tempfile

from review_advisor_eval import read_rows

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / 'data/eval/advisor_standardized.jsonl'
OUTPUT = SOURCE.with_name('advisor_reviewed.jsonl')
QUERY = """
import json
from core.models import AdvisorReview
rows = AdvisorReview.objects.values('case_id','reference','product_ids','revision')
print(json.dumps(list(rows)))
"""


def merge_reviews(rows, reviews):
    by_id = {r['case_id']: r for r in reviews}
    if len(by_id) != len(reviews):
        raise ValueError('Duplicate review IDs')
    missing = [k for k in rows if not by_id.get(k, {}).get('reference', '').strip()]
    if missing:
        raise ValueError('Missing approval: ' + ', '.join(missing))
    result = []
    for key, row in rows.items():
        review = by_id[key]
        ids = review['product_ids']
        if (not isinstance(ids, list) or any(not isinstance(i, str) or not i for i in ids)
                or len(ids) != len(set(ids))):
            raise ValueError(f'Invalid product IDs: {key}')
        result.append(dict(row, reference=review['reference'].strip(), relevant_product_ids=ids,
                           label_status='reviewed', review_revision=review['revision']))
    return result


def approved_rows(manage=None):
    rows = read_rows(SOURCE)
    labels = json.loads((ROOT / 'results/pilot7/report.json').read_text(encoding='utf8'))['labels']
    if len(rows) != 180 or {k:r['messages'] for k,r in rows.items()} != {r['id']:r['messages'] for r in labels}:
        raise ValueError('Admin questions differ from the evaluation dataset')
    command = manage or ['docker','compose','-f',str(ROOT / 'docker-compose.advisor.yml'),
                         'exec','-T','backend','python','manage.py']
    data = subprocess.check_output([*command, 'shell', '-v', '0', '-c', QUERY])
    return merge_reviews(rows, json.loads(data))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, default=OUTPUT)
    path = parser.parse_args().output
    if path.resolve() == SOURCE.resolve():
        parser.error('Keep the original benchmark unchanged')
    rows = approved_rows()
    data = ''.join(json.dumps(r, ensure_ascii=False)+'\n' for r in rows).encode()
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as tmp:
        tmp.write(data)
    try:
        Path(tmp.name).replace(path)
    finally:
        Path(tmp.name).unlink(missing_ok=True)
    print(f'{len(rows)} reviewed -> {path}  SHA256 {hashlib.sha256(data).hexdigest()}')


if __name__ == '__main__':
    main()
