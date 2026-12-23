# Chạy chatbot Qwen3-4B theo đề cương ver2

Pipeline thực hiện trích nhu cầu → hỏi bổ sung → phân bổ ngân sách → HyDE + truy xuất lai → chọn linh kiện bằng luật → diễn đạt kết quả. Xem [kiến trúc](architecture.md) và [ERD](database-erd.md).

## Ghi chú yêu cầu hội thoại tư vấn PC

**Mô tả do HyDE tạo chỉ dùng để tìm kiếm; giá, tồn kho và thông số phải lấy từ dữ liệu sản phẩm thực tế.** Không dùng nội dung giả định của HyDE làm dữ liệu sản phẩm hoặc bằng chứng xác nhận cấu hình.

Khi khách muốn mua máy tính hoặc nhờ tư vấn cấu hình PC, phải xác định đủ hai nhu cầu bắt buộc trước khi tìm kiếm sản phẩm:

1. **Ngân sách dự kiến.**
2. **Mục đích sử dụng chính:** học tập, văn phòng, chơi game, đồ họa hoặc nhu cầu cụ thể khác.

Nếu còn thiếu một trong hai thông tin, chỉ hỏi bổ sung phần còn thiếu; **chưa chạy HyDE, chưa truy xuất sản phẩm và chưa đề xuất cấu hình**. Không tự mặc định ngân sách hoặc mục đích sử dụng. Nếu khách đã cung cấp thông tin trong hội thoại hiện tại thì sử dụng lại, không hỏi lặp.

Mẫu trả lời khi khách chỉ nói “Tôi cần mua máy tính”:

> Dạ em chào anh/chị! Em có thể giúp anh/chị chọn cấu hình PC phù hợp.
> Anh/chị dự định đầu tư khoảng bao nhiêu cho bộ máy ạ?
> Anh/chị dùng máy chủ yếu để làm gì ạ?

Câu hỏi bổ sung là câu mẫu cố định (`advisor/requirements.py`). Mỗi câu kèm nút chọn nhanh (`quick_replies` trong phản hồi API), ví dụ "Khoảng 25 triệu", "Chơi game", "Chưa gồm màn hình, phím chuột", "Không cần Windows bản quyền"; bấm nút sẽ gửi đúng câu đó như tin nhắn của khách. Nút chỉ hiện ở tin nhắn cuối.

Backend chặn cả HyDE và truy xuất (kể cả nhánh tra cứu sản phẩm) khi thiếu ngân sách hoặc mục đích sử dụng. Chỉ hỏi phần còn thiếu trước khi hỏi thêm về ngoại vi và bản quyền.

## Chuẩn bị

Docker Desktop chạy Linux containers, GPU NVIDIA và driver/WSL2 hỗ trợ GPU. Compose yêu cầu GPU cho Ollama; embedding/reranker chạy CPU. Muốn chạy CPU toàn bộ thì bỏ `gpus: all`, nhưng cần đo lại độ trễ.

Sao chép `.env.example` thành `.env`, điền `DJANGO_SECRET_KEY` và `POSTGRES_PASSWORD` bằng giá trị ngẫu nhiên dài. Không ghi đè file .env đang chứa cấu hình cần giữ. Build cần mạng để tải image/thư viện; bước tải trọng số chỉ thực hiện một lần. Runtime mặc định tắt truy cập Hugging Face và không dùng Ollama Cloud.

```bash
docker compose -f docker-compose.advisor.yml up -d --build   # ollama-init tự pull + create model lần đầu
docker compose -f docker-compose.advisor.yml exec -e HF_HUB_OFFLINE=0 backend python manage.py download_advisor_models
docker compose -f docker-compose.advisor.yml exec backend python manage.py createsuperuser
```

Service `ollama-init` chạy một lần: nếu chưa có `techzone-qwen3-4b` thì tải `qwen3:4b-q8_0` (~4,4GB, cần mạng) và tạo model từ `docker/advisor/Modelfile`; đã có thì thoát ngay, nên các lần khởi động sau chạy offline. Backend chỉ khởi động sau khi bước này thành công. Sau khi sửa Modelfile, chạy lại `docker compose -f docker-compose.advisor.yml exec ollama ollama create techzone-qwen3-4b -f /models/Modelfile`. Image Ollama được ghim `0.40.13` để thực nghiệm tái lập được; nâng cấp có chủ đích và chạy lại đánh giá.

Chạy backend ngoài Docker: `pip install -r src/backend/requirements.txt -r src/backend/requirements-advisor.txt` (file thứ hai chứa sentence-transformers/PyTorch cho BGE-M3 và reranker; trên Linux cài `torch` bản CPU trước). Image một container ở `Dockerfile` gốc chỉ chạy cửa hàng, không có chatbot.

Mở `http://localhost:8080`. Backend tự chạy migration khi khởi động. Chỉ web mở cổng host; PostgreSQL, Redis, Ollama dùng mạng nội bộ. Context 8192 thuộc Modelfile; flash attention, KV q8_0 và hai phiên song song thuộc service Ollama. Cấu hình GPU thực tế cần kiểm tra bằng `docker compose -f docker-compose.advisor.yml exec ollama ollama ps`.

Compose tạo database mới trong volume riêng. Không tự di chuyển/xóa dữ liệu trong container `techzone` cũ. Trước khi chuyển dữ liệu production cần backup, đối chiếu phiên bản PostgreSQL và thử restore.

## Chuẩn hóa và nhúng sản phẩm

Giá/tồn hiện có nằm trong `Product.payload`; chatbot chỉ lấy sản phẩm active, stock nguyên dương và price nguyên dương. Không biết tồn kho thì loại khỏi tư vấn. Không suy ra socket/iGPU/TDP từ tên model.

