import json
import shutil
from pathlib import Path

# Cho sẵn trong harness/proposals.py: schema Proposal, bộ đọc JSON nghiêm ngặt và
# hàm ghi diff cùng metadata. Nên đọc trước khi viết hai hàm bên dưới.
from harness.proposals import Proposal, parse_proposal, write_candidate_record


def build_reflection_prompt(clusters: list[dict], config_dir: Path, max_cards: int = 3) -> list[dict]:
    """Nhận các cụm dev và snapshot v0, trả messages chứa role và content.

    Message cuối có content là chuỗi JSON với 3 khóa split ("dev"), cards và
    config. Card lấy từ các cụm đầu danh sách theo đúng thứ tự nhận vào, tối
    đa min(3, max_cards) và không âm. Mỗi card có key, count (len task_ids) và
    events tóm tắt từ dev (chỉ giữ suite, passed, attempt, failed_tags).
    config ánh xạ đường dẫn tương đối (system_prompt.md, skills/*.md,
    memory.jsonl) sang nội dung của snapshot. Không gửi nội dung test hoặc
    metadata riêng của evaluator. Từ chối cụm ngoài dev
    bằng ValueError. Ví dụ 5 cụm dev với max_cards=9 cho tối đa 3 card.

    Xem docs/GUIDE.md § CP3, docs/CONTRACTS.md § Proposer.
    """
    if any(not isinstance(c, dict) or c.get("split") != "dev" for c in clusters):
        raise ValueError("Chỉ được đưa cụm split=dev vào proposer")
    limit = max(0, min(3, max_cards))
    keep = ("suite", "passed", "attempt", "failed_tags")
    cards = []
    for cluster in clusters[:limit]:
        events = [{k: item["event"][k] for k in keep if k in item["event"]}
                  for item in cluster.get("evidence", [])]
        cards.append({"key": cluster["key"], "count": len(cluster.get("task_ids", [])), "events": events})
    config_dir = Path(config_dir)
    config = {}
    for path in sorted(config_dir.rglob("*")):
        rel = path.relative_to(config_dir).as_posix()
        if path.is_file() and (rel == "system_prompt.md" or rel == "memory.jsonl"
                               or (rel.startswith("skills/") and rel.endswith(".md") and rel.count("/") == 1)):
            config[rel] = path.read_text(encoding="utf-8")
    system = ("You improve a Python bugfix agent. From the dev failure cards and the current "
              "configuration, propose exactly ONE change as a single JSON object with the fields "
              "change_type, target_file, content, target_cluster, hypothesis, predicted_delta_pp, "
              "predicted_token_change_pct. Use only the evidence given.")
    user = json.dumps({"split": "dev", "cards": cards, "config": config}, ensure_ascii=False, sort_keys=True)
    return [{"role": "system", "content": system}, {"role": "user", "content": user}]


def make_candidate(proposal: Proposal, base_dir: Path, out_dir: Path) -> Path:
    """Áp Proposal lên bản sao snapshot base_dir và trả đường dẫn out_dir.

    Tạo đúng 1 thay đổi cấu hình, rồi gọi write_candidate_record(out_dir,
    proposal, before, after) với nội dung trước và sau của target_file để ghi
    diff cạnh out_dir và results/candidate.json. edit_prompt và add_skill thay
    hoặc tạo cả tệp, add_memory nối vào cuối memory.jsonl. Không sửa
    state.json: checksum memory do bước release tính lại, sửa ở đây sẽ thành
    tệp đổi thứ hai và bị guard từ chối. Giữ nguyên các tệp khác. Từ chối ghi đè thư mục
    ứng viên, skill trùng và thay đổi rỗng bằng ValueError. Lỗi đọc hoặc ghi
    có thể gây OSError. Ví dụ nối 3 dòng memory chỉ đổi 1 tệp và sinh 1 diff.

    Xem docs/GUIDE.md § CP3, docs/CONTRACTS.md § Proposer.
    """
    base_dir, out_dir = Path(base_dir), Path(out_dir)
    if out_dir.exists():
        raise ValueError("Thư mục ứng viên đã tồn tại")
    target = out_dir / proposal.target_file
    try:
        shutil.copytree(base_dir, out_dir)
        before = target.read_text(encoding="utf-8") if target.exists() else ""
        if proposal.change_type == "edit_prompt":
            after = proposal.content
        elif proposal.change_type == "add_skill":
            if target.exists():
                raise ValueError("Skill đã tồn tại")
            after = proposal.content
        elif proposal.change_type == "add_memory":
            after = before + ("" if not before or before.endswith("\n") else "\n") + proposal.content.strip() + "\n"
        else:
            raise ValueError("change_type không hợp lệ")
        if after == before:
            raise ValueError("Thay đổi rỗng")
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(after, encoding="utf-8", newline="\n")
        write_candidate_record(out_dir, proposal, before, after)
    except Exception:
        shutil.rmtree(out_dir, ignore_errors=True)
        raise
    return out_dir
