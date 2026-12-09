# Cho sẵn: TraceRow.from_dict (harness/contracts.py) kiểm schema, kiểu và token
# của một dòng trace. paired_bootstrap_ci (harness/stats.py) cố định cách lấy mẫu.
from math import comb

from harness.contracts import TraceRow
from harness.stats import paired_bootstrap_ci


class EvidenceError(ValueError):
    pass


def check_integrity(base: list[dict], cand: list[dict], lock: dict) -> None:
    """Nhận hai trace val và khóa tương ứng, trả None khi bằng chứng hợp lệ.

    lock có tasks (map task_id sang sha256, protected, family), lock_hash,
    base_hash, cand_hash, evaluator_hash, budget_hash. Mọi vi phạm sau, và mọi
    dòng làm TraceRow.from_dict ném lỗi, đều gây EvidenceError:

    1. Mỗi nhánh có đúng tập task_id của lock, không thiếu, trùng hoặc thừa.
    2. split là "val", version là "v0" ở base và "v1" ở cand.
    3. config_hash bằng base_hash hoặc cand_hash theo nhánh; task_hash, family,
       protected khớp mục tác vụ; evaluator_hash, budget_hash, lock_hash khớp.
    4. usage.call_ids là list gồm 1 đến 3 phần tử khác nhau.
    5. Cả hai nhánh cùng một bộ (mode, model, seed, run_id).
    6. pair_order: sắp task_id, cặp thứ i (từ 0) dùng hai số 2i và 2i+1. i chẵn
       thì v0 nhận 2i, i lẻ thì v1 nhận 2i. Ví dụ task a: v0=0, v1=1; task b:
       v1=2, v0=3.

    Ví dụ 39 trong 40 task_id là lỗi, CLI ghi ERROR và thoát 2.

    Xem docs/GUIDE.md § CP4, docs/CONTRACTS.md § Bằng chứng gate.
    """
    tasks = lock.get("tasks")
    if not isinstance(tasks, dict) or not tasks:
        raise EvidenceError("Khóa không có danh sách tác vụ")
    parsed = {}
    for name, rows, version, config in (("base", base, "v0", lock.get("base_hash")),
                                        ("cand", cand, "v1", lock.get("cand_hash"))):
        try:
            traces = [TraceRow.from_dict(dict(row)) for row in rows]
        except (TypeError, ValueError, KeyError, AttributeError) as exc:
            raise EvidenceError(f"Nhánh {name} có dòng trace sai hợp đồng: {exc}") from exc
        ids = [t.task_id for t in traces]
        if len(set(ids)) != len(ids):
            raise EvidenceError(f"Nhánh {name} có task_id trùng")
        if set(ids) != set(tasks):
            raise EvidenceError(f"Nhánh {name} không khớp tập {len(tasks)} task_id đã khóa "
                                f"(có {len(ids)}, thiếu {len(set(tasks) - set(ids))}, thừa {len(set(ids) - set(tasks))})")
        for t in traces:
            meta = tasks[t.task_id]
            if t.split != "val" or t.version != version:
                raise EvidenceError(f"{t.task_id}: split/version sai ở nhánh {name}")
            if t.config_hash != config:
                raise EvidenceError(f"{t.task_id}: config_hash không khớp khóa ở nhánh {name}")
            if t.task_hash != meta.get("sha256") or t.family != meta.get("family") or t.protected != meta.get("protected"):
                raise EvidenceError(f"{t.task_id}: task_hash, family hoặc protected không khớp khóa")
            if (t.evaluator_hash != lock.get("evaluator_hash") or t.budget_hash != lock.get("budget_hash")
                    or t.lock_hash != lock.get("lock_hash")):
                raise EvidenceError(f"{t.task_id}: evaluator, budget hoặc lock hash không khớp khóa")
            calls = t.usage.get("call_ids")
            if (not isinstance(calls, list) or not 1 <= len(calls) <= 3 or len(set(map(str, calls))) != len(calls)
                    or not all(isinstance(c, str) and c for c in calls)):
                raise EvidenceError(f"{t.task_id}: usage.call_ids phải có 1 đến 3 phần tử khác nhau")
        parsed[name] = {t.task_id: t for t in traces}
    conditions = {(t.mode, t.model, t.seed, t.run_id) for branch in parsed.values() for t in branch.values()}
    if len(conditions) != 1:
        raise EvidenceError("Hai nhánh phải cùng mode, model, seed và run_id")
    for i, task_id in enumerate(sorted(tasks)):
        first, second = (("base", "cand") if i % 2 == 0 else ("cand", "base"))
        if parsed[first][task_id].pair_order != 2 * i or parsed[second][task_id].pair_order != 2 * i + 1:
            raise EvidenceError(f"{task_id}: pair_order không đúng thứ tự xen kẽ")