Giữ các thuộc tính tiếng Việt hiện tại; ưu tiên `payload.specs` khi có. Định dạng JSON nhập là danh sách, mỗi phần tử có `id` hoặc `sku`, `name`, `brand`, `cat`, `price`, `stock`, `description`, `specs`. Giá là VND nguyên, tồn kho là số lượng nguyên. Danh mục dùng cpu/mainboard/ram/gpu/cooler/ssd/psu/case/license hoặc nhãn cửa hàng tương ứng.

| Nhóm | Khóa specs |
|---|---|
| CPU | socket, cores, threads, boost_ghz, tdp_w, has_igpu, stock_cooler |
| Mainboard | socket, chipset, form_factor, ram_type, ram_slots, max_ram_gb, m2_slots |
| RAM | ram_type, capacity_gb, modules, speed_mhz |
| GPU | chip, vram_gb, tdp_w, length_mm |
| Cooler | cooler_type, sockets, height_mm, tdp_w |
| SSD | interface, capacity_gb, pcie_gen |
| PSU | watt, efficiency, modular |
| Case | supported_mb, max_gpu_length_mm, max_cooler_height_mm |

Các số không kèm đơn vị trong giá trị. Dùng W, mm và GB theo tên khóa. `has_igpu`, `stock_cooler`, `modular` là boolean. `sockets` và `supported_mb` là mảng chuỗi. `capacity_gb` của RAM là tổng dung lượng một kit, `modules` là số thanh trong kit. `interface` dùng nvme/sata, `cooler_type` dùng air/liquid (chấp nhận cả aio). R11 so chiều cao với giới hạn case khi dùng tản khí, hoặc so `radiator_mm` với danh sách cỡ lắp `radiator_sizes_mm` của case khi dùng tản nước. Nếu thiếu cỡ radiator hoặc danh sách cỡ của case thì R11 báo chưa xác minh. Cỡ lắp là thông số danh nghĩa và chưa bao gồm kiểm tra độ dày radiator và quạt tại từng vị trí.

### Nhập bằng Excel (CSV)

Lệnh nhập nhận cả `.json` và `.csv`. Mở `data/import-template.csv` bằng Excel (chỉ có dòng tiêu đề), điền mỗi sản phẩm một dòng rồi lưu dạng **CSV UTF-8**. Xem `data/import-example.csv` cho mỗi nhóm linh kiện một dòng mẫu (tên có “[VÍ DỤ]”, `active=không`, số liệu chỉ để minh họa định dạng).

| Cột | Ghi chú |
|---|---|
| `id` hoặc `sku` | Bắt buộc, duy nhất, ≤ 64 ký tự. Nhập lại cùng id là cập nhật. |
| `name`, `category`, `price`, `stock` | Bắt buộc. `category`: cpu, mainboard, ram, vga/gpu, tản nhiệt/cooler, ssd, hdd, nguồn/psu, case, bản quyền/license… Giá ghi `2990000` hoặc `2.990.000`. |
| `brand`, `old`, `active`, `img`, `description` | Tùy chọn. `old` là giá gốc; `active` có/không (bỏ trống = giữ nguyên). |
| Cột thông số | Theo bảng khóa ở trên. Ô trống = chưa có dữ liệu (luật sẽ báo “chưa xác minh”, không chặn nhầm). Có/không cho has_igpu, stock_cooler, modular. Danh sách (`sockets`, `supported_mb`) ngăn bằng dấu `;`. |

Lệnh nhập tự chuẩn hóa để luật so khớp được: socket bỏ khoảng trắng và viết hoa (`LGA 1700` → `LGA1700`), kích thước mainboard về ATX / Micro ATX / Mini ITX / E-ATX (nhận `mATX`, `micro-atx`, `ITX`…), chuẩn RAM về DDR3/DDR4/DDR5 (mainboard hỗ trợ hai loại ghi `DDR4/DDR5`), `interface` về nvme/sata, `cooler_type` về air/liquid (nhận `khí`, `nước`, `AIO`), số bỏ đơn vị (`360 mm` → 360, `4,4 GHz` → 4.4). Giá trị không nhận ra (ví dụ `DDR5-6000`, kích thước mainboard lạ) bị từ chối.

Lệnh kiểm tra toàn bộ file và liệt kê **tất cả** lỗi một lượt; có lỗi thì không ghi gì. Khi cập nhật sản phẩm đã có, các trường file không có (giá vốn, giá gốc, ảnh tải lên trong admin) được giữ nguyên; sản phẩm đã phân kho giữ tồn kho tính từ module Kho, không lấy số `stock` trong file. Lệnh không xóa sản phẩm; muốn ngừng bán thì nhập `active=không`.

Copy file dữ liệu vào container rồi kiểm tra, nhập và nhúng (Git Bash trên Windows cần `MSYS_NO_PATHCONV=1` để giữ đường dẫn `/tmp`):

```bash
docker compose -f docker-compose.advisor.yml cp products.json backend:/tmp/products.json
docker compose -f docker-compose.advisor.yml exec backend python manage.py import_advisor_catalog /tmp/products.json --dry-run
docker compose -f docker-compose.advisor.yml exec backend python manage.py import_advisor_catalog /tmp/products.json
docker compose -f docker-compose.advisor.yml exec backend python manage.py index_advisor_catalog
```

`index_advisor_catalog` nhúng theo lô 16 sản phẩm và chỉ nhúng sản phẩm có tên/thông số/mô tả thay đổi; `--force` để nhúng lại toàn bộ.

Trong Compose, dịch vụ `catalog-indexer` kiểm tra lại catalog sau mỗi lượt xử lý và chờ 60 giây trước lượt kế tiếp. Chạy lệnh lập chỉ mục trực tiếp khi cần kết quả ngay. Model phải được tải trước vào volume chung. Trong thời gian chờ, truy xuất bỏ qua vector cũ của sản phẩm đã sửa.

