# -*- coding: utf-8 -*-
"""Report contract JSON dùng chung cho mọi script kiểm tra (references/R2_nghiem-thu.md).

Mức của một mục kiểm:
- "loi"      : vi phạm bắt buộc → trạng thái fail
- "chan"     : thiếu bằng chứng bắt buộc theo profile → blocked
- "can_duyet": cần người quyết định (mâu thuẫn, suy đoán quan trọng) → needs_review
- "canh_bao" : không nghiêm trọng, phải liệt kê → pass_with_warnings
- "thong_tin": chỉ ghi nhận
"""
import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path

STATUSES = ("pass", "pass_with_warnings", "needs_review", "blocked", "fail")
LEVELS = ("loi", "chan", "can_duyet", "canh_bao", "thong_tin")


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


class Report:
    def __init__(self, tool, profile=None, inputs=()):
        self.tool = tool
        self.profile = profile
        self.inputs = []
        self.checks = []
        self.metrics = {}
        self.assumptions = []
        self.next_actions = []
        for p in inputs:
            self.add_input(p)

    def add_input(self, path):
        p = Path(path)
        self.inputs.append({"path": str(p), "sha256": sha256(p) if p.is_file() else None})

    def check(self, name, ok, detail="", level="loi", ref=None):
        """Ghi một mục kiểm. ok=True thì mức không ảnh hưởng trạng thái."""
        if level not in LEVELS:
            raise ValueError(f"Mức không hợp lệ: {level}")
        item = {"name": name, "ok": bool(ok), "level": level, "detail": detail}
        if ref:
            item["ref"] = ref
        self.checks.append(item)
        return bool(ok)

    def warn(self, name, detail, ref=None):
        return self.check(name, False, detail, "canh_bao", ref)

    def failed(self, level):
        return [c for c in self.checks if not c["ok"] and c["level"] == level]

    @property
    def status(self):
        if self.failed("loi"):
            return "fail"
        if self.failed("chan"):
            return "blocked"
        if self.failed("can_duyet"):
            return "needs_review"
        if self.failed("canh_bao"):
            return "pass_with_warnings"
        return "pass"

    def to_dict(self):
        return {
            "tool": self.tool,
            "timestamp_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "inputs": self.inputs,
            "profile": self.profile,
            "status": self.status,
            "checks": self.checks,
            "metrics": self.metrics,
            "warnings": [c["name"] + ": " + c["detail"] for c in self.failed("canh_bao")],
            "blockers": [c["name"] + ": " + c["detail"] for c in self.failed("chan")],
            "errors": [c["name"] + ": " + c["detail"] for c in self.failed("loi")],
            "review": [c["name"] + ": " + c["detail"] for c in self.failed("can_duyet")],
            "assumptions": self.assumptions,
            "next_actions": self.next_actions,
        }

    def write(self, path):
        p = Path(path)
        p.parent.mkdir(parents=True, exist_ok=True)
        with open(p, "w", encoding="utf-8") as f:
            json.dump(self.to_dict(), f, ensure_ascii=False, indent=2)
        return p

    def summary(self):
        d = self.to_dict()
        lines = [f"{self.tool}: {d['status']}"]
        for key in ("errors", "blockers", "review", "warnings"):
            for msg in d[key]:
                lines.append(f"  [{key}] {msg}")
        return "\n".join(lines)


RANK = {st: i for i, st in enumerate(STATUSES)}


def manifest(path, reports=(), files=None, profile=None, units=None, note=None):
    """Manifest cuối của một lần dựng: file (vai trò, sha256), các báo cáo (trạng thái, lỗi, cần duyệt…), giả định,
    trạng thái tổng = trạng thái nặng nhất. reports: Report, dict báo cáo, hoặc đường dẫn file báo cáo JSON."""
    items, assumptions = [], []
    worst = "pass"
    for r in reports:
        src = None
        if isinstance(r, (str, Path)):
            src = str(r)
            with open(r, "r", encoding="utf-8") as f:
                r = json.load(f)
        d = r.to_dict() if isinstance(r, Report) else r
        items.append({"tool": d.get("tool"), "status": d.get("status"), "file": src,
                      **{k: d.get(k, []) for k in ("errors", "blockers", "review", "warnings")}})
        assumptions += [a for a in d.get("assumptions", []) if a not in assumptions]
        if RANK.get(d.get("status"), 0) > RANK[worst]:
            worst = d["status"]
        profile = profile or d.get("profile")
    fl = []
    for role, p in (files or {}).items():
        if p and Path(p).is_file():
            fl.append({"vai_tro": role, "path": str(p), "sha256": sha256(p), "byte": Path(p).stat().st_size})
    out = {"tool": "stv.manifest", "timestamp_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
           "status": worst, "profile": profile, "units": units, "files": fl, "reports": items,
           "assumptions": assumptions}
    if note:
        out["ghi_chu"] = note
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    with open(p, "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, indent=2)
    return out
