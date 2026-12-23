"""Run the TN1–TN4 matrix on one dataset and catalog, with optional RAGAS judging."""
import argparse
from collections import Counter
import json
from pathlib import Path
import subprocess
import sys

from review_advisor_eval import read_rows, write_rows


BASELINE = 'tn1-qwen4b'
RETRIEVAL_MODES = {
    'nohyde': ['--no-hyde'],
    'hyde-only': ['--hyde-mode', 'only'],
    'combined': ['--hyde-mode', 'combined'],
}
EMBEDDINGS = {
    'minilm': 'sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2',
    'bgem3': 'BAAI/bge-m3',
}


def run_matrix(model4, model8):
    matrix = {
        BASELINE: ['--model', model4, '--hyde-mode', 'combined'],
        'tn1-qwen8b': ['--model', model8, '--hyde-mode', 'combined'],
    }
    for mode, flags in RETRIEVAL_MODES.items():
        for rerank in (True, False):
            if mode == 'combined' and rerank:
                continue
            suffix = '' if rerank else '-norerank'
            matrix[f'tn2-{mode}{suffix}'] = ['--model', model4, *flags, *([] if rerank else ['--no-reranker'])]
    for name, model in EMBEDDINGS.items():
        matrix[f'tn3-{name}'] = ['--model', model4, '--hyde-mode', 'combined', '--embedding-model', model]
    matrix['tn4-llm'] = ['--model', model4, '--hyde-mode', 'combined', '--selector', 'llm']
    return matrix


def read_json(path):
    return json.loads(path.read_text(encoding='utf-8'))


def judge_runs(args, runs):
    judge = str(Path(__file__).with_name('ragas_judge.py'))
    for name, result in runs.items():
        trace = args.output / f'{name}.jsonl'
        subprocess.run([args.judge_python, judge, str(trace), '--model', args.judge_model,
                        '--base-url', args.judge_url], check=True)
        result['ragas'] = read_json(trace.with_suffix('.ragas.summary.json'))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('dataset', type=Path, help='JSONL hoặc db để lấy 180 nhãn đã duyệt từ Admin.')
    parser.add_argument('output', type=Path, help='Thư mục kết quả mới.')
    parser.add_argument('--manage', type=Path, default=Path('src/backend/manage.py'))
    parser.add_argument('--model4', default='techzone-qwen3-4b')
    parser.add_argument('--model8', default='qwen3:8b')
    parser.add_argument('--pilot', action='store_true', help='Cho phép dùng nhãn nháp, kết quả đánh dấu chạy thử.')
    parser.add_argument('--limit-per-group', type=int, help='Chạy thử tối đa N mẫu từng nhóm.')
    parser.add_argument('--judge-python', help='Python của môi trường RAGAS.')
    parser.add_argument('--judge-model', default='qwen3:14b')
    parser.add_argument('--judge-url', default='http://localhost:11434/v1')
    parser.add_argument('--judge-only', action='store_true', help='Chấm các trace đã có với --judge-python.')
    parser.add_argument('--plan', action='store_true', help='In ma trận, không gọi DB hoặc model.')
    args = parser.parse_args()
    matrix = run_matrix(args.model4, args.model8)
    if args.plan:
        print(json.dumps(matrix, ensure_ascii=False, indent=2))
        return
    if args.limit_per_group is not None and (not args.pilot or args.limit_per_group < 1):
        parser.error('--limit-per-group cần --pilot và số mẫu dương.')
    if args.judge_only and not args.judge_python:
        parser.error('--judge-only cần --judge-python.')
    if args.model4 == args.model8 or args.judge_python and args.judge_model in (args.model4, args.model8):
        parser.error('Chọn hai model tư vấn khác nhau và một model giám khảo riêng.')

    try:
        output = args.output / 'experiments.summary.json'
        if args.judge_only:
            report = read_json(output)
            if args.judge_model in {run['business']['model'] for run in report['runs'].values()}:
                raise ValueError('Mô hình giám khảo trùng mô hình tư vấn trong kết quả.')
            judge_runs(args, report['runs'])
            output.write_text(json.dumps(report, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
            print(f'Kết quả: {output}')
            return

        if args.dataset == Path('db'):
            from sync_advisor_reviews import approved_rows
            rows = approved_rows([sys.executable, str(args.manage)])
        else:
            rows = list(read_rows(args.dataset).values())
        if not args.pilot and any(row.get('label_status') != 'reviewed' for row in rows):
            raise ValueError('Bộ nhãn chưa được duyệt. Dùng --pilot cho lần chạy thử.')
        args.output.mkdir(parents=True, exist_ok=False)
        dataset = args.output / 'dataset.jsonl'
        counts = Counter()
        selected = []
        for row in rows:
            group = row['group']
            if args.limit_per_group is None or counts[group] < args.limit_per_group:
                selected.append(row)
                counts[group] += 1
        write_rows(dataset, selected)

        command = [sys.executable, str(args.manage), 'evaluate_advisor', str(dataset)]
        audit_file = args.output / 'catalog-audit.json'
        subprocess.run([*command, '--audit-labels', '--output', str(audit_file)], check=True)
        audit = read_json(audit_file)
        if not audit['catalog_size'] or not args.pilot and audit['unavailable_reference_ids']:
            raise ValueError(f'Catalog chưa đủ điều kiện chạy. Xem {audit_file}.')
        provenance = {key: audit[key] for key in ('dataset_sha256', 'catalog_sha256')}
        runs = {}
        for name, flags in matrix.items():
            print(f'Đang chạy {name}', flush=True)
            trace = args.output / f'{name}.jsonl'
            subprocess.run([*command, '--output', str(trace), *flags], check=True)
            result = read_json(trace.with_suffix('.summary.json'))
            if result['cases'] != len(selected) or any(result[key] != value for key, value in provenance.items()):
                raise ValueError(f'Dataset hoặc catalog đã đổi trong khi chạy {name}.')
            runs[name] = {'business': result}

        if args.judge_python:
            judge_runs(args, runs)

        report = {
            'mode': 'pilot' if args.pilot else 'reviewed',
            **provenance,
            'cases_by_group': dict(counts),
            'comparisons': {
                'TN1': [BASELINE, 'tn1-qwen8b'],
                'TN2': [BASELINE, *(name for name in matrix if name.startswith('tn2-'))],
                'TN3': ['tn3-minilm', 'tn3-bgem3'],
                'TN4': [BASELINE, 'tn4-llm'],
            },
            'runs': runs,
        }
        output.write_text(json.dumps(report, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
        print(f'Kết quả: {output}')
    except (OSError, TypeError, ValueError, KeyError, subprocess.CalledProcessError) as exc:
        parser.exit(1, f'{exc}\n')


if __name__ == '__main__':
    main()