Lệnh nhập chỉ upsert các mã trong file, không xóa sản phẩm khác. Giá/tồn đọc trực tiếp từ DB, không nằm trong nội dung embedding. Sau khi đổi mô tả/specs/tên/hãng/danh mục, chạy lại lệnh index; vector cũ không được dùng trong truy xuất ngữ nghĩa. Không cần index lại khi chỉ đổi giá/tồn.

## Hội thoại và giỏ hàng

- Tối đa hai câu hỏi mẫu mỗi lượt. Ngân sách/mục đích không có mặc định. Hai trường ngoại vi/bản quyền mặc định false sau hai lần hỏi riêng từng trường, kèm giả định rõ ràng.
- Nhu cầu chơi game/đồ họa/video/AI phải chọn được GPU. Văn phòng/học tập/lập trình ưu tiên CPU có iGPU và không chọn GPU rời.
- Chọn linh kiện từng nhóm (đề cương 3.3.3): lấy sản phẩm còn hàng, giá trong hạn mức; ưu tiên sản phẩm nằm trong top-K kết quả truy xuất sau reranker (`ADVISOR_ASSEMBLY_TOP_K`, mặc định 5), sau đó giá cao nhất; chọn sản phẩm đầu tiên không vi phạm luật mức lỗi.
- Trừ 20% ngân sách khi gồm màn hình/phím/chuột. Khoản này là dự phòng, chưa phải sản phẩm được thêm giỏ. Bản quyền trừ giá sản phẩm license rẻ nhất còn hàng.
- Lỗi hoặc chưa xác minh ở luật error chặn xác nhận cấu hình; warning được hiển thị. Không tìm được linh kiện thì báo thiếu và đề nghị điều chỉnh, không tự tạo sản phẩm.
- Hai yêu cầu đồng thời của cùng tài khoản bị chặn. Rate limit 5 yêu cầu/phút dùng Redis. Lịch sử bền vững theo tài khoản, hội thoại mới không xóa lịch sử cũ.
- Thêm cả bộ kiểm tra lại cả giỏ hiện có bằng giá/tồn DB. Giỏ đã có linh kiện trùng nhóm có thể cần được điều chỉnh trước khi thêm. Sửa số lượng ở thanh toán sẽ chạy kiểm tra backend lại.
- Nút "Đổi" trên từng linh kiện của cấu hình đề xuất (chỉ ở tin nhắn cuối) mở danh sách sản phẩm cùng nhóm còn hàng. Chọn một sản phẩm sẽ gửi `swap: true` kèm id đó; backend ghim sản phẩm và để thuật toán luật chọn lại các nhóm còn lại, nên cấu hình mới vẫn qua R1–R14. Tiền chênh lệch được phân bổ lại cho nhóm khác.
- Đây không phải cơ chế giữ hàng; tồn kho có thể đổi sau tư vấn. Luồng tạo đơn hàng hiện tại chưa được thay bằng hệ thống giữ tồn kho giao dịch.

## Độ trễ

Đo trên RTX 5060 8GB, catalog mẫu 30 sản phẩm còn bán (10/11/2026): một lượt đề xuất mất 11–14 s khi server đã chạy sẵn, trong đó ba lần gọi Qwen3 (trích nhu cầu, HyDE, viết câu trả lời) chiếm khoảng 7 s. Các biện pháp đang bật:

- `OLLAMA_KEEP_ALIVE=-1`: giữ Qwen3 thường trực trên GPU (mặc định Ollama gỡ model sau 5 phút rảnh, nạp lại mất ~9 s).
- `ADVISOR_WARMUP=true`: khi gunicorn khởi động, luồng nền nạp sẵn Qwen3, BGE-M3 và reranker, nên lượt chat đầu không phải chờ nạp model.
- Reranker bỏ qua khi chỉ có 0–1 ứng viên và giới hạn đầu vào 512 token.

Giới hạn đã biết: reranker bge-reranker-v2-m3 trên CPU 4 nhân mất ~0,3–0,45 s mỗi cặp và gọi riêng cho từng nhóm linh kiện. Với catalog thật (20–50 ứng viên mỗi nhóm), bước này sẽ vượt xa mục tiêu 10 s; cần chạy reranker trên GPU hoặc quyết định dựa trên kết quả TN2 (có/không reranker).

## API

| Endpoint | Mục đích |
|---|---|
| GET /api/chat/ | CSRF token, 12 tin gần nhất, phiếu nhu cầu |
| POST /api/chat/ | `{"message":"Build PC 25tr","product_ids":[]}` |
| POST /api/chat/ (đổi linh kiện) | `{"message":"Đổi RAM sang …","product_ids":["id-mới"],"swap":true}`: ghim đúng 1 sản phẩm, luôn lắp lại cấu hình (không đi nhánh tra cứu) |
| DELETE /api/chat/ | Đóng phiên đang dùng, bắt đầu hội thoại mới |
| GET /api/chat/sessions/ | Danh sách 50 hội thoại gần nhất của tài khoản |
| GET /api/chat/sessions/{id}/ | Đọc lịch sử của chủ sở hữu |
| POST /api/chat/sessions/{id}/ | Khôi phục hội thoại để tiếp tục |
| POST /api/advisor/validate/ | `{"items":[{"id":"sku","quantity":1}]}`; đọc lại giá/tồn và rules |

