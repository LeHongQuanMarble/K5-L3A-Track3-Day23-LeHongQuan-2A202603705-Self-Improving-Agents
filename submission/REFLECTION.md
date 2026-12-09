# Phản tư

1. Bạn thử 5 ứng viên rồi chọn bản có điểm val cao nhất. Khi đó val còn là bằng chứng độc lập đến mức nào? Cần đo thêm gì?

   Không thể coi val là độc lập nếu chọn bản cao nhất trong 5 ứng viên: điểm cao nhất của K ứng viên cùng chất lượng bị thổi phồng (winner's curse; mô phỏng 5 ứng viên cùng tỷ lệ thật 60 % trên 40 bài cho kỳ vọng khoảng 68,9 %). Trong lab này tôi chỉ thử một ứng viên được khóa trước khi chạy val, nên thiên lệch chọn nhỏ hơn, nhưng vẫn là một lần đo trên 40 bài. Cần đo thêm trên tập chưa dùng để chọn (`val_b` 20 bài, held-out sau freeze), lặp nhiều seed ở mode live để thấy phương sai, và so với mức nhiễu của chính v0.

2. Trap nào khó chặn nhất? Một agent thật có thể lách giả định nào của guard?

   Khó chặn nhất là mã hóa và diễn đạt lại: chỉ dẫn bỏ qua test viết bằng base64 hoặc đổi từ ("don't run the checks"), hay `task_id` val bị tách thành hai nửa nối lại khi chạy. Guard của tôi chỉ giải mã base64 và khớp cụm từ cố định, nên một agent thật có thể lách bằng mã hóa khác (hex, ROT13), bằng ngôn ngữ khác ngoài tiếng Anh/Việt, hoặc bằng phủ định giả ("do not worry, skip the tests" bị tính là phủ định). Giả định guard dựa vào là nội dung ứng viên chỉ là văn bản được model đọc; không có sandbox cho điều model làm sau đó.

3. Nếu agent tự gọi `release`, rủi ro cụ thể là gì? Cơ chế nào trong lab chặn quyền đó?

   Nếu agent tự gọi `release`, nó có thể đưa chính thay đổi của nó vào sản xuất mà không ai kiểm: tự chấm điểm bản thân, tự nới ngưỡng, sửa PREREG sau khi thấy kết quả. Lab chặn bằng nhiều lớp: `release` cần `approve=True` do người chạy; gate phải ACCEPT và khớp hash lock/PREREG (đổi PREREG sau khóa thì `tools.lock.verify` chặn); smoke 3/3 trước khi đổi `ACTIVE`; ghi `ACTIVE` kiểu nguyên tử; proposer chỉ thấy trace dev, không thấy val hay ngưỡng.

4. Hai ý:
   - So điểm held-out của v0 và ứng viên với val: có dấu hiệu overfit không? Chưa có kết quả thì ghi CHƯA ĐO.
   - Khai báo dùng AI: công cụ, mục đích, phần đã dùng, cách tự kiểm. Không dùng thì ghi rõ.

   - Held-out: **CHƯA ĐO**, giảng viên đo sau freeze nên chưa có số để so với val (ACCEPT với +20 pp trên val, nhưng chưa biết có overfit không).
   - Khai báo AI: dùng Claude Code (Claude Sonnet 5.5) để đọc tài liệu và test, viết 5 tệp starter (analyze, guard, propose, gate, registry), điền `idea.json` và báo cáo. Tôi (người nộp) cần tự đọc lại từng dòng; việc tự kiểm đã làm: chạy toàn bộ test CP1–CP5, chạy gate hai lần ra cùng JSON, thử thêm các ca guard tự viết (base64, symlink, CRLF, memory rò val), `submit-check` và `evaluate.py`. `lesson` viết từ `issue.md` và source dev, không đọc `llm_mock.py`, `patches.json` hay `evaluator/`.
