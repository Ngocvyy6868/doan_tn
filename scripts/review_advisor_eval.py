"""Prepare independent label sheets and combine them after adjudication."""
import argparse
import json
from pathlib import Path


LABELS = ('requirements', 'expect_clarification', 'relevant_product_ids', 'reference')
PURPOSES = {'gaming', 'van_phong', 'hoc_tap', 'lap_trinh', 'do_hoa', 'video', 'ai'}


def read_rows(path):
    rows = {}
    for line in path.read_text(encoding='utf-8-sig').splitlines():
        if not line.strip():
            continue
        row = json.loads(line)
        key = row['id']
        if not isinstance(key, str) or not key or key in rows:
            raise ValueError(f'{path}: ID trống, sai kiểu hoặc bị trùng ({key}).')
        rows[key] = row
    if not rows:
        raise ValueError(f'{path}: không có mẫu.')
    return rows


def write_rows(path, rows):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open('x', encoding='utf-8') as output:
        for row in rows:
            output.write(json.dumps(row, ensure_ascii=False) + '\n')


def label(row):
    data = {key: row[key] for key in LABELS}
    sheet = data['requirements']
    keys = {'ngan_sach', 'muc_dich', 'hang_cpu', 'gom_man_hinh_phim_chuot', 'gom_ban_quyen'}
    if not isinstance(sheet, dict) or not keys <= sheet.keys() <= keys | {'yeu_cau_khac'}:
        raise ValueError(f"{row['id']}: phiếu nhu cầu chưa đủ trường.")
    budget = sheet['ngan_sach']
    ids = data['relevant_product_ids']
    if (budget is not None and (type(budget) is not int or budget <= 0)
            or sheet['muc_dich'] not in PURPOSES | {None}
            or sheet['hang_cpu'] not in {'intel', 'amd', 'tuy_shop', None}
            or any(sheet[k] is not None and type(sheet[k]) is not bool for k in
                   ('gom_man_hinh_phim_chuot', 'gom_ban_quyen'))
            or sheet.get('yeu_cau_khac') is not None and not isinstance(sheet['yeu_cau_khac'], str)
            or type(data['expect_clarification']) is not bool
            or not isinstance(ids, list) or any(not isinstance(i, str) or not i.strip() for i in ids)
            or len(ids) != len(set(ids)) or not isinstance(data['reference'], str)
            or not data['expect_clarification'] and not data['reference'].strip()):
        raise ValueError(f"{row['id']}: nhãn không hợp lệ.")
    return {**data, 'relevant_product_ids': sorted(ids)}


def checked_review(source, path):
    rows = read_rows(path)
    if rows.keys() != source.keys():
        raise ValueError(f'{path}: danh sách ID khác bộ câu hỏi.')
    for key, row in rows.items():
        if row.get('label_status') == 'pending_review':
            raise ValueError(f'{path}: {key} chưa được người gán nhãn rà soát.')
        if row.get('messages') != source[key]['messages'] or row.get('group') != source[key]['group']:
            raise ValueError(f'{path}: {key} đã thay đổi câu hỏi hoặc nhóm.')
    return {key: label(row) for key, row in rows.items()}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='step', required=True)
    prepare = sub.add_parser('prepare')
    prepare.add_argument('source', type=Path)
    prepare.add_argument('directory', type=Path)
    merge = sub.add_parser('merge')
    for name in ('source', 'first', 'second', 'output'):
        merge.add_argument(name, type=Path)
    merge.add_argument('--conflicts', type=Path, required=True)
    merge.add_argument('--decisions', type=Path)
    args = parser.parse_args()
    try:
        source = read_rows(args.source)
        if args.step == 'prepare':
            files = [args.directory / f'reviewer-{letter}.jsonl' for letter in ('a', 'b')]
            if any(path.exists() for path in files):
                raise ValueError('Thư mục đã có bản gán nhãn.')
            for path in files:
                write_rows(path, (
                    {**{k: row[k] for k in ('id', 'group', 'messages')}, **dict.fromkeys(LABELS)}
                    for row in source.values()
                ))
            return

        if args.first.resolve() == args.second.resolve():
            raise ValueError('Cần hai tệp gán nhãn riêng.')
        first, second = (checked_review(source, path) for path in (args.first, args.second))
        conflicts = {key for key in source if first[key] != second[key]}
        if conflicts and args.decisions is None:
            write_rows(args.conflicts, (
                {'id': key, 'group': row['group'], 'messages': row['messages'],
                 'reviewer_a': first[key], 'reviewer_b': second[key], **dict.fromkeys(LABELS)}
                for key, row in source.items() if key in conflicts
            ))
            parser.exit(2, f'{len(conflicts)} mẫu cần thống nhất trong {args.conflicts}\n')
        decisions = read_rows(args.decisions) if args.decisions else {}
        if decisions.keys() != conflicts:
            raise ValueError('Tệp quyết định phải có đúng các ID bất đồng.')
        final = {key: label(decisions[key]) if key in conflicts else first[key] for key in source}
        write_rows(args.output, (
            {**{k: row[k] for k in ('id', 'group', 'messages')}, **final[key], 'label_status': 'reviewed'}
            for key, row in source.items()
        ))
        print(f'Đã xuất {len(final)} mẫu đã duyệt vào {args.output}.')
    except (OSError, ValueError, KeyError, TypeError) as exc:
        parser.exit(1, f'{exc}\n')


if __name__ == '__main__':
    main()
