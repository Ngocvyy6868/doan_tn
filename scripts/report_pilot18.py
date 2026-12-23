"""Compare the 18 repaired cases against the original runs, using identical SKU labels."""
import hashlib
import json
from pilot_report import ROOT, DATA, read_rows, load, evaluate
from ragas_judge import build_samples, mean, GENERATION_METRICS, RETRIEVAL_METRICS

OUT = ROOT / 'results/pilot18'
def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def write_summary(data):
    before, after = data['before'], data['after']
    lines = ['# Kiểm thử 18 câu tư vấn PC', '',
             '## Kết quả truy xuất', '',
             'So sánh cùng 18 mã trong lần chạy 180 hội thoại và lần chạy mới. '
             'Cả hai dùng cùng bộ nhãn sản phẩm đã bổ sung. Đây là mẫu chọn theo lỗi, '
             'chưa đại diện cho toàn bộ lưu lượng khách hàng.', '',
             '| Chỉ số | Trước | Sau | Chênh lệch |','|---|---:|---:|---:|']
    for metric in ['MRR']+[f'{m}@{k}' for k in (1,3,5,10) for m in ('P','R','NDCG')]:
        a,b = before['ir'][metric],after['ir'][metric]
        lines.append(f'| {metric} | {a:.4f} | {b:.4f} | {b-a:+.4f} |')
    lines += ['', 'Điểm được lấy trung bình theo nhóm linh kiện có nhãn rồi theo câu. '
              'Câu sai luồng nhận 0. Precision@K chia cho K kể cả khi số ứng viên ít hơn K. '
              'MRR dùng toàn bộ danh sách.', '', '## Chất lượng tư vấn', '']
    for key,title in [('routed','Đúng luồng'),('exact','Khớp đủ yêu cầu'),('budget','Không vượt ngân sách'),
                      ('stock','Có hàng'),('compatible_errors','Có lỗi tương thích'),('unknown','Còn thông số chưa xác minh')]:
        lines.append(f'- {title} từ {before[key]}/18 đến {after[key]}/18.')
    judge = data['judge']
    if judge:
        lines += ['', '## RAGAS', '', f"Giám khảo `{judge['judge_model']}`.", '']
        if judge.get('partial'):
            lines += ['Kết quả tạm thời. Mỗi chỉ số chỉ tính trên các câu đã có điểm.', '']
        for metric,value in judge['metrics'].items():
            score = f'{value:.4f}' if value is not None else 'chưa có điểm'
            lines.append(f"- {metric} · {score} ({judge['scored_samples'][metric]}/18).")
        lines.extend(['','Điểm theo loại đáp án được tách riêng để phát hiện sai lệch nhãn. '
                      'Hai nhóm có câu hỏi khác nhau nên không dùng chênh lệch để kết luận nhân quả.','',
                      '| Loại đáp án | Số câu | Context Precision | Context Recall |',
                      '|---|---:|---:|---:|'])
        for group in data['reference_groups']:
            fields = [group[m] for m in ('llm_context_precision_with_reference','context_recall')]
            lines.append('| '+group['name']+' | '+str(group['count'])+' | '+
                         ' | '.join('—' if v is None else f'{v:.4f}' for v in fields)+' |')
        lines += ['', '## Đối chiếu với mã sản phẩm', '',
                  'P@5 dùng nhãn SKU. Context Precision dùng phán đoán của mô hình trên văn bản '
                  'từng sản phẩm và đáp án tham chiếu. Mã thay thế có thể phù hợp nhu cầu nhưng không có trong đáp án.',
                  '', '| Mã câu | Mã khớp trong 5 kết quả đầu mỗi nhóm | Context Precision |',
                  '|---|---:|---:|']
        for row in data['detail']:
            cp = row['ragas'].get('llm_context_precision_with_reference')
            value = '—' if cp is None else f'{cp:.4f}'
            lines.append(f"| {row['id']} | {len(row['matches'])} | {value} |")
    lines += ['', '## Các trường hợp cần xem lại', '',
              'Điểm Context Precision và Context Recall phụ thuộc vào đáp án tham chiếu. '
              'Không dùng câu hỏi lại làm chuẩn cho một cấu hình hoàn chỉnh.', '']
    for r in data['detail']:
        issues = list(r['errors'])
        if r['needs_review']:
            issues.append('Đáp án tham chiếu hỏi lại')
        if r['mismatches']:
            issues.extend(r['mismatches'])
        if issues:
            lines.append('- '+r['id']+' · '+', '.join(issues))
    lines += ['', '## Dữ liệu đối chiếu', '',
              'Mỗi mã chỉ tính một lần. Các lần chạy lại thay thế toàn bộ nhóm bị ảnh hưởng, '
              'không chọn câu trả lời theo điểm số. HyDE kết hợp và reranker đều bật.', '',
              f"- Mô hình `{data['model']}`", f"- SHA-256 dữ liệu `{data['dataset_sha256']}`",
              f"- SHA-256 danh mục `{data['catalog_sha256']}`", f"- SHA-256 phản hồi `{data['trace_sha256']}`"]
    (OUT/'summary.md').write_text('\n'.join(lines)+'\n',encoding='utf8')