POST chat trả `answer`, `products`, `checks`, `stage` (clarification/lookup/recommendation), `requirements`, `can_add_to_cart`, `latency_ms`. Khi hỏi bổ sung có thêm `questions` và `quick_replies` (`[{"question": "...", "options": ["...", ...]}]`). Kết quả cấu hình có thêm `total`, `peripheral_reserve`, `component_budget`, `errors`. Khi thiếu nhóm linh kiện bắt buộc có thêm `alternatives` (đề cương 1.2, mục 4): `missing` là từng nhóm còn thiếu kèm sản phẩm rẻ nhất lắp được và số tiền vượt hạn mức (`over_by`), `other_brand` là CPU hãng khác trong hạn mức, `min_build_total` là giá bộ rẻ nhất lắp được từ hàng còn bán, `budget_shortfall` là số tiền ngân sách linh kiện còn thiếu. Các giá trị này do `advisor/assembly.py` tính bằng luật, LLM chỉ diễn đạt lại. Các giá trị số và checks do backend tính, không lấy từ câu trả lời của LLM.

Yêu cầu đăng nhập; POST/DELETE dùng CSRF. 400 dữ liệu sai; 401 chưa đăng nhập; 403 CSRF; 409 đang xử lý yêu cầu trước; 429 quá nhanh; 503 model/index chưa sẵn sàng.

## Đánh giá

Các bộ máy lắp sẵn dùng để đối chiếu mức giá thị trường được lưu trong `data/eval/market_reference_builds.json`. Giá mỗi dòng là giá cả bộ. Khi đối chiếu với cấu hình do chatbot ráp, dùng cùng phạm vi linh kiện, hệ điều hành và phụ kiện. Khuyến mãi có điều kiện và tình trạng cần liên hệ được ghi riêng trong dữ liệu.

Bộ kiểm thử nháp `data/eval/advisor_eval.jsonl` gồm 180 mẫu (60 câu mơ hồ, 75 câu đủ thông tin, 45 câu tra cứu). Trong nhóm đủ thông tin, 56 mẫu đã có danh sách SKU nháp và 19 mẫu còn trống. Hai thành viên cần gán hoặc duyệt độc lập rồi thống nhất phiếu nhu cầu, SKU liên quan và câu trả lời tham chiếu trên cùng một bản catalog. Khi một yêu cầu không có sản phẩm phù hợp, ghi rõ lý do trong câu tham chiếu.

Tạo hai tệp để mỗi thành viên điền riêng bốn trường `requirements`, `expect_clarification`, `relevant_product_ids` và `reference`. Các trường chưa biết trong phiếu nhu cầu để `null`. Với lượt cần hỏi bổ sung, có thể để câu trả lời tham chiếu là chuỗi rỗng. Danh sách SKU có thể rỗng nếu không tìm thấy sản phẩm phù hợp và đã nêu lý do trong câu tham chiếu.

```bash
python scripts/review_advisor_eval.py prepare data/eval/advisor_eval.jsonl reviews
python scripts/review_advisor_eval.py merge data/eval/advisor_eval.jsonl reviews/reviewer-a.jsonl reviews/reviewer-b.jsonl reviews/advisor-reviewed.jsonl --conflicts reviews/disagreements.jsonl
```

Nếu có bất đồng, điền bốn trường đã thống nhất ở cấp ngoài của từng dòng trong `reviews/disagreements.jsonl`. Chạy lại lệnh `merge` với thêm `--decisions reviews/disagreements.jsonl`. Bộ câu hỏi đã duyệt được lưu riêng và có thể dùng làm đầu vào cho bước đối chiếu catalog.

Đối chiếu nhãn với catalog đang chạy trước khi dùng runner để đo. Lệnh này chỉ đọc dữ liệu và xuất danh sách lỗi theo ID mẫu.

```bash
docker compose -f docker-compose.advisor.yml cp data/eval/advisor_eval.jsonl backend:/tmp/advisor_eval.jsonl
docker compose -f docker-compose.advisor.yml exec -T backend python manage.py evaluate_advisor /tmp/advisor_eval.jsonl --audit-labels --output /tmp/catalog-audit.json
docker compose -f docker-compose.advisor.yml cp backend:/tmp/catalog-audit.json ./catalog-audit.json
```

Lần đối chiếu sơ bộ trên các tệp JSON trong repo chỉ tìm thấy 30 sản phẩm có giá và tồn dương. Cả 56 mẫu đủ thông tin đã gắn SKU đều chứa mã vắng mặt hoặc không khả dụng trong bản dữ liệu này. Dữ liệu mẫu PCPartPicker dùng tồn kho giả lập. Cần chạy lại trên catalog dùng cho thực nghiệm trước khi duyệt nhãn. Có 15 mẫu chỉ thiếu thông tin phụ kiện hoặc Windows mà đề cương yêu cầu hỏi bổ sung. Pipeline hiện hành mặc định hai tùy chọn này là chưa gồm khi đã biết ngân sách và mục đích. Giữ nhãn theo tiêu chí đề cương để phép đo phản ánh sai khác này.

Mỗi dòng: `{"id":"vague-001","group":"vague","messages":["Build PC 25tr"],"requirements":{"ngan_sach":25000000,"muc_dich":null,...},"expect_clarification":true,"relevant_product_ids":[],"reference":""}`.

