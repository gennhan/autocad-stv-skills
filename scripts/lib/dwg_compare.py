# -*- coding: utf-8 -*-
"""Đối chứng hai hồ sơ bản vẽ (dwg_profile): nguồn ↔ đích.

Chế độ:
- "chep" (bản sao chính xác, dwg_copy): mọi khác biệt về phân bố, layer, block, chữ, bao hình → cần duyệt;
  thiếu bất kỳ định nghĩa nào (block, layer, kiểu chữ, dimstyle, linetype), kể cả loại không dùng → fail.
- "chep_dang_dung" (dwg_copy --chi-dang-dung): như "chep" nhưng định nghĩa không dùng được phép thiếu (ghi thông tin).
- "dung_lai" (dựng lại qua spec, W3 trước/sau): layer/kiểu được phép đổi sang TCVN; chỉ kích thước và bao hình
  là bắt buộc, phần còn lại ghi để tham khảo.
Mọi chế độ: thiếu/thừa kích thước → fail (bản gốc coi mất kích thước là lỗi nghiệm thu)."""
from collections import Counter

from .dwg_profile import normalize_text
from .report import Report


def _diff_counter(a, b):
    """[(khóa, a, b)] cho các khóa lệch."""
    keys = sorted(set(a) | set(b), key=str)
    return [(k, a.get(k, 0), b.get(k, 0)) for k in keys if a.get(k, 0) != b.get(k, 0)]


def _fmt(rows, limit=12):
    s = "; ".join(f"{k}: {x} → {y}" for k, x, y in rows[:limit])
    return s + (f"; … (+{len(rows) - limit})" if len(rows) > limit else "")


def _dim_values(pr, digits=4):
    return Counter((d["kieu"], None if d["do"] is None else round(d["do"], digits)) for d in pr["kich_thuoc"])


def _bbox_dev(a, b):
    if a is None or b is None:
        return None if a is None and b is None else float("inf")
    return max(abs(x - y) for x, y in zip(a, b))


def compare(pa, pb, mode="chep", tol=0.01, inputs=()):
    """Trả Report. pa = nguồn, pb = đích."""
    strict = mode in ("chep", "chep_dang_dung")
    soft = "can_duyet" if strict else "thong_tin"
    rep = Report("stv.dwg_compare", inputs=inputs)
    rep.metrics["che_do"] = mode
    sa, sb = pa["khong_gian"], pb["khong_gian"]
    names_a = set(sa) if strict else {"Model"}
    miss = sorted(n for n in names_a if n not in sb)
    rep.check("khong_gian", not miss, f"đích thiếu: {miss}", soft)
    per = {}
    for n in sorted(names_a & set(sb)):
        ta, tb = sa[n]["theo_loai"], sb[n]["theo_loai"]
        rows = _diff_counter(ta, tb)
        per[n] = {"nguon": sa[n]["tong"], "dich": sb[n]["tong"], "lech": rows}
        rep.check(f"so_entity:{n}", sa[n]["tong"] == sb[n]["tong"], f"{sa[n]['tong']} → {sb[n]['tong']}", soft)
        rep.check(f"phan_bo:{n}", not rows, _fmt(rows), soft)
        # bản sao: bao hình toàn bộ phải trùng. Dựng lại: chữ/kích thước do trình vẽ khác nhau đặt lệch chút ít,
        # nên bắt buộc bao hình của hình học, bao hình toàn bộ chỉ để tham khảo
        keys = [("bao_hinh", "can_duyet")] if strict else [("bao_hinh_hinh_hoc", "can_duyet"), ("bao_hinh", "thong_tin")]
        for key, level in keys:
            ba, bb = sa[n].get(key), sb[n].get(key)
            dev = _bbox_dev(ba, bb)
            span = max(ba[2] - ba[0], ba[3] - ba[1], 1.0) if ba else 1.0
            lim = tol + 1e-6 * span
            ok = (ba is None and bb is None) or (dev is not None and dev <= lim)
            msg = "cả hai rỗng" if dev is None else f"lệch {dev:.4g} (cho phép {lim:.3g}); {ba} → {bb}"
            rep.check(f"{key}:{n}", ok, msg, level)
    rep.metrics["khong_gian"] = per
    # kích thước: bắt buộc ở mọi chế độ
    na, nb = len(pa["kich_thuoc"]), len(pb["kich_thuoc"])
    rep.check("so_kich_thuoc", na == nb, f"{na} → {nb}")
    va, vb = _dim_values(pa), _dim_values(pb)
    rows = _diff_counter(va, vb)
    rep.check("tri_so_kich_thuoc", not rows, _fmt([(f"{k[0]} {k[1]}", x, y) for k, x, y in rows]), "can_duyet")
    # layer, block, chữ, kiểu
    la = Counter({n: v["so_entity"] for n, v in pa["layer"].items() if v["so_entity"]})
    lb = Counter({n: v["so_entity"] for n, v in pb["layer"].items() if v["so_entity"]})
    rep.check("layer", not _diff_counter(la, lb), _fmt(_diff_counter(la, lb)), soft)
    ba = Counter({b["ten"]: b["so_lan_chen"] for b in pa["block"] if b["so_lan_chen"]})
    bb = Counter({b["ten"]: b["so_lan_chen"] for b in pb["block"] if b["so_lan_chen"]})
    rep.check("block", not _diff_counter(ba, bb), _fmt(_diff_counter(ba, bb)), soft)
    ca = Counter({normalize_text(t): n for t, n in pa["chu"]["noi_dung"]})
    cb = Counter({normalize_text(t): n for t, n in pb["chu"]["noi_dung"]})
    rep.check("noi_dung_chu", not _diff_counter(ca, cb), _fmt(_diff_counter(ca, cb), 8), soft)
    if strict:
        _definitions(rep, pa, pb, mode == "chep")
    rep.metrics.update({"kich_thuoc": {"nguon": na, "dich": nb},
                        "phan_loai": {"nguon": pa["phan_loai"], "dich": pb["phan_loai"]}})
    if rep.status != "pass":
        rep.next_actions.append("Mở hai bản vẽ cạnh nhau (hoặc so ảnh xem trước) ở các mục lệch trước khi kết luận.")
    return rep


