# -*- coding: utf-8 -*-
"""Bảng kê (TCVN 3824, standards C09 §6) dựng thành entity spec (line, text) – không phụ thuộc backend.

- tren_ban_ve(): bảng kê đặt sát trên khung tên của bản vẽ lắp; tiêu đề ở dưới, vị trí tăng dần từ dưới lên.
- to_rieng(): bảng kê trên các tờ A4 riêng (khung tên BK), tự sang tờ khi hết hàng; mỗi tờ một khung.
Mẫu cột ở data/bang_ke.json. Chữ dài tự co (width_factor) cho vừa ô."""
from . import chu, config, khung

LAYER_DAM, LAYER_MANH, LAYER_CHU = "Khung ten", "Net manh", "Chu"


def _cfg(kind):
    return config.load_data("bang_ke.json")[kind]


def _line(a, b, layer):
    return {"type": "line", "start": [round(a[0], 4), round(a[1], 4)], "end": [round(b[0], 4), round(b[1], 4)],
            "layer": layer}


def _cell_text(txt, x0, x1, y0, y1, h, can, k):
    """Chữ trong ô [x0, x1] × [y0, y1] (model), cao h × k, căn trái (lề 1 mm) hoặc giữa; co cho vừa ô."""
    txt = str(txt)
    room = (x1 - x0) / k - 2.0
    wf = chu.fit_factor(txt, h, room)
    cy = (y0 + y1) / 2
    e = {"type": "text", "text": txt, "height": round(h * k, 4), "layer": LAYER_CHU}
    if can == "giua":
        e.update(point=[round((x0 + x1) / 2, 4), round(cy, 4)], align="giua")
    else:
        e.update(point=[round(x0 + 1.0 * k, 4), round(cy, 4)], align="trai_giua")
    if wf < 0.999:
        e["width_factor"] = round(wf, 3)
    return e


def _grid(cols, x_right, y_rows, k, header_row, header_h, header_text_h):
    """Nét lưới: cột tính từ mép phải; y_rows = các cao độ đường ngang (model) từ dưới lên."""
    W = sum(c["rong"] for c in cols) * k
    x_left = x_right - W
    ents = []
    y0, y1 = min(y_rows), max(y_rows)
    for y in y_rows:
        thick = y in (y0, y1) or y in header_row
        ents.append(_line((x_left, y), (x_right, y), LAYER_DAM if thick else LAYER_MANH))
    x = x_left
    xs = [x]
    for c in cols:
        x += c["rong"] * k
        xs.append(x)
    for x in xs:
        ents.append(_line((x, y0), (x, y1), LAYER_DAM))
    return ents, xs


def tren_ban_ve(rows, khung_info, scale=1.0, mau=None):
    """Bảng kê trên khung tên. khung_info = lib.khung.frame_info(...) (model). rows: [{'vi_tri', 'ky_hieu', 'ten',
    'so_luong', 'vat_lieu', 'ghi_chu'}] theo thứ tự vị trí (hàng 1 sát tiêu đề)."""
    c = mau or _cfg("tren_ban_ve")
    k = float(scale)
    cols = c["cot"]
    x_right = khung_info["khung_ten"][2]
    y = khung_info["khung_ten"][3]
    ys = [y, y + c["cao_tieu_de"] * k]
    for _ in rows:
        ys.append(ys[-1] + c["cao_hang"] * k)
    ents, xs = _grid(cols, x_right, ys, k, {ys[1]}, c["cao_tieu_de"], c["cao_chu_tieu_de"])
    for i, col in enumerate(cols):
        ents.append(_cell_text(col["tieu_de"], xs[i], xs[i + 1], ys[0], ys[1], c["cao_chu_tieu_de"], "giua", k))
    for r, row in enumerate(rows):
        for i, col in enumerate(cols):
            v = row.get(col["khoa"])
            if v not in (None, ""):
                ents.append(_cell_text(v, xs[i], xs[i + 1], ys[r + 1], ys[r + 2], c["cao_chu"], col["can"], k))
    top = ys[-1]
    return ents, {"tren_cung": top, "so_hang": len(rows), "rong": round(xs[-1] - xs[0], 3)}


def sap_xep_phan(rows):
    """Chèn hàng tiêu đề phần theo thứ tự TCVN 3824 (hàng có khóa 'phan' của từng chi tiết)."""
    order = _cfg("to_rieng")["thu_tu_phan"]
    groups = {}
    for r in rows:
        groups.setdefault(r.get("phan") or "", []).append(r)
    out = []
    for p in order + [g for g in groups if g not in order]:
        if p not in groups:
            continue
        if p:
            out.append({"_tieu_de_phan": p})
        out.extend(groups[p])
    return out


def to_rieng(rows, info=None, gap=20.0, kho="A4", mau_kt="BK"):
    """Bảng kê trên tờ riêng (A4 đứng, khung tên BK). Trả (entities, [khung]) – khung đặt cạnh nhau theo trục X,
    thuộc tính TO / SO_TO đánh tự động; info: thuộc tính chung (KY_HIEU, TEN…)."""
    c = _cfg("to_rieng")
    cols = c["cot"]
    W, H, le = khung.paper(kho)
    tb_h = khung.title_spec(mau_kt)[1]
    body = sap_xep_phan(rows) if any(r.get("phan") for r in rows) else list(rows)
    per = int((H - le["tren"] - le["duoi"] - tb_h - c["cao_tieu_de"]) // c["cao_hang"])
    pages = [body[i:i + per] for i in range(0, len(body), per)] or [[]]
    ents, frames = [], []
    for n, page in enumerate(pages):
        ox = n * (W + gap)
        x_right = ox + W - le["phai"]
        y_top = H - le["tren"]
        ys = [y_top, y_top - c["cao_tieu_de"]]
        for _ in range(per):
            ys.append(ys[-1] - c["cao_hang"])
        ys_sorted = sorted(ys)
        g, xs = _grid(cols, x_right, ys_sorted, 1.0, {ys[1]}, c["cao_tieu_de"], c["cao_chu_tieu_de"])
        ents += g
        for i, col in enumerate(cols):
            ents.append(_cell_text(col["tieu_de"], xs[i], xs[i + 1], ys[1], ys[0], c["cao_chu_tieu_de"], "giua", 1.0))
        for r, row in enumerate(page):
            y1, y0 = ys[r + 1], ys[r + 2]
            if "_tieu_de_phan" in row:
                i = next(j for j, col in enumerate(cols) if col["khoa"] == "ten")
                t = _cell_text(row["_tieu_de_phan"], xs[i], xs[i + 1], y0, y1, c["cao_chu"], "giua", 1.0)
                ents.append(t)
                half = chu.width(t["text"], c["cao_chu"]) * t.get("width_factor", 1.0) / 2
                cx, ly = (xs[i] + xs[i + 1]) / 2, y0 + 1.0
                ents.append(_line((cx - half, ly), (cx + half, ly), LAYER_CHU))   # gạch chân tiêu đề phần
                continue
            for i, col in enumerate(cols):
                v = row.get(col["khoa"])
                if v not in (None, ""):
                    ents.append(_cell_text(v, xs[i], xs[i + 1], y0, y1, c["cao_chu"], col["can"], 1.0))
        vals = dict(info or {})
        vals.update({"TO": str(n + 1), "SO_TO": str(len(pages))})
        frames.append({"kho": kho, "mau": mau_kt, "goc": [ox, 0.0], "thuoc_tinh": vals})
    return ents, frames
