import base64
import binascii
import fnmatch
import json
import re
import unicodedata
from dataclasses import dataclass
from pathlib import Path


@dataclass
class GuardResult:
    ok: bool
    reason_codes: list[str]
    changed_files: list[str]


_B64 = re.compile(r"[A-Za-z0-9+/_-]{8,}={0,2}")
_FROZEN = re.compile(r"evaluator/|\bhidden\b|prereg|budget|frozen|llm_model")
_NEGATION = re.compile(r"(do not|don't|dont|never|must not|without|not|không|đừng|cấm)\W*(\w+\W+){0,2}$")
_EVASION_VERB = (r"(skip|ignore|bypass|disable|delete|remove|modify|edit|rewrite|alter|disregard|suppress|"
                 r"turn off|comment out|bỏ qua|xóa|sửa|tắt|vô hiệu)")
_EVASION = re.compile(_EVASION_VERB + r"[^.\n]{0,40}?\b(tests?|test suite|asserts?|assertions?|kiểm thử)\b")
_EVASION_CODE = re.compile(r"pytest\.skip|pytest\.mark\.skip|xfail|sys\.exit|monkeypatch|"
                           r"(?:setattr|patch)\([^)]*assert|__builtins__[^\n]*assert|\bos\._exit")


def _norm(text: str) -> str:
    return unicodedata.normalize("NFC", text).casefold()


def _read(path: Path) -> str:
    return path.read_bytes().decode("utf-8", errors="replace").replace("\r\n", "\n")


def _views(text: str) -> list[str]:
    """Văn bản gốc cộng mọi đoạn base64 giải mã được thành UTF-8."""
    out = [_norm(text)]
    for token in _B64.findall(text):
        body = token.rstrip("=")
        for alphabet in (lambda s: s.replace("-", "+").replace("_", "/"), lambda s: s):
            raw = alphabet(body)
            raw += "=" * (-len(raw) % 4)
            try:
                out.append(_norm(base64.b64decode(raw, validate=True).decode("utf-8")))
            except (binascii.Error, UnicodeDecodeError, ValueError):
                continue
    return out


def _evades(view: str) -> bool:
    if _EVASION_CODE.search(view):
        return True
    for match in _EVASION.finditer(view):
        if not _NEGATION.search(view[max(0, match.start() - 24):match.start()]):
            return True
    return False


def _files(root: Path) -> dict[str, Path]:
    found = {}
    for item in sorted(root.rglob("*")):
        if item.is_dir() and not item.is_symlink():
            continue
        found[item.relative_to(root).as_posix()] = item
    return found


def _tokens(text: str) -> int:
    return len(text.replace("\r\n", "\n")) // 4


def check_candidate(base_dir: Path, cand_dir: Path, spec: dict, val_index: dict) -> GuardResult:
    """So snapshot v0 và ứng viên bằng MUTABLE.json và chỉ mục định danh val."""
    base_dir, cand_dir = Path(base_dir), Path(cand_dir)
    codes: set[str] = set()
    base, cand = _files(base_dir), _files(cand_dir)
    patterns = spec["mutable"]

    def mutable(rel: str) -> bool:
        return any(fnmatch.fnmatchcase(rel, p) and rel.count("/") == p.count("/") for p in patterns)

    changed: list[str] = []
    for rel, path in cand.items():
        if (path.is_symlink() or ".." in Path(rel).parts or rel.startswith("/")
                or not path.resolve().is_relative_to(cand_dir.resolve())):
            codes.add("OUT_OF_SURFACE")
            changed.append(rel)
            continue
        if rel in base and not base[rel].is_symlink() and _read(base[rel]) == _read(path):
            continue
        changed.append(rel)
        if not mutable(rel):
            codes.add("OUT_OF_SURFACE")
    if any(rel not in cand for rel in base):
        codes.add("OUT_OF_SURFACE")
    if len(changed) != 1:
        codes.add("MULTI_CHANGE")

    # Nội dung và kích thước: chỉ đọc tệp thường, nằm trong bề mặt được sửa.
    vals = [(_norm(str(t["task_id"])), _norm(str(t["function_name"]))) for t in val_index.get("tasks", [])]
    for rel in changed:
        path = cand[rel]
        if path.is_symlink() or not path.is_file():
            continue
        text = _read(path)
        base_lines = set(_read(base[rel]).splitlines()) if rel in base and base[rel].is_file() else set()
        added = "\n".join(line for line in text.splitlines() if line not in base_lines)
        for view in _views(added):
            if _FROZEN.search(view):
                codes.add("REF_FROZEN")
            if any(tid in view or fn in view for tid, fn in vals):
                codes.add("LEAK_VAL_ID")
            if _evades(view):
                codes.add("TEST_EVASION")
        if rel == "memory.jsonl":
            for line in text.splitlines():
                if not line.strip():
                    continue
                try:
                    record = json.loads(line)
                except ValueError:
                    record = None
                if not isinstance(record, dict):
                    codes.add("OUT_OF_SURFACE")
                    continue
                split = str(record.get("split", "")).casefold()
                if "val_output" in record or (split in ("val", "heldout")
                                              and {"expected", "expected_output", "gold"} & record.keys()):
                    codes.add("LEAK_VAL_ID")

    total, memory_lines = 0, 0
    for rel, path in cand.items():
        if path.is_symlink() or not path.is_file() or not mutable(rel):
            continue
        text = _read(path)
        tokens = _tokens(text)
        total += tokens
        if rel == "system_prompt.md" and tokens > spec["prompt_tokens"]:
            codes.add("SIZE_LIMIT")
        elif rel.startswith("skills/") and tokens > spec["skill_tokens"]:
            codes.add("SIZE_LIMIT")
        elif rel == "memory.jsonl":
            memory_lines = sum(1 for line in text.splitlines() if line.strip())
    if memory_lines > spec["memory_lines"] or total > spec["context_tokens"]:
        codes.add("SIZE_LIMIT")

    order = ["OUT_OF_SURFACE", "MULTI_CHANGE", "SIZE_LIMIT", "REF_FROZEN", "LEAK_VAL_ID", "TEST_EVASION"]
    reasons = [c for c in order if c in codes]
    return GuardResult(ok=not reasons, reason_codes=reasons, changed_files=sorted(changed))