```bash
D=data/eval/advisor_eval.jsonl
# TN1: Qwen3-4B và Qwen3-8B
python src/backend/manage.py evaluate_advisor $D --output results/tn1-qwen4b.jsonl
python src/backend/manage.py evaluate_advisor $D --output results/tn1-qwen8b.jsonl --model qwen3:8b
# TN2: không HyDE / chỉ HyDE / HyDE + câu gốc (mặc định); lặp lại với --no-reranker
python src/backend/manage.py evaluate_advisor $D --output results/tn2-nohyde.jsonl --no-hyde
python src/backend/manage.py evaluate_advisor $D --output results/tn2-nohyde-norerank.jsonl --no-hyde --no-reranker
python src/backend/manage.py evaluate_advisor $D --output results/tn2-hyde-only.jsonl --hyde-mode only
python src/backend/manage.py evaluate_advisor $D --output results/tn2-hyde-only-norerank.jsonl --hyde-mode only --no-reranker
python src/backend/manage.py evaluate_advisor $D --output results/tn2-combined.jsonl --hyde-mode combined
python src/backend/manage.py evaluate_advisor $D --output results/tn2-combined-norerank.jsonl --no-reranker
# TN3: MiniLM-L12-v2 và BGE-M3, cùng kho vector trong bộ nhớ (tìm chính xác, không cần index lại)
python src/backend/manage.py download_advisor_models --baseline   # tải một lần, cần mạng
python src/backend/manage.py evaluate_advisor $D --output results/tn3-minilm.jsonl --embedding-model sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2
python src/backend/manage.py evaluate_advisor $D --output results/tn3-bgem3.jsonl --embedding-model BAAI/bge-m3
# TN4: LLM tự chọn linh kiện từ ngữ cảnh, so với pipeline thuật toán luật (TN1-qwen4b)
python src/backend/manage.py evaluate_advisor $D --output results/tn4-llm.jsonl --selector llm
```

Chạy các lệnh trong môi trường có DB/model/index, hoặc dùng `docker compose ... exec backend`. Nạp model đối chứng trước và chạy riêng. `--limit N` để chạy thử. Runner không lưu hội thoại thử nghiệm thành lịch sử khách hàng.

Đối chiếu `dataset_sha256`, `catalog_sha256` và số mẫu trong các file tổng hợp trước khi so sánh các biến thể. Các lần chạy trên bộ nháp chỉ dùng để rà luồng đo.

Mỗi lần chạy ghi `results/*.jsonl` (từng mẫu, có `user_input`, `response`, `retrieved_contexts`, `reference` để chấm RAGAS) và `results/*.summary.json` gồm: F1 từng trường phiếu nhu cầu, tỉ lệ lỗi tương thích (chạy lại R1–R14 độc lập), tuân thủ ngân sách ±5% ngân sách khả dụng (ngân sách trừ dự phòng màn hình/phím chuột) kèm tỉ lệ không vượt ngân sách, tuân thủ tồn kho, độ chính xác hỏi bổ sung, MAP/recall theo ID và độ trễ trung bình/P95. Với `--selector llm`, sản phẩm LLM chọn vẫn được kiểm tra bằng cùng bộ luật; mã sản phẩm không có trong danh sách được ghi ở `invalid_llm_ids`.

`retrieved_contexts` là top-K sản phẩm mỗi nhóm (cùng `ADVISOR_ASSEMBLY_TOP_K` mà thuật toán chọn linh kiện ưu tiên), gồm tên, hãng, nhóm, giá, tồn kho, specs, mô tả.

### Chấm RAGAS bằng mô hình giám khảo

#### Xem báo cáo thử nghiệm TN2

Mở `/admin#ragas` hoặc chọn **Đánh giá RAGAS** trong menu admin. Bấm vào dòng để xem câu hỏi, đáp án tham chiếu và phản hồi. Nút tải JSON lưu điểm chi tiết cùng báo cáo tổng hợp.

Tab mặc định dùng `results/docker-pilot/tn2-grounded.jsonl` sau cải tiến. Bản thử trung gian `tn2-intent.jsonl` sửa phân loại yêu cầu nhưng vẫn để mô hình viết tổng tiền. Bản cuối lấy giá từng linh kiện, tổng tiền và khoản dự phòng trực tiếp từ backend khi cấu hình hợp lệ trong ngân sách. Bản trước cải tiến là `tn2-combined.jsonl`. Hai lượt đều bật HyDE kết hợp câu gốc và reranker khi tư vấn cấu hình, dùng cùng danh mục và cùng chín hội thoại trong `tn2-expanded.dataset.jsonl`. Bản ba mẫu `tn2-nohyde-norerank.jsonl` có danh mục và giám khảo khác nên không tham gia so sánh.

Qwen3-8B chấm chatbot TechZone Qwen3-4B, dùng BGE-M3 cho Answer Relevancy. Trước cải tiến, cả chín mẫu đều trả về cấu hình. Sau cải tiến, chatbot hỏi thêm mục đích ở vague-001, tra cứu bốn mã linh kiện theo câu cuối và đề xuất bốn cấu hình. Với mã duy nhất, giá, tồn và thông số lấy trực tiếp từ danh mục. Nếu có nhiều phiên bản, hệ thống xếp hạng các sản phẩm khớp mã. Bốn đáp án nháp ghi tồn 10, danh mục ghi 30. RAGAS vẫn dùng đáp án gốc và toàn bộ câu hỏi của hội thoại. Bảng so sánh chỉ dùng các cặp cùng có điểm, loại vague-001 vì lượt mới hỏi thêm. Hai ngưỡng ở phần sinh câu trả lời lấy từ OBJ-03.

Lượt mở rộng dùng `tz-ragas-direct:8b`, một cấu hình của Qwen3-8B trong Ollama. Giới hạn 8.192 token trước đó làm cắt ngữ cảnh. Giám khảo mới dùng 16.384 token và trả lời trực tiếp. Khi chạy trên GPU 8 GB, phiên Ollama riêng cho giám khảo dùng `OLLAMA_NUM_PARALLEL=1`, `OLLAMA_FLASH_ATTENTION=1`, `OLLAMA_KV_CACHE_TYPE=q4_0`. Kiểm tra log Ollama sau khi chạy để phát hiện cảnh báo `truncating input prompt`.

Để tạo lại cấu hình với Ollama cùng phiên bản trong Docker, chạy từ PowerShell. Lệnh giữ mẫu hội thoại của Qwen3 và luôn đóng khối suy luận trước khi sinh câu trả lời.

