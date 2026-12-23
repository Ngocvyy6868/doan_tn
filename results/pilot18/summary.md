# Kiểm thử 18 câu tư vấn PC

## Kết quả truy xuất

So sánh cùng 18 mã trong lần chạy 180 hội thoại và lần chạy mới. Cả hai dùng cùng bộ nhãn sản phẩm đã bổ sung. Đây là mẫu chọn theo lỗi, chưa đại diện cho toàn bộ lưu lượng khách hàng.

| Chỉ số | Trước | Sau | Chênh lệch |
|---|---:|---:|---:|
| MRR | 0.0767 | 0.1487 | +0.0720 |
| P@1 | 0.0185 | 0.0569 | +0.0384 |
| R@1 | 0.0139 | 0.0324 | +0.0185 |
| NDCG@1 | 0.0185 | 0.0569 | +0.0384 |
| P@3 | 0.0309 | 0.0727 | +0.0418 |
| R@3 | 0.0608 | 0.1293 | +0.0685 |
| NDCG@3 | 0.0443 | 0.1011 | +0.0568 |
| P@5 | 0.0302 | 0.0621 | +0.0319 |
| R@5 | 0.1019 | 0.2043 | +0.1025 |
| NDCG@5 | 0.0631 | 0.1335 | +0.0704 |
| P@10 | 0.0275 | 0.0471 | +0.0196 |
| R@10 | 0.2063 | 0.3407 | +0.1344 |
| NDCG@10 | 0.0984 | 0.1783 | +0.0800 |

Điểm được lấy trung bình theo nhóm linh kiện có nhãn rồi theo câu. Câu sai luồng nhận 0. Precision@K chia cho K kể cả khi số ứng viên ít hơn K. MRR dùng toàn bộ danh sách.

## Chất lượng tư vấn

- Đúng luồng từ 12/18 đến 18/18.
- Khớp đủ yêu cầu từ 11/18 đến 18/18.
- Không vượt ngân sách từ 12/18 đến 16/18.
- Có hàng từ 12/18 đến 18/18.
- Có lỗi tương thích từ 0/18 đến 0/18.
- Còn thông số chưa xác minh từ 12/18 đến 17/18.

## RAGAS

Giám khảo `tz-ragas-direct:8b`.

- llm_context_precision_with_reference · 0.0366 (18/18).
- context_recall · 0.0778 (18/18).
- faithfulness · 0.9189 (18/18).
- answer_relevancy · 0.6159 (18/18).

Điểm theo loại đáp án được tách riêng để phát hiện sai lệch nhãn. Hai nhóm có câu hỏi khác nhau nên không dùng chênh lệch để kết luận nhân quả.

| Loại đáp án | Số câu | Context Precision | Context Recall |
|---|---:|---:|---:|
| Có cấu hình | 9 | 0.0177 | 0.1556 |
| Hỏi lại | 9 | 0.0556 | 0.0000 |

## Đối chiếu với mã sản phẩm

P@5 dùng nhãn SKU. Context Precision dùng phán đoán của mô hình trên văn bản từng sản phẩm và đáp án tham chiếu. Mã thay thế có thể phù hợp nhu cầu nhưng không có trong đáp án.

| Mã câu | Mã khớp trong 5 kết quả đầu mỗi nhóm | Context Precision |
|---|---:|---:|
| complete-009 | 1 | 0.0000 |
| complete-017 | 4 | 0.0000 |
| complete-020 | 0 | 0.0000 |
| complete-043 | 2 | 0.0000 |
| complete-055 | 2 | 0.0000 |
| complete-057 | 2 | 0.0000 |
| complete-008 | 3 | 0.0767 |
| complete-011 | 0 | 0.0000 |
| complete-012 | 0 | 0.0000 |
| complete-021 | 0 | 0.0000 |
| complete-030 | 1 | 0.0000 |
| complete-031 | 1 | 0.0823 |
| complete-042 | 3 | 0.0000 |
| complete-045 | 4 | 0.0000 |
| complete-053 | 4 | 0.0000 |
| complete-058 | 1 | 0.0000 |
| complete-063 | 5 | 0.5000 |
| complete-068 | 3 | 0.0000 |

## Các trường hợp cần xem lại

Điểm Context Precision và Context Recall phụ thuộc vào đáp án tham chiếu. Không dùng câu hỏi lại làm chuẩn cho một cấu hình hoàn chỉnh.

- complete-020 · Vượt ngân sách, Không trúng top 5
- complete-043 · Đáp án tham chiếu hỏi lại
- complete-055 · Đáp án tham chiếu hỏi lại
- complete-057 · Đáp án tham chiếu hỏi lại
- complete-011 · Không trúng top 5
- complete-012 · Không trúng top 5
- complete-021 · Không trúng top 5
- complete-042 · Đáp án tham chiếu hỏi lại
- complete-045 · Đáp án tham chiếu hỏi lại
- complete-053 · Đáp án tham chiếu hỏi lại
- complete-058 · Đáp án tham chiếu hỏi lại
- complete-063 · Vượt ngân sách, Đáp án tham chiếu hỏi lại
- complete-068 · Đáp án tham chiếu hỏi lại

## Dữ liệu đối chiếu

Mỗi mã chỉ tính một lần. Các lần chạy lại thay thế toàn bộ nhóm bị ảnh hưởng, không chọn câu trả lời theo điểm số. HyDE kết hợp và reranker đều bật.

- Mô hình `techzone-qwen3-4b`
- SHA-256 dữ liệu `1dfcf2e1642408ae72bc47e3f172d617a3a7b8cf2053b8be9c861711e5c7c8bb`
- SHA-256 danh mục `fafe8017260650ce14f9d6936db28cb70cabbf474092322e3e7b72236e69a607`
- SHA-256 phản hồi `f657ed19ea474278dc676ed484e9b2780f536be50304310540b6190c3ba62840`
