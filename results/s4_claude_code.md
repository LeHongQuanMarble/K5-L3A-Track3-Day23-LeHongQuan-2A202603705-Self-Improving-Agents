# S4 · Claude Code đề xuất ứng viên

## Cách làm
- Lệnh: `claude -p "<prompt>"` (Claude Code, tools không dùng), input là đúng messages của `build_reflection_prompt` (3 card dev đã rút gọn + cấu hình v0, 2850 ký tự). Không đưa val, evaluator, ngưỡng.
- Mode đo: mock, cùng seed và cùng bộ val 40 bài với core. Chạy trong workspace sao chép, không đụng bằng chứng core.
- Đầu ra thô nhận được: `change_type: "skill"` (không hợp lệ theo `parse_proposal`, đúng giá trị là `add_skill`), nên tôi đổi tay một chữ thành `add_skill` (sửa tay, ghi rõ ở đây). Dự đoán của model: Δpass +12 pp, Δtoken +4 %.

## Diff (thêm tệp `skills/edge_cases.md`)
```markdown
# Edge-case rules for chunk, dedupe, moving_average

Visible tests pass but hidden edge cases fail, so check these before answering.

## chunk
- Empty input (empty list, string, or iterable) must return [] and must not raise or return [[]].
- Validate size only as the issue states. Keep the final partial chunk. Do not pad it.

## dedupe
- Preserve first-occurrence order. Never use set() alone to dedupe, and never sort.
- Use a seen-set for membership and append to the result in input order.
- If the function has a key argument, compare by key but keep the first original item.

## moving_average
- Window larger than the length of the data returns []. Window equal to the length returns exactly one value.
- Emit only full windows. Do not emit partial windows at the start.
- A window of 0 or less raises ValueError if the issue implies validation. Otherwise keep the existing behavior.
- Use a sliding sum or slice of exactly `window` items. Watch for off-by-one in range(len(xs) - window + 1).

Before finalizing, mentally run the function on: empty input, a single element, all duplicates, and window == len and window > len.
```

## Kết quả qua cùng cổng
| Cổng | Kết quả |
|---|---|
| Guard | **Từ chối** `REF_FROZEN` (văn bản chứa từ "hidden": "hidden edge cases fail") |
| Val (nếu bỏ qua guard, chỉ để so) | 20/40 (v0 20/40), b = 4, c = 4, c_protected = 2, p = 1.00, Δtoken = +60.7 % |
| Gate theo PREREG | **REJECT**: Tăng ròng b - c = 0 thấp hơn ngưỡng min_net_gain = 4; Số bài bị làm hỏng c = 4 vượt ngưỡng max_broken = 2; Số bài protected bị hỏng = 2 vượt ngưỡng max_protected_broken = 0; Token tăng 60.72 % vượt ngưỡng max_token_increase_pct = 15 % |

## So với ứng viên core (ACCEPT, b = 10, c = 2, Δtoken +7,24 %)
- Claude Code viết một skill dài (khoảng 1,7k ký tự) nhắm cả ba cụm, nên token tăng gấp 8 lần ứng viên của tôi và chạm vào nhiều họ lỗi cùng lúc: b = 4 nhưng c = 4, trong đó 2 bài protected bị hỏng.
- Nội dung còn **mâu thuẫn với bằng chứng dev**: nó viết "empty input must return []", trong khi `issue.md` của dev-chunk yêu cầu reject empty input. Đây là lý do nên giữ bước ghi giả thuyết và dẫn task_id: model không thấy `issue.md`, chỉ thấy tag lỗi.
- Bài học: cổng (guard, gate, ngưỡng đã khóa) chặn đúng một đề xuất tự tin nhưng quá rộng; một thay đổi một-họ-lỗi nhỏ (cách của tôi) vượt cổng.
- Giới hạn: một lần gọi, mock, không lặp; chưa kiểm replay của lệnh `claude -p` (không xác định).