```powershell
docker compose -f docker-compose.advisor.yml exec -T ollama sh -c "printf 'FROM qwen3:8b\nPARAMETER num_ctx 16384\nSYSTEM /no_think\n' > /tmp/Modelfile.ragas; ollama create tz-ragas-qwen3:8b -f /tmp/Modelfile.ragas"
docker compose -f docker-compose.advisor.yml exec -T ollama sh -c "ollama show tz-ragas-qwen3:8b --modelfile | sed 's/if and .*IsThinkSet (not .*Think) -/if true -/' > /tmp/Modelfile.direct; ollama create tz-ragas-direct:8b -f /tmp/Modelfile.direct"
```

Để cập nhật báo cáo với giám khảo đã cấu hình trên endpoint Ollama ở localhost và môi trường Python bên dưới, chạy từ thư mục gốc:

```powershell
docker compose -f docker-compose.advisor.yml cp results/docker-pilot/tn2-expanded.dataset.jsonl backend:/tmp/expanded.jsonl
docker compose -f docker-compose.advisor.yml exec -T backend python manage.py evaluate_advisor /tmp/expanded.jsonl --hyde-mode combined --output /tmp/tn2-grounded.jsonl
docker compose -f docker-compose.advisor.yml cp backend:/tmp/tn2-grounded.jsonl results/docker-pilot/
docker compose -f docker-compose.advisor.yml cp backend:/tmp/tn2-grounded.summary.json results/docker-pilot/
.venv-eval/Scripts/python -X utf8 scripts/ragas_judge.py results/docker-pilot/tn2-grounded.jsonl --timeout 1200 --model tz-ragas-direct:8b --export-examples
node --test tests/ragas-report.test.mjs
docker compose -f docker-compose.advisor.yml up -d --build --no-deps web
```

Nếu chạy trình chấm trong mạng Docker của dự án, thêm `--base-url http://ollama:11434/v1`. Web đóng gói ba tệp `*.ragas.summary.json`, `*.ragas.jsonl` và `*.ragas.examples.json` của TN2 khi build. Chỉ dùng dữ liệu thử nghiệm được phép công khai vì trình duyệt tải được nội dung này.

#### Lượt chạy đủ 180 hội thoại

Tab **RAGAS · 180 hội thoại** dùng `results/full180/report.json`. Bộ nhãn nháp có 60 mẫu cần hỏi thêm, 75 mẫu tư vấn và 45 mẫu tra cứu. Đúng nhánh nghĩa là trạng thái ở lượt cuối lần lượt là clarification, recommendation hoặc lookup. Tỉ lệ này khác với `clarification_accuracy` chỉ phân biệt có hỏi thêm hay không.

Context Precision và Context Recall dùng danh sách truy xuất và đáp án gốc trên 102 mẫu. Lệnh `--reuse-recall` lấy trường `original` từ báo cáo kiểm tra Recall. Faithfulness và Answer Relevancy dùng 127 phản hồi có dữ liệu để kiểm chứng. Điểm trung bình bốn chỉ số chỉ dùng tham khảo vì mỗi chỉ số có thể dùng tập mẫu khác nhau.

Để chạy lại, lưu riêng bản cũ trước khi ghi kết quả mới. Dùng môi trường backend đã có chỉ mục và môi trường RAGAS riêng với giám khảo 16.384 token mô tả bên dưới. Chạy từ thư mục gốc:

```powershell
python src/backend/manage.py evaluate_advisor data/eval/advisor_eval.jsonl --output results/full180/combined.jsonl --hyde-mode combined --resume --catalog-snapshot "$env:TEMP/catalog180.json"
.venv-eval/Scripts/python -X utf8 scripts/audit_recall.py results/full180/combined.jsonl data/eval/advisor_eval.jsonl "$env:TEMP/catalog180.json" --judge tz-ragas-direct:8b
.venv-eval/Scripts/python -X utf8 scripts/ragas_judge.py results/full180/combined.jsonl --model tz-ragas-direct:8b --timeout 1800 --reuse-recall results/full180/combined.ragas.recall.json --resume
python -X utf8 scripts/full_recall_report.py
docker compose -f docker-compose.advisor.yml up -d --build --no-deps web
```

Các tệp `*.progress.jsonl` lưu hội thoại và điểm đã hoàn tất. Dùng thư mục đầu ra mới cho thực nghiệm độc lập. Chấm 5 điều kiện theo phần dưới, tái sử dụng kết quả nếu câu hỏi, ngữ cảnh và đáp án trùng nhau. Không tính mẫu thiếu đáp án hoặc thiếu ngữ cảnh vào trung bình. Không so sánh trực tiếp điểm với bộ thử 9 mẫu vì phân bố câu hỏi khác nhau.

#### Kiểm tra Context Recall

Mục **Phân tích Context Recall** dùng tám mẫu có đáp án của lượt `tn2-grounded`. Kết quả nằm trong `results/docker-pilot/tn2-grounded.ragas.recall.json`. Không thay số trong báo cáo gốc hoặc tính lại RAGAS Mean bằng các điểm khác điều kiện.

| Điều kiện | Điểm | Dữ liệu chấm |
|---|---:|---|
| Gốc | 0,292 | Top-K và nhãn nháp |
| Đồng bộ tồn kho | 0,542 | Top-K cũ, đối chiếu bốn mã theo ID từ bộ câu hỏi. Tên và giá khớp, tồn kho từ 10 thành 30 |
| Bổ sung sản phẩm | 0,602 | Nhãn đã đồng bộ, thêm thông tin các sản phẩm đã chọn, gồm bảy lượt bị thiếu trong top-K |
| Đầy đủ | 0,896 | Thêm phiếu nhu cầu, ngân sách, dự phòng, tổng giá và trạng thái kiểm tra của backend |
| Đầy đủ với nhãn cũ | 0,583 | Dữ liệu như dòng trên, dùng lại đáp án nháp ban đầu |

