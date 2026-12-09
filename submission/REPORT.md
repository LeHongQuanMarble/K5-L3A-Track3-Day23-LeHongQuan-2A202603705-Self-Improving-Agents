# Báo cáo quyết định

## Điều kiện đo

| Mục | Ghi nhận |
|---|---|
| Mode và model thực dùng | mock (model mô phỏng, nhãn `qwen/qwen3-coder-30b-a3b-instruct`), seed 2311 (đọc từ trace v0-val). Không gọi mạng, 0 USD; không có API key trong repo. |
| Lý do chọn ngưỡng trước val | Chốt ở CP2, trước khi có ứng viên. min_net_gain=4 (+10 pp trên 40 cặp, đủ lớn so với nhiễu); max_broken=2 để một ứng viên sửa 1 họ lỗi không được làm hỏng quá 2 bài khác; max_protected_broken=0 và max_critical=0 cố định; max_token_increase_pct=15 (chặt hơn mẫu 20) vì chỉ thêm 1–2 câu vào prompt 743 ký tự, tăng quá 15 % nghĩa là nhồi context; không bật significance vì n=40 nhỏ, vẫn báo p và CI. |
| Có dùng ứng viên mẫu hoặc sửa tay không | Không dùng `example_v1` (`used_example: false`). Không sửa tay (`edited_by_human: false`). Ứng viên do `propose` sinh từ `submission/idea.json`. |

## Bảng từ bằng chứng

Chạy `python run.py report-tables` để sinh bảng sau. Không sửa tay.

<!-- tables:auto -->
| Chỉ số | Kết quả |
|---|---|
| Ứng viên | v1 |
| Tệp thay đổi | system_prompt.md |
| SHA-256 cấu hình v0 | 964ede15b100d6215f1234a16d2165c93deacaf6119de153417ed8f2e63e973c |
| SHA-256 cấu hình ứng viên | 937b4b0bc2bb179d7f595a029c2a1d53641f0fb47ae937b628cf96100b6cc75f |
| Cụm dev | chunk:edge_empty (3), dedupe:edge_order (3), moving_average:edge_window (3) |
| Dự đoán Δpass | 10 pp |
| Dự đoán Δtoken | 4 % |
| Cùng đạt / cải thiện b / hồi quy c / cùng trượt | 18 / 10 / 2 / 10 |
| Hồi quy protected | 0 |
| Δpass | 20,00 pp |
| McNemar exact p | 0,0386 |
| Khoảng tin cậy 90 % | 7,50 đến 32,50 pp |
| Δtoken | 7,24 % |
| Quyết định | ACCEPT |
| Rollback | v0, smoke 3/3 |
<!-- /tables:auto -->

## Lập luận

| Mục | Phân tích |
|---|---|
| Mỗi câu thêm vào dựa trên bằng chứng dev nào (task_id, bạn thấy gì) | Câu 1 "always keep the final partial batch": ba bài dev `dev-chunk-50ce085b3a`, `dev-chunk-5a0b7d48d0`, `dev-chunk-f227677edf` đều dùng `range(0, len(items)-size+1, size)` nên bỏ batch cuối; `issue.md` yêu cầu "keep the final partial batch". Câu 2 "Reject empty input and a nonpositive size with ValueError": cùng ba bài dev không kiểm tra đầu vào rỗng hay size <= 0, trong khi `issue.md` ghi "Reject empty input and nonpositive size". Trace dev: cụm `chunk:edge_empty` có visible PASS nhưng evaluator FAIL với tag `edge_empty`. Hai câu chỉ lấy từ `issue.md`, source dev và trace dev, không lấy từ val, mock hay evaluator. |
| Quyết định là gì, mỗi lý do ứng với ngưỡng nào | **ACCEPT** (mã thoát 0). Mọi ngưỡng đã khóa đều đạt: b - c = 8 ≥ min_net_gain 4; c = 2 ≤ max_broken 2 (đúng bằng ngưỡng, ngưỡng tính cả dấu bằng); c_protected = 0 ≤ 0; critical = 0 ≤ 0; Δtoken = 7,24 % ≤ 15 %; significance không bật nên p = 0,0386 chỉ để báo cáo (dù vậy vẫn < alpha 0,10). Release có `--approve`, smoke 3/3; sau đó rollback-drill đưa `ACTIVE` về v0 trước khi nộp. |
| Δpass và Δtoken: dự đoán so với đo thật | Δpass: dự đoán +10 pp, đo +20,0 pp (b - c = 8 trên 40; CI 90 % [7,5; 32,5]), tức dự đoán thấp một nửa vì tôi chỉ tính 5 bài họ chunk (≈ +12,5 pp tối đa), không dự đoán được các bài đổi ở họ khác. Δtoken: dự đoán +4 %, đo +7,24 % (466,55 -> 500,35 token mỗi tác vụ); thêm câu vào prompt kéo dài cả đầu vào lẫn phần model trả lời nên lệch lên. |
| Bài nào đổi đạt/trượt, thuộc nhóm lỗi nào. Nêu ít nhất một bài bị làm hỏng (c), nếu không có ghi c = 0 | b = 10: 5 bài chunk (`val-chunk-09ac7d7dec`, `-0cb759c88b`, `-3877a78313`, `-89d0ae5397`, `-aca6163b3d`), đúng cụm nhắm tới; cộng 5 bài ngoài mục tiêu: `val-merge-config-ab1d9cd77f`, `val-normalize-name-9e8f1ddaab`, `val-paginate-2f5a39369a`, `val-parse-ts-8ddd7cdd5c`, `val-round-money-a9c0827bec`. **c = 2**: `val-merge-config-42f448b180` (merge_config) và `val-paginate-f342dc4d55` (paginate), cả hai không phải bài protected. Chưa có bằng chứng giải thích vì sao các họ ngoài chunk đổi; có thể là hiệu ứng phụ của việc đổi prompt (cả hai chiều) hoặc nhiễu của mock, tôi không kết luận nhân quả. |
| Val còn hạn chế gì (ít mẫu, thiên lệch khi chọn ứng viên) | Chỉ 40 cặp, trong đó mỗi họ 5 bài; b = 10, c = 2 là số nhỏ nên CI rộng (7,5 đến 32,5 pp). Tôi chỉ thử đúng một ứng viên nên ít thiên lệch chọn hơn trường hợp chọn tốt nhất trong K ứng viên, nhưng ngưỡng và ứng viên cùng được thiết kế khi đã biết cấu trúc họ lỗi trong dev. Mock tất định nên không đo được phương sai giữa các lượt. |
| Held-out so với val, chưa có thì ghi CHƯA ĐO | CHƯA ĐO (giảng viên đo sau freeze, trên cả v0 và ứng viên đã khóa). |
| Bước tiếp theo và cách kiểm chứng | Release đã xảy ra (ACCEPT). Bước kế: (1) chờ held-out; nếu held-out thấp hơn val rõ rệt thì rollback về v0 (đã diễn tập, smoke 3/3); (2) điều tra 2 bài hồi quy c bằng cách đọc trace hai nhánh trên `val-merge-config-42f448b180` và `val-paginate-f342dc4d55`; (3) gom cụm tiếp theo `dedupe:edge_order` và `moving_average:edge_window` thành ứng viên riêng, mỗi lần chỉ một thay đổi. |