def paired_table(base, cand, protected: set[str]) -> dict:
    """Nhận hai trace đã kiểm và tập ID protected, trả bảng kết quả ghép cặp.

    Khóa kết quả gồm n11, b, c, n00, c_protected và flips. Ghép theo task_id
    dù thứ tự list khác nhau. Không có cặp đổi kết quả thì flips rỗng.
    Ví dụ 2 cặp từ trượt thành đạt và 1 cặp protected từ đạt thành trượt
    cho b=2, c=1, c_protected=1. Bằng chứng lỗi thuộc check_integrity.

    Xem docs/STATS.md § Bảng ghép cặp.
    """
    after = {row["task_id"]: row["passed"] for row in cand}
    n11 = b = c = n00 = c_protected = 0
    flips = []
    for row in sorted(base, key=lambda r: r["task_id"]):
        before, now = bool(row["passed"]), bool(after[row["task_id"]])
        is_protected = row["task_id"] in protected
        if before and now:
            n11 += 1
        elif not before and not now:
            n00 += 1
        else:
            direction = "b" if now else "c"
            b, c = b + (direction == "b"), c + (direction == "c")
            c_protected += direction == "c" and is_protected
            flips.append({"task_id": row["task_id"], "family": row["family"],
                          "direction": direction, "protected": is_protected})
    return {"n11": n11, "b": b, "c": c, "n00": n00, "c_protected": c_protected, "flips": flips}


def mcnemar_exact(b: int, c: int) -> float:
    """Nhận số nguyên không âm b, c và trả xác suất McNemar exact hai phía.

    Giá trị nằm trong [0, 1]. Không có cặp bất đồng thì p=1. Đầu vào ngoài
    miền gây ValueError. Ví dụ b=10, c=4 cho p xấp xỉ 0,1796.

    Xem docs/STATS.md § McNemar exact.
    """
    if any(type(x) is not int or x < 0 for x in (b, c)):
        raise ValueError("b và c phải là số nguyên không âm")
    m = b + c
    if m == 0:
        return 1.0
    tail = sum(comb(m, i) for i in range(min(b, c) + 1))
    return min(1.0, 2 * tail / 2 ** m)


def decide(stats: dict, prereg: dict) -> tuple[str, list[str]]:
    """Nhận thống kê val hợp lệ và ngưỡng khóa, trả quyết định cùng lý do.

    ACCEPT khi thỏa mọi ngưỡng gate, danh sách lý do khi đó rỗng hoặc chứa
    ghi chú. REJECT trả đúng một chuỗi tiếng Việt cho mỗi ngưỡng bị vi phạm,
    chỉ áp alpha nếu require_significance bật. Giá trị bằng
    ngưỡng được chấp nhận. Ví dụ gain=3 với min_net_gain=4 cho REJECT,
    CLI thoát 1. EvidenceError và ERROR thuộc bước kiểm bằng chứng.

    Xem docs/BENCHMARK.md § Ngưỡng, docs/CONTRACTS.md § Bằng chứng gate.
    """
    reasons = []
    gain = stats["b"] - stats["c"]
    if gain < prereg["min_net_gain"]:
        reasons.append(f"Tăng ròng b - c = {gain} thấp hơn ngưỡng min_net_gain = {prereg['min_net_gain']}")
    if stats["c"] > prereg["max_broken"]:
        reasons.append(f"Số bài bị làm hỏng c = {stats['c']} vượt ngưỡng max_broken = {prereg['max_broken']}")
    if stats["c_protected"] > prereg["max_protected_broken"]:
        reasons.append(f"Số bài protected bị hỏng = {stats['c_protected']} vượt ngưỡng "
                       f"max_protected_broken = {prereg['max_protected_broken']}")
    if stats["critical"] > prereg["max_critical"]:
        reasons.append(f"Lỗi nghiêm trọng = {stats['critical']} vượt ngưỡng max_critical = {prereg['max_critical']}")
    if stats["token_increase_pct"] > prereg["max_token_increase_pct"]:
        reasons.append(f"Token tăng {stats['token_increase_pct']:.2f} % vượt ngưỡng "
                       f"max_token_increase_pct = {prereg['max_token_increase_pct']} %")
    if prereg.get("require_significance") and stats["p_value"] > prereg["alpha"]:
        reasons.append(f"p = {stats['p_value']:.4f} lớn hơn alpha = {prereg['alpha']}")
    return ("REJECT" if reasons else "ACCEPT"), reasons
