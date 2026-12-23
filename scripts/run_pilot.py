"""Run with manage.py shell inside the evaluation container."""
from django.core.management import call_command
from pathlib import Path
import json

source = Path('/dataset/advisor_pilot.jsonl')
ids = [json.loads(line)['id'] for line in source.read_text().splitlines()]
if len(ids) != 7 or len(set(ids)) != 7:
    raise ValueError('Expected seven distinct cases')
variants = [
    ['--semantic-only','--no-hyde','--no-reranker','--no-metadata'],
    ['--no-hyde','--no-reranker','--no-metadata'],
    ['--no-reranker','--no-metadata'],
    ['--no-hyde','--no-metadata'],
    ['--no-metadata'],
    [],
]
for n, flags in enumerate(variants,1):
    print('TN',n,flags,flush=True)
    call_command('evaluate_advisor',str(source),'--output',f'/results/pilot7/tn{n}.jsonl','--hyde-mode','combined',*flags)