def assemble():
    cases = read_rows(OUT/'dataset.jsonl')
    source = read_rows(DATA/'advisor_reviewed.jsonl')
    if set(cases) != set(load(DATA/'relevance18.json')) or any(source[k] != r for k,r in cases.items()):
        raise ValueError('Reviewed dataset changed')
    audit = load(ROOT/'results/approved180-audit.json')
    if digest(DATA/'advisor_reviewed.jsonl') != audit['dataset_sha256']:
        raise ValueError('Re-audit the reviewed dataset')
    current = {}
    for name, dataset in [('combined','dataset'),('peripherals-trace','peripherals'),
                          ('creative-trace','creative'),('ai-trace','ai')]:
        summary = load(OUT/f'{name}.summary.json')
        inputs = OUT/f'{dataset}.jsonl'
        trace = read_rows(OUT/f'{name}.jsonl')
        inputs_by_id = read_rows(inputs)
        if (summary['dataset_sha256'] != digest(inputs) or summary['catalog_sha256'] != audit['catalog_sha256']
                or set(trace) != set(inputs_by_id) or any(cases[k] != r for k,r in inputs_by_id.items())):
            raise ValueError(f'Input mismatch in {name}')
        for k,r in trace.items():
            if r['reference'] != cases[k]['reference'] or not r['reranker'] or r['hyde'] != 'combined':
                raise ValueError(k)
        current.update(trace)
    path = OUT/'final.jsonl'
    path.write_bytes(''.join(json.dumps(r,ensure_ascii=False)+'\n' for r in current.values()).encode())
    return cases,current,path,summary


def read_judge(path, cases, embedding):
    """Only show scores recorded against this exact trace and judge configuration."""
    scorefile = OUT/'final.ragas.summary.json'
    progress = OUT/'final.ragas.progress.jsonl'
    if not progress.exists() and not scorefile.exists():
        return None, {}
    model = 'tz-ragas-direct:8b'
    fingerprint = hashlib.sha256(path.read_bytes()+json.dumps(
        [model,embedding,'strictness=3']).encode()).hexdigest()
    scores = {k:{} for k in cases}
    metrics = RETRIEVAL_METRICS + GENERATION_METRICS
    for line in progress.read_text(encoding='utf8').splitlines():
        entry = json.loads(line)
        if entry['hash'] != fingerprint or entry['metric'] not in metrics or entry['id'] not in cases:
            raise ValueError('Judge results belong to another run')
        scores[entry['id']][entry['metric']] = entry['value']
    counts = {m:sum(m in r for r in scores.values()) for m in metrics}
    averages = {m:mean(r.get(m) for r in scores.values()) for m in metrics}
    if scorefile.exists():
        judge = load(scorefile)
        full = read_rows(OUT/'final.ragas.jsonl')
        if (set(full) != set(cases) or judge['cases'] != len(cases) or judge['judge_model'] != model
                or judge['embedding_model'] != embedding or judge['scored_samples'] != counts
                or any(full[k].get(m) != row.get(m) for k,row in scores.items() for m in metrics)):
            raise ValueError('Final scores do not match the checkpoint')
        return judge,scores
    return dict(partial=True,judge_model=model,cases=len(cases),metrics=averages,scored_samples=counts),scores