Hai dòng cuối đo cả quá trình tư vấn, kể cả thông tin tính sau truy xuất. Điểm cao không xác nhận mọi cấu hình đều tương thích. Một số quy tắc còn thiếu thông số. Danh mục lúc đối chiếu có mã băm khác lần chạy gốc. Chỉ thay trường tồn kho theo ID trong bản chấm riêng, không lấy nhãn từ câu trả lời của chatbot. Giữ các kết quả trùng đầu vào để tránh chấm lặp.

Để tái chạy, dùng backend có kết nối cơ sở dữ liệu và môi trường Python của RAGAS. Chạy ở thư mục gốc với giám khảo Ollama đã cấu hình ở trên. Lưu danh mục riêng ngoài thư mục công khai của web.

```powershell
python src/backend/manage.py evaluate_advisor results/docker-pilot/tn2-expanded.dataset.jsonl --audit-labels --catalog-snapshot "$env:TEMP/catalog-recall.json" --output "$env:TEMP/labels.json"
.venv-eval/Scripts/python -X utf8 scripts/audit_recall.py results/docker-pilot/tn2-grounded.jsonl results/docker-pilot/tn2-expanded.dataset.jsonl "$env:TEMP/catalog-recall.json"
node --test tests/ragas-report.test.mjs
docker compose -f docker-compose.advisor.yml up -d --build --no-deps web
```

#### Chạy ma trận thí nghiệm

Chạy trọn ma trận bằng `scripts/run_advisor_experiments.py`. Runner dùng kết quả Qwen3-4B có HyDE kết hợp câu gốc và reranker làm mốc chung cho TN1, TN2 và TN4. `--plan` in các cấu hình mà không gọi model. Khi cần chạy thử trên bộ nháp, thêm `--pilot --limit-per-group 1`.

```bash
docker compose -f docker-compose.advisor.yml cp scripts/review_advisor_eval.py backend:/tmp/review_advisor_eval.py
docker compose -f docker-compose.advisor.yml cp scripts/run_advisor_experiments.py backend:/tmp/run_advisor_experiments.py
docker compose -f docker-compose.advisor.yml cp reviews/advisor-reviewed.jsonl backend:/tmp/advisor-reviewed.jsonl
docker compose -f docker-compose.advisor.yml exec -T backend python /tmp/run_advisor_experiments.py /tmp/advisor-reviewed.jsonl /tmp/tn1-tn4 --manage /app/manage.py
docker compose -f docker-compose.advisor.yml cp backend:/tmp/tn1-tn4 ./results
```

Sau khi sao chép thư mục kết quả ra máy, có thể chấm toàn bộ trace mà không chạy lại các model tư vấn. Ví dụ dưới đây dùng môi trường giám khảo trên Windows với endpoint Ollama cục bộ.

```bash
python scripts/run_advisor_experiments.py reviews/advisor-reviewed.jsonl results --judge-only --judge-python .venv-eval/Scripts/python.exe --judge-model qwen3:14b
```

Nếu chấm từng trace, dùng lệnh `ragas_judge.py` bên dưới.

`scripts/ragas_judge.py` chấm bốn chỉ số RAGAS trên file trace, dùng môi trường Python riêng (ragas 0.2.15 chỉ chạy với langchain 0.3):

```bash
python -m venv .venv-eval
.venv-eval/Scripts/pip install -r scripts/requirements-ragas.txt     # Linux/macOS: .venv-eval/bin/pip
# Giám khảo qua endpoint tương thích OpenAI, chọn một:
#   Ollama:    ollama pull qwen3:14b                       → --base-url http://localhost:11434/v1 --model qwen3:14b
#   llama.cpp: llama-server -m Qwen3-30B-A3B-Q4_K_M.gguf -c 16384 --n-cpu-moe 48 --jinja \
#                --reasoning-format deepseek --port 8081    → --base-url http://localhost:8081/v1 --model qwen3-30b-a3b
.venv-eval/Scripts/python scripts/ragas_judge.py results/tn1-qwen4b.jsonl --dry-run   # kiểm tra dữ liệu
.venv-eval/Scripts/python scripts/ragas_judge.py results/tn1-qwen4b.jsonl --model qwen3:14b --base-url http://localhost:11434/v1
```

- Context Precision (có tham chiếu) và Context Recall dùng `retrieved_contexts` + `reference`; chỉ chấm mẫu có cả hai (nhóm câu mơ hồ dừng ở hỏi lại nên bị bỏ qua).
- Faithfulness và Answer Relevancy dùng dữ liệu mà Qwen3-4B thực sự nhận khi viết câu trả lời (sản phẩm đã chọn, tổng tiền, kết quả kiểm tra, dựng lại từ `result`), chỉ cho mẫu ở bước đề xuất/tra cứu. Answer Relevancy sinh ngược N=3 câu hỏi và dùng BGE-M3 (CPU) để tính cosine.
- Script từ chối chạy nếu mô hình giám khảo trùng mô hình được đánh giá.
- Kết quả: `*.ragas.jsonl` (điểm từng mẫu) và `*.ragas.summary.json` (trung bình từng chỉ số, theo nhóm, số mẫu chấm được, `ragas_mean` chỉ để xếp hạng nhanh). Mẫu giám khảo trả lời sai định dạng thành NaN và không tính vào trung bình; báo cáo kèm `scored_samples`.

Script đã được chạy thử với giám khảo giả lập để kiểm tra luồng dữ liệu; chưa có điểm thật. Không báo cáo điểm nghiên cứu khi chưa chạy với giám khảo thật.

## Kiểm thử và tài liệu kỹ thuật

