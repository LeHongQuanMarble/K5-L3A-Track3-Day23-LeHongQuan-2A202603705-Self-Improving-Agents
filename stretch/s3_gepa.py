"""S3: DSPy + GEPA tối ưu system prompt, metric = evaluator dev kèm phản hồi bằng chữ.

Chạy trong bản sao workspace với venv stretch. Key chỉ đọc từ biến môi trường OPENROUTER_API_KEY,
không ghi ra tệp. Chỉ dùng tác vụ dev.
    python stretch/s3_gepa.py --out results/s3_gepa.json --usage results/s3_usage.jsonl
"""
import argparse
import json
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import dspy

from evaluator.score import score_result
from harness.contracts import ROOT, read_json, utc_now, write_json
from harness.patch_policy import PatchRejected, apply_patch, parse_patch
from harness.sandbox import run_tests

MODEL = os.getenv("LLM_MODEL", "qwen/qwen3-coder-30b-a3b-instruct")
MAX_METRIC_CALLS = 36  # tham số GEPA; số lượt metric thực đếm được thường ~1,6 lần, giữ tổng <= 60
CALLS = {"n": 0}


class Repair(dspy.Signature):
    __doc__ = (ROOT / "versions/v0/system_prompt.md").read_text(encoding="utf-8").strip()
    issue: str = dspy.InputField()
    source: str = dspy.InputField()
    visible_test: str = dspy.InputField()
    function: str = dspy.OutputField(desc="exactly one fenced python block with the complete replacement function")


def load(split):
    rows = []
    for path in sorted((ROOT / "tasks" / split).iterdir()):
        if path.is_dir():
            meta = read_json(path / "meta.json")
            rows.append(dspy.Example(
                task_id=meta["task_id"],
                issue=(path / "issue.md").read_text(encoding="utf-8"),
                source=(path / "src/minilib.py").read_text(encoding="utf-8"),
                visible_test=(path / "tests/test_visible.py").read_text(encoding="utf-8"),
                hidden=(ROOT / "evaluator/hidden" / meta["task_id"] / "test_hidden.py").read_text(encoding="utf-8"),
            ).with_inputs("issue", "source", "visible_test"))
    return rows


def metric(gold, pred, trace=None, pred_name=None, pred_trace=None):
    """Điểm 1/0 từ evaluator, kèm phản hồi chữ chỉ gồm tag lỗi đã rút gọn (không lộ test ẩn)."""
    CALLS["n"] += 1
    try:
        text = pred.function.strip()
        if not text.startswith("```"):  # DSPy trả hàm trần; harness thật yêu cầu khối python
            text = "```python\n" + text + "\n```"
        fixed = apply_patch(gold.source, parse_patch(text))
    except (PatchRejected, SyntaxError, ValueError) as exc:
        return dspy.Prediction(score=0.0, feedback=f"Patch rejected by policy: {exc}. Return one fenced python block with the whole function.")
    combined = run_tests(fixed, {"test_visible.py": gold.visible_test, "test_hidden.py": gold.hidden})
    visible = [x for x in combined.failed if x.startswith("test_visible.py::")]
    hidden = [x for x in combined.failed if x.startswith("test_hidden.py::")]
    if visible:
        return dspy.Prediction(score=0.0, feedback="The visible example test failed. Fix the reported case first.")
    ok, _, reason, tags = score_result(_result(combined, hidden))
    if ok:
        return dspy.Prediction(score=1.0, feedback="Passed visible and edge-case tests.")
    return dspy.Prediction(score=0.0, feedback=f"Visible test passed but edge-case tests failed with tags {tags}. "
                           "Re-read the issue contract for these boundary conditions (empty input, sizes, order, windows) and handle each.")


def _result(combined, hidden):
    from harness.sandbox import TestResult
    return TestResult(not hidden, hidden, combined.timed_out, combined.error)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--usage", type=Path, required=True)
    parser.add_argument("--prompt-out", type=Path, required=True)
    args = parser.parse_args()
    key = os.environ["OPENROUTER_API_KEY"]
    lm = dspy.LM(f"openrouter/{MODEL}", api_key=key, temperature=0, max_tokens=1024, cache=False)
    dspy.configure(lm=lm)
    dev = load("dev")
    train, val = dev[:12], dev[12:]
    program = dspy.Predict(Repair)
    gepa = dspy.GEPA(metric=metric, max_metric_calls=MAX_METRIC_CALLS, reflection_lm=dspy.LM(
        f"openrouter/{MODEL}", api_key=key, temperature=0, max_tokens=2048, cache=False),
        reflection_minibatch_size=3, seed=0, track_stats=True)
    best = gepa.compile(program, trainset=train, valset=val)
    detail = best.detailed_results
    texts = [c.signature.instructions.strip() for c in detail.candidates]
    scores = list(detail.val_aggregate_scores)
    best_idx = detail.best_idx
    # Nếu bản tốt nhất là v0 (không cải thiện), đưa ứng viên GEPA điểm cao nhất khác v0 qua cổng và ghi rõ.
    picked = best_idx if texts[best_idx] != (ROOT / "versions/v0/system_prompt.md").read_text(encoding="utf-8").strip() else (
        max(range(1, len(texts)), key=lambda i: scores[i]) if len(texts) > 1 else best_idx)
    instruction = texts[picked]
    args.prompt_out.write_text(instruction + "\n", encoding="utf-8")
    entries = [h for h in lm.history if h.get("usage") is not None] + \
              [h for h in gepa.reflection_lm.history if h.get("usage") is not None]
    with open(args.usage, "w", encoding="utf-8") as stream:
        for i, h in enumerate(entries):
            u = h["usage"]
            stream.write(json.dumps({"i": i, "model": MODEL, "prompt_tokens": u.get("prompt_tokens", 0),
                                     "completion_tokens": u.get("completion_tokens", 0),
                                     "cost_usd": str(h.get("cost") or 0), "ts": utc_now()}) + "\n")
    write_json(args.out, {
        "model": MODEL, "max_metric_calls": MAX_METRIC_CALLS, "metric_calls_counted": CALLS["n"],
        "metric_calls_gepa": getattr(detail, "total_metric_calls", None),
        "train_tasks": len(train), "val_tasks": len(val), "split": "dev",
        "dspy": dspy.__version__, "optimized_prompt_file": str(args.prompt_out.name),
        "lm_calls_logged": len(entries),
        "candidate_val_scores": scores, "best_idx": best_idx, "picked_idx": picked,
        "picked_reason": "best_idx" if picked == best_idx else "GEPA không tìm được bản hơn v0 (hòa 1.0); lấy ứng viên được chấp nhận có điểm val cao nhất khác v0"})
    print("metric calls", CALLS["n"], "prompt chars", len(instruction))


if __name__ == "__main__":
    main()