def main():
    cases,current,path,summary = assemble()
    baseline = read_rows(ROOT/'results/full180/combined.jsonl')
    catalog = load(ROOT/'results/approved180-catalog.json')
    paired = {}
    for label,rows in [('before',baseline),('after',current)]:
        report = evaluate(rows,cases,catalog)
        paired[label] = dict(ir=report['ir'],categories=report['categories'],
            routed=sum(rows[k]['stage']=='recommendation' and rows[k]['result'].get('proposal')!='requested_build'
                       for k in cases),
            budget=sum(rows[k]['budget_not_exceeded'] is True for k in cases),
            compatible_errors=sum(bool(rows[k]['has_compatibility_error']) for k in cases),
            unknown=sum(bool(rows[k].get('unknown_checks')) for k in cases),
            stock=sum(rows[k]['stock_compliant'] is True for k in cases),
            exact=sum(all(rows[k]['field_exact_match'].values()) for k in cases))
    retrieval,generation = build_samples(current.values())
    judge,scores = read_judge(path,cases,summary['embedding_model'])
    detail = []
    for row in report['detail']:
        k = row['id']
        r = current[k]
        top5 = dict.fromkeys(pid for g in r['result'].get('retrieval',{}).get('groups',[])
                             for pid in g.get('retrieved_ids',[])[:5])
        matches = {pid:catalog[pid]['name'] for pid in top5 if pid in cases[k]['relevant_product_ids']}
        detail.append(dict(id=k,question=r['user_input'],before=baseline[k]['stage'],after=r['stage'],
            matches=matches,
            budget=r['budget_not_exceeded'],proposal=r['result'].get('proposal'),reference=r['reference'],
            ragas=scores.get(k,{}),over_budget=r['result'].get('over_budget',0),
            answer=r['response'],ir=row['ir'],errors=row['errors'],issues=r['result'].get('errors',[]),
            unknown=[c['rule']+' · '+c['message'] for c in r['result']['checks'] if c['status']=='unknown'],
            mismatches=[key for key,ok in r['field_exact_match'].items() if not ok],
            needs_review=r['reference'].startswith(('Bạn vui lòng','Tôi cần bạn'))))
    groups = []
    if judge:
        for flag,name in [(False,'Có cấu hình'),(True,'Hỏi lại')]:
            rows = [d['ragas'] for d in detail if d['needs_review']==flag]
            groups.append(dict(name=name,count=len(rows),**{
                metric:mean(row.get(metric) for row in rows) for metric in judge['metrics']}))
    data = dict(**paired,detail=detail,judge=judge,reference_groups=groups,retrieval_samples=len(retrieval),
        generation_samples=len(generation),dataset_sha256=digest(OUT/'dataset.jsonl'),
        trace_sha256=digest(path),catalog_sha256=summary['catalog_sha256'],model=summary['model'],
        rerun={name:list(read_rows(OUT/f'{name}.jsonl')) for name in ('peripherals','creative','ai')})
    (OUT/'report.json').write_text(json.dumps(data,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
    write_summary(data)
    for name in paired:
        print(name,{k:v for k,v in paired[name].items() if k not in ('ir','categories')},paired[name]['ir'])
    print('Samples',len(retrieval),len(generation))


if __name__ == '__main__':
    main()
