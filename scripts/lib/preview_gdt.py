# -*- coding: utf-8 -*-
"""Vẽ thay entity TOLERANCE (khung dung sai hình học) cho ảnh xem trước: bộ vẽ của ezdxf bỏ qua TOLERANCE nên
ảnh xem trước và chồng hình thiếu khung. Dựng lại khung bằng LINE/CIRCLE/ARC/TEXT ảo (không thêm vào bản vẽ):
ô ký hiệu vẽ bằng nét (không cần font gdt), ô dung sai và ô chuẩn bằng chữ kiểu TCVN.

Kích thước theo AutoCAD: cao chữ h = DIMTXT × DIMSCALE, chiều cao hàng 2h, ô ký hiệu vuông, ô chữ rộng
≈ 0,65h × số ký tự + 1,5h. Điểm chèn TOLERANCE là trung điểm cạnh trái của hàng đầu. Đối chiếu AutoCAD 2027
(10/12/2026): khung "độ đảo | 0,02 | A", h = 3,5 → AutoCAD 27,9 × 7, bản vẽ thay 28,9 × 7, cùng điểm chèn."""
import math

from ezdxf.entities import factory

from . import ky_hieu

CHAR_W = 0.65                     # bề rộng chữ / cao chữ (Arial) – đủ để ước lượng bề rộng ô
PAD = 1.5                         # lề hai bên chữ trong ô, × h


def _style_values(doc, e):
    ds = doc.dimstyles.get(e.dxf.get("dimstyle", "Standard")) if doc.dimstyles.has_entry(
        e.dxf.get("dimstyle", "Standard")) else None
    scale = (ds.dxf.get("dimscale", 0) if ds else 0) or doc.header.get("$DIMSCALE", 1.0) or 1.0
    h = (ds.dxf.get("dimtxt", 0) if ds else 0) or doc.header.get("$DIMTXT", 2.5)
    gap = (ds.dxf.get("dimgap", 0) if ds else 0) or doc.header.get("$DIMGAP", 0.625)
    style = (ds.dxf.get("dimtxsty", "Standard") if ds else "Standard") or "Standard"
    return h * scale, abs(gap) * scale, style


def _symbol(kind, cx, cy, s):
    """Nét của ký hiệu đặc trưng trong ô vuông cạnh s, tâm (cx, cy): [('line', p, q) | ('circle', c, r) |
    ('arc', c, r, a0, a1)]."""
    r = 0.3 * s
    L, R, B, T = cx - r, cx + r, cy - r, cy + r
    out = []
    if kind == "do_thang":
        out.append(("line", (L, cy), (R, cy)))
    elif kind == "do_phang":
        d = 0.3 * r
        out += [("line", (L, B + d), (R - d, B + d)), ("line", (R - d, B + d), (R, T - d)),
                ("line", (R, T - d), (L + d, T - d)), ("line", (L + d, T - d), (L, B + d))]
    elif kind == "do_tron":
        out.append(("circle", (cx, cy), r))
    elif kind == "do_tru":
        rr = 0.6 * r
        out += [("circle", (cx, cy), rr), ("line", (cx - rr - 0.3 * r, B), (cx + rr - 0.3 * r + 0.6 * r, T)),
                ("line", (cx - rr + 0.3 * r - 0.6 * r, B), (cx + rr + 0.3 * r, T))]
    elif kind == "bien_dang_duong":
        out.append(("arc", (cx, B), r, 0, 180))
    elif kind == "bien_dang_mat":
        out += [("arc", (cx, B), r, 0, 180), ("line", (L, B), (R, B))]
    elif kind == "song_song":
        out += [("line", (L, B), (cx - 0.2 * r, T)), ("line", (cx + 0.2 * r, B), (R, T))]
    elif kind == "vuong_goc":
        out += [("line", (L, B), (R, B)), ("line", (cx, B), (cx, T))]
    elif kind == "do_nghieng":
        out += [("line", (L, B), (R, B)), ("line", (L, B), (R, T))]
    elif kind == "vi_tri":
        out += [("circle", (cx, cy), 0.6 * r), ("line", (L, cy), (R, cy)), ("line", (cx, B), (cx, T))]
    elif kind == "dong_tam":
        out += [("circle", (cx, cy), r), ("circle", (cx, cy), 0.5 * r)]
    elif kind == "doi_xung":
        out += [("line", (L, cy), (R, cy)), ("line", (L + 0.3 * r, cy + 0.5 * r), (R - 0.3 * r, cy + 0.5 * r)),
                ("line", (L + 0.3 * r, cy - 0.5 * r), (R - 0.3 * r, cy - 0.5 * r))]
    elif kind in ("do_dao", "do_dao_toan_phan"):
        out.append(("line", (L, B), (R, T)))
        for k in range(1 if kind == "do_dao" else 2):
            ox = -0.45 * r * k
            tip = (R + ox, T + ox)
            a = math.radians(45)
            for da in (150, -150):
                ang = a + math.radians(da)
                out.append(("line", tip, (tip[0] + 0.45 * r * math.cos(ang), tip[1] + 0.45 * r * math.sin(ang))))
    return out


def virtual_entities(doc, layout):
    """Thực thể ảo thay cho mọi TOLERANCE trong layout (không thêm vào doc). Khung không đọc được thì bỏ qua."""
    out = []
    for e in layout.query("TOLERANCE"):
        frames = ky_hieu.parse_gdt(e.dxf.get("content", ""))
        if not frames:
            continue
        h, _, style = _style_values(doc, e)
        row = 2.0 * h
        x0, y_mid = e.dxf.insert[0], e.dxf.insert[1]
        attr = {"layer": e.dxf.get("layer", "0"), "color": e.dxf.get("color", 256)}

        def add(kind, **kw):
            out.append(factory.new(kind, dxfattribs=attr | kw, doc=doc))

        for i, f in enumerate(frames):
            yb, yt = y_mid - row / 2 - i * row, y_mid + row / 2 - i * row
            cells = [("ky_hieu", row)]
            tol = ("Ø" if f.get("duong_kinh") else "") + str(f.get("dung_sai", "")) + (
                f"({f['bo_tro']})" if f.get("bo_tro") else "")
            cells.append((tol, max(row, (len(tol) * CHAR_W + PAD) * h)))
            cells += [(c, max(row, (len(c) * CHAR_W + PAD) * h)) for c in f.get("chuan", [])]
            x = x0
            for text, w in cells:
                for p, q in (((x, yb), (x + w, yb)), ((x + w, yb), (x + w, yt)), ((x + w, yt), (x, yt)),
                             ((x, yt), (x, yb))):
                    add("LINE", start=p, end=q)
                if text == "ky_hieu":
                    for g in _symbol(f["dac_trung"], x + w / 2, (yb + yt) / 2, row):
                        if g[0] == "line":
                            add("LINE", start=g[1], end=g[2])
                        elif g[0] == "circle":
                            add("CIRCLE", center=g[1], radius=g[2])
                        else:
                            add("ARC", center=g[1], radius=g[2], start_angle=g[3], end_angle=g[4])
                else:
                    t = factory.new("TEXT", dxfattribs=attr | {"text": text, "height": h, "style": style}, doc=doc)
                    t.set_placement((x + w / 2, (yb + yt) / 2), align=_align_mc())
                    out.append(t)
                x += w
    return out


def _align_mc():
    from ezdxf.enums import TextEntityAlignment
    return TextEntityAlignment.MIDDLE_CENTER
