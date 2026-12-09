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
import re
from datetime import datetime, timezone
from pathlib import Path

STATUSES = ("pass", "pass_with_warnings", "needs_review", "blocked", "fail")
LEVELS = ("loi", "chan", "can_duyet", "canh_bao", "thong_tin")
# độ chặt của profile: hạ profile (số nhỏ hơn) giữa hai lần dựng cùng một đích phải được ghi lại
STRICTNESS = {"strict-dimensioned": 4, "thiet-ke": 4, "hybrid": 3, "general": 2, "visual-trace": 1,
              "geometry-only": 1}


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
        self._verified = False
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

    def verify_inputs(self):
        """Đầu vào không bị sửa trong lúc chạy: sha256 lúc ghi báo cáo phải bằng lúc nhận (mục nguon_khong_doi,
        lỗi khi khác hoặc file đã mất). Chạy một lần, tự gọi trong write() và summary()."""
        if self._verified:
            return
        self._verified = True
        known = [i for i in self.inputs if i.get("sha256")]
        if not known:
            return
        changed = [i["path"] for i in known if not Path(i["path"]).is_file() or sha256(i["path"]) != i["sha256"]]
        self.check("nguon_khong_doi", not changed,
                   f"đầu vào bị sửa hoặc mất trong lúc chạy: {changed}" if changed else
                   f"{len(known)} file đầu vào giữ nguyên sha256")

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
        self.verify_inputs()
        p = Path(path)
        p.parent.mkdir(parents=True, exist_ok=True)
        with open(p, "w", encoding="utf-8") as f:
            json.dump(self.to_dict(), f, ensure_ascii=False, indent=2)
        return p

    def summary(self):
        self.verify_inputs()
        d = self.to_dict()
        lines = [f"{self.tool}: {d['status']}"]
        for key in ("errors", "blockers", "review", "warnings"):
            for msg in d[key]:
                lines.append(f"  [{key}] {msg}")
        return "\n".join(lines)


RANK = {st: i for i, st in enumerate(STATUSES)}
_STAMP = re.compile(r"_\d{8}_\d{6}$")          # hậu tố thời gian khi không ghi đè (draw_spec, dwg_copy…)


def _previous_manifest(p):
    """Manifest của lần dựng trước cùng đích: cùng tên, hoặc cùng tên gốc khác hậu tố thời gian. Mới nhất trước."""
    if not p.name.endswith(".manifest.json"):
        return None
    base = _STAMP.sub("", p.name[:-len(".manifest.json")])
    cands = [q for q in p.parent.glob("*.manifest.json")
             if _STAMP.sub("", q.name[:-len(".manifest.json")]) == base]
    for q in sorted(cands, key=lambda q: q.stat().st_mtime, reverse=True):
        try:
            with open(q, "r", encoding="utf-8") as f:
                return q, json.load(f)
        except (OSError, ValueError):
            continue
    return None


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
    p = Path(path)
    change = None
    prev = _previous_manifest(p)
    if prev and prev[1].get("profile") and profile and prev[1]["profile"] != profile:
        lowered = STRICTNESS.get(profile, 0) < STRICTNESS.get(prev[1]["profile"], 0)
        change = {"truoc": prev[1]["profile"], "sau": profile, "manifest_truoc": str(prev[0]), "ha_profile": lowered}
        if lowered and RANK[worst] < RANK["pass_with_warnings"]:
            worst = "pass_with_warnings"        # hạ profile không được làm báo cáo "sạch" hơn mà không ai thấy
    out = {"tool": "stv.manifest", "timestamp_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
           "status": worst, "profile": profile, "units": units, "files": fl, "reports": items,
           "assumptions": assumptions}
    if change:
        out["doi_profile"] = change
        if change["ha_profile"]:
            out["warnings"] = [f"doi_profile: hạ profile từ {change['truoc']} xuống {change['sau']} so với lần dựng "
                               f"trước ({Path(change['manifest_truoc']).name}) – ghi lý do trong báo cáo giao"]
    if note:
        out["ghi_chu"] = note
    p.parent.mkdir(parents=True, exist_ok=True)
    with open(p, "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, indent=2)
    return out