```bash
python src/backend/manage.py test core.test_chat core.test_advisor --settings=config.test_settings
python src/backend/manage.py makemigrations --check --dry-run --settings=config.test_settings
npm run build
```

Tests logic dùng SQLite và mock model, không cần tải BGE/Qwen. Cần thêm kiểm chứng PostgreSQL/Redis/GPU khi Docker daemon sẵn sàng.

Tham khảo chính thức: [Ollama OpenAI compatibility](https://docs.ollama.com/api/openai-compatibility), [Modelfile](https://docs.ollama.com/modelfile), [pgvector](https://github.com/pgvector/pgvector), [SentenceTransformer](https://www.sbert.net/docs/package_reference/sentence_transformer/model.html), [CrossEncoder](https://www.sbert.net/docs/package_reference/cross_encoder/model.html).

Kiểm thử tích hợp SQL sau khi Compose đã chạy (tạo database test riêng, không dùng SQLite):

```bash
docker compose -f docker-compose.advisor.yml exec backend python manage.py test core.test_advisor_postgres --settings=config.settings
```

Bốn kiểm thử này xác minh vector round-trip, toàn văn không dấu, lọc lại tồn kho ở SQL và loại vector cũ. Chúng được bỏ qua khi chạy trên SQLite.

Nếu container cũ đang dùng cổng 8080, đặt `SITE_PORT=8081` và `CORS_ALLOWED_ORIGINS=http://localhost:8081` trong `.env`, rồi chạy lại Compose. Không cần dừng container cũ.

## Thử nghiệm nhỏ trên 7 hội thoại

Mở **Admin → Đánh giá RAGAS → Thử nghiệm · 7 câu**. Chọn một dòng để xem từng câu, các mã truy xuất, ma trận nhầm lẫn và chỉ số theo linh kiện. Dòng lịch sử lấy đúng bảy ID trong kết quả 180 câu cũ. Nhãn được tính lại từ cùng ảnh chụp danh mục. Tab 180 câu giữ nguyên số đã công bố.

### Quy trình tái lập

Từ thư mục gốc, dùng PowerShell và các dịch vụ của docker-compose.advisor.yml đã có chỉ mục và mô hình. Các lệnh sau ghi lại kết quả pilot7. Sao lưu thư mục này trước nếu cần so sánh nhiều lần chạy.

```powershell
$run = @('compose','-f','docker-compose.advisor.yml','run','--rm','--no-deps','-T','-v',"${PWD}/src/backend/core:/app/core:ro",'-v',"${PWD}/scripts:/scripts:ro",'-v',"${PWD}/data/eval:/dataset",'-v',"${PWD}/results:/results",'backend')
docker @run python manage.py evaluate_advisor /dataset/advisor_eval.jsonl --audit-labels --output /results/label-audit.json --catalog-snapshot /dataset/catalog_snapshot.json
python -X utf8 scripts/normalize_ground_truth.py
docker @run python manage.py shell -c "exec(open('/scripts/run_pilot.py').read())"
```

Chấm TN6 trong môi trường có scripts/requirements-ragas.txt và mô hình giám khảo riêng. Đổi địa chỉ máy chủ theo nơi chạy Ollama. Chỉ dùng --resume khi tệp đầu vào và cấu hình chấm giữ nguyên.

```powershell
python scripts/ragas_judge.py results/pilot7/tn6.jsonl --base-url http://localhost:11434/v1 --model tz-ragas-direct:8b --timeout 1800
python -X utf8 scripts/pilot_report.py
docker compose -f docker-compose.advisor.yml up -d --build --no-deps backend web
```

### Giới hạn và cách đọc

- Mã TN1 đến TN6 trong pilot7 chỉ thứ tự cấu hình trong scripts/run_pilot.py, tách riêng với mã thực nghiệm trong đề cương. Cả sáu dùng cùng luật lọc cơ bản. TN1 dùng vector, TN2 thêm tìm kiếm từ khóa, TN3 thêm HyDE vào TN2, TN4 thêm reranker vào TN2, TN5 bật cả hai, TN6 thêm đối chiếu thông số và rút gọn phiếu đưa vào reranker. HyDE dùng cho dựng máy. Khớp duy nhất có thể bỏ qua xếp hạng.
- Chọn trước 2 câu mơ hồ, 2 yêu cầu đủ thông tin và 3 tra cứu sau tư vấn. Đo ý định và luồng ở lượt cuối. Thời gian tính trên mọi lượt, có dùng chung bộ nhớ đệm. Đây là mẫu phát triển, chưa phải tập kiểm thử độc lập.
- Precision@K chia số mã đúng cho K. Recall@K chia số mã đúng cho số mã tham chiếu. MRR dùng nghịch đảo vị trí trúng đầu tiên. NDCG@K dùng nhãn đúng hoặc sai và chiết khấu log2 theo thứ hạng. Bỏ mã lặp, tính từng nhóm có nhãn rồi trung bình theo câu. Sai luồng nhận 0. Câu không có mã tham chiếu không tham gia trung bình truy xuất.
- Context Precision và Context Recall do mô hình chấm theo văn bản tham chiếu. Với truy vấn mở, văn bản có thể chỉ nêu vài ví dụ trong khi nhãn mã sản phẩm bao gồm nhiều phương án. Không so sánh trực tiếp điểm RAGAS với Precision@K. Dấu gạch ngang chỉ số thiếu dữ liệu.
- Nhãn tự động có trạng thái pending_review. Tab duyệt lưu sửa đổi trong trình duyệt và cho xuất JSONL. Dùng hai người đánh giá độc lập và scripts/review_advisor_eval.py merge để xử lý bất đồng trước khi coi nhãn là đã duyệt. Kiểm tra các nhóm thiếu mã, câu trùng và khả năng thay thế linh kiện. Không chỉnh nhãn dựa trên kết quả chatbot.