def _defs(pr):
    """{loại: {tên: đang dùng}} cho các bảng định nghĩa của hồ sơ."""
    return {"block": {b["ten"]: bool(b["so_lan_chen"]) for b in pr["block"] if not b["xref"]},
            "layer": {n: bool(v["so_entity"]) for n, v in pr["layer"].items()},
            "kieu_chu": {n: v.get("dang_dung", True) for n, v in pr["kieu_chu"].items()},
            "dimstyle": {n: v.get("dang_dung", True) for n, v in pr["dimstyle"].items()},
            "linetype": {n: False for n in pr.get("linetype", [])}}


def _names(lst, limit=15):
    return ", ".join(lst[:limit]) + (f", … (+{len(lst) - limit})" if len(lst) > limit else "")


LABEL = {"block": "block", "layer": "layer", "kieu_chu": "kiểu chữ", "dimstyle": "dimstyle", "linetype": "linetype"}


def _definitions(rep, pa, pb, full):
    """Bản sao phải còn đủ định nghĩa. full (chép nguyên): thiếu cái nào cũng là lỗi – block khung tên của file mẫu
    không được chèn vẫn là nội dung. Chép phần đang dùng: chỉ định nghĩa đang dùng là bắt buộc."""
    da, db = _defs(pa), _defs(pb)
    summary = {}
    for key, label in LABEL.items():
        have = {n.upper() for n in db[key]}
        miss = sorted((n for n in da[key] if n.upper() not in have), key=str.upper)
        used = [n for n in miss if da[key][n]]
        unused = [n for n in miss if not da[key][n]]
        summary[key] = {"nguon": len(da[key]), "dich": len(db[key]), "thieu": len(miss)}
        if key in ("kieu_chu", "dimstyle"):
            rep.check(key, not used, f"đích thiếu {label} đang dùng: {used}", "can_duyet")
        if full:
            rep.check(f"dinh_nghia_{key}", not miss,
                      f"đích thiếu {len(miss)}/{len(da[key])} {label} ({len(used)} đang dùng): {_names(miss)}")
        else:
            rep.check(f"dinh_nghia_{key}", not unused,
                      f"đích thiếu {len(unused)}/{len(da[key])} {label} không dùng (chép phần đang dùng): "
                      f"{_names(unused)}", "thong_tin")
    rep.metrics["dinh_nghia"] = summary
    sa, sb = pa["dinh_danh"].get("kich_thuoc_file"), pb["dinh_danh"].get("kich_thuoc_file")
    if sa and sb:
        rep.metrics["kich_thuoc_file"] = {"nguon": sa, "dich": sb, "ti_le": round(sb / sa, 3)}
