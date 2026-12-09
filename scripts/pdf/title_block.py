# -*- coding: utf-8 -*-
"""Đọc khung tên tự động: theo nhãn ô (Tỉ lệ, Khối lượng, Tờ số…) rồi theo vị trí ô tính từ góc dưới-phải.
Bảng ô ở data/pdf_w1.json. Mỗi trường ghi nguồn ('nhan' | 'vi_tri' | 'meta') để báo độ tin cậy."""
import re
import unicodedata

from lib import config


def _norm(s):
    s = unicodedata.normalize("NFC", s or "").lower().strip().rstrip(":").strip()
    return re.sub(r"\s+", " ", s)


def _cfg():
    return config.load_data("pdf_w1.json")["khung_ten"]


def read(S):
    """dict trường khung tên + '_nguon' + '_chu' (danh sách chữ trong khung tên, tọa độ tương đối)."""
    cfg = _cfg()
    x1, y1 = S.tb[2], S.tb[3]
    items = []
    for t in S.texts:
        c = t.center
        if S.tb[0] - 0.3 <= c[0] <= x1 + 0.3 and S.tb[1] - 0.3 <= c[1] <= y1 + 0.3:
            items.append({"t": t, "chu": t.text.strip(), "dx": float(x1 - c[0]), "dy": float(y1 - c[1]),
                          "co": float(t.size)})
    out, src, used = {}, {}, set()
    label_of = {}
    for key, names in cfg["nhan"].items():
        for it in items:
            if _norm(it["chu"]) in names:
                label_of[id(it)] = key
    labels = [it for it in items if id(it) in label_of]
    used |= {id(it) for it in labels}
    # 1) theo nhãn: "Tờ số: 1" cùng chữ; hoặc giá trị ngay dưới nhãn (cùng cột), hoặc ngay bên phải
    for it in items:
        m = re.match(r"^(.*?):\s*(\S.*)$", it["chu"])
        if m and _norm(m.group(1)) in sum(cfg["nhan"].values(), []):
            key = next(k for k, v in cfg["nhan"].items() if _norm(m.group(1)) in v)
            out[key], src[key] = m.group(2).strip(), "nhan"
            used.add(id(it))
    for lb in labels:
        key = label_of[id(lb)]
        if key in out:
            continue
        # nhãn có dấu ':' ("Tờ số:") thì giá trị cùng hàng bên phải; không thì ngay dưới, cùng cột, cùng ô
        cands = [] if lb["chu"].endswith(":") else [
            it for it in items if id(it) not in used and abs(it["dx"] - lb["dx"]) < 9 and 2.5 < lb["dy"] - it["dy"] < 12]
        cands += [it for it in items if id(it) not in used and abs(it["dy"] - lb["dy"]) < 1.2
                  and 0 < lb["dx"] - it["dx"] < 25]
        if key != "vat_lieu":
            cands = [it for it in cands if len(it["chu"]) <= 12]
        if cands:
            v = min(cands, key=lambda it: abs(it["dx"] - lb["dx"]) + abs(lb["dy"] - it["dy"]))
            out[key], src[key] = v["chu"], "nhan"
            used.add(id(v))
    # 2) chữ ký: chức danh (cột trái) – họ tên cùng hàng
    ck = cfg["chu_ky"]
    left = sorted([it for it in items if id(it) not in used and ck["dx"][0] <= it["dx"] <= ck["dx"][1]
                   and ck["dy"][0] <= it["dy"] <= ck["dy"][1]], key=lambda it: -it["dx"])
    sig, rows = {}, []
    for a in left:
        if id(a) in used:
            continue
        mates = [b for b in left if b is not a and id(b) not in used and abs(b["dy"] - a["dy"]) < 1.2
                 and b["dx"] < a["dx"] - 5]
        if mates:
            b = max(mates, key=lambda b: b["dx"])
            sig[a["chu"]] = b["chu"]
            rows.append({"chuc_danh": a["chu"], "ho_ten": b["chu"], "dy": round(a["dy"], 2)})
            used |= {id(a), id(b)}
    if sig:
        out["chu_ky"], src["chu_ky"] = sig, "vi_tri"
        out["chu_ky_hang"] = sorted(rows, key=lambda r: -r["dy"])     # dy: cao độ dòng tính từ đáy khung tên
    # 3) theo vị trí ô
    for key, o in cfg["o"].items():
        if key in out:
            continue
        cands = [it for it in items if id(it) not in used and o["dx"][0] <= it["dx"] <= o["dx"][1]
                 and o["dy"][0] <= it["dy"] <= o["dy"][1]]
        if "mau" in o:
            cands = [it for it in cands if re.match(o["mau"], it["chu"])]
        if o.get("can_dau_cham"):
            cands = [it for it in cands if "." in it["chu"] or "-" in it["chu"]]
        if not cands:
            continue
        if o.get("khong_phai") or key in ("ten", "vat_lieu", "don_vi"):
            cands.sort(key=lambda it: (-it["dy"], -it["dx"]))      # đọc từ trên xuống
            val = " ".join(it["chu"] for it in cands)
            used |= {id(it) for it in cands}
        else:
            best = max(cands, key=lambda it: (len(it["chu"]), it["co"]))
            val = best["chu"]
            used.add(id(best))
        out[key], src[key] = val, "vi_tri"
    ky = str(out.get("ky_hieu", ""))
    if ky.upper().endswith(".BL"):
        out.setdefault("loai", "cum_lap")
    out["_nguon"] = src
    out["_chu"] = [{"chu": it["chu"], "dx_phai": round(it["dx"], 1), "dy_duoi": round(it["dy"], 1),
                    "co": round(it["co"], 2), "da_dung": id(it) in used} for it in items]
    return out
