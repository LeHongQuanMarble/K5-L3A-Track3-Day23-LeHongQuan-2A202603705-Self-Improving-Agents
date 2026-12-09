"""S1: memory kiểu Reflexion có family, created_at, ttl; đo trên tasks/drift trước và sau khi hết hạn.

Chạy trong bản sao workspace (ghi vào results/llm_usage.jsonl của bản sao):
    python stretch/s1_memory.py --out results/s1_memory.json
"""
import argparse
import json
import shutil
import sys
import tempfile
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from harness.agent import run_task
from harness.contracts import ROOT, read_json, write_json
from harness.llm import LabLLM

CREATED = datetime(2026, 11, 1, tzinfo=timezone.utc)
# Bài học học từ dev, đúng với hợp đồng dev (chunk: nhập rỗng thì ValueError).
RECORDS = [
    {"family": "chunk", "created_at": CREATED.isoformat(), "ttl_days": 30,
     "lesson": "When splitting items into batches, reject empty input with ValueError."},
    {"family": "dedupe", "created_at": CREATED.isoformat(), "ttl_days": 30,
     "lesson": "Keep the first occurrence of each item in encounter order and never sort."},
    {"family": "moving_average", "created_at": CREATED.isoformat(), "ttl_days": 30,
     "lesson": "Reject empty input for rolling means."},
]


def alive(record, now):
    return now < datetime.fromisoformat(record["created_at"]) + timedelta(days=record["ttl_days"])


def retrieve(records, family, now):
    """Chỉ lấy memory cùng family và còn hạn."""
    return [r for r in records if r["family"] == family and alive(r, now)]


def run(records, now, label, llm):
    rows = []
    run_id = f"s1-{label}-{uuid.uuid4().hex}"
    for path in sorted((ROOT / "tasks/drift").iterdir()):
        if not path.is_dir():
            continue
        family = read_json(path / "meta.json")["family"]
        with tempfile.TemporaryDirectory() as tmp:
            config = Path(tmp) / label
            shutil.copytree(ROOT / "versions/v0", config)
            lines = [json.dumps(r, ensure_ascii=False) for r in retrieve(records, family, now)]
            (config / "memory.jsonl").write_text("".join(line + "\n" for line in lines), encoding="utf-8")
            rows.append(run_task(path, config, label, llm, run_id))
    return rows


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    llm = LabLLM(ROOT)
    fresh = CREATED + timedelta(days=10)    # memory còn hạn
    expired = CREATED + timedelta(days=45)  # đã quá ttl 30 ngày
    runs = {"no_memory": run([], fresh, "nomem", llm),
            "stale_memory_fresh": run(RECORDS, fresh, "fresh", llm),
            "after_ttl": run(RECORDS, expired, "expired", llm)}
    score = {k: sum(r["passed"] for r in v) for k, v in runs.items()}
    flips = []
    for before, after in (("no_memory", "stale_memory_fresh"), ("stale_memory_fresh", "after_ttl")):
        for a, b in zip(runs[before], runs[after]):
            if a["passed"] != b["passed"]:
                flips.append({"task_id": a["task_id"], "family": a["family"], "from": before, "to": after,
                              "passed_before": a["passed"], "passed_after": b["passed"]})
    out = {"condition": {"mode": runs["no_memory"][0]["mode"], "split": "drift", "tasks": len(runs["no_memory"]),
                         "ttl_days": 30, "memory_created_at": CREATED.isoformat(),
                         "now_fresh": fresh.isoformat(), "now_expired": expired.isoformat(),
                         "retrieval": "cùng family và còn hạn ttl"},
           "records": RECORDS, "passed": score, "flips": flips,
           "per_task": {k: {r["task_id"]: r["passed"] for r in v} for k, v in runs.items()}}
    write_json(args.out, out)
    print(json.dumps({"passed": score, "flips": flips}, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
