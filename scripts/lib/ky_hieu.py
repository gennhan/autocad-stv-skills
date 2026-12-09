# -*- coding: utf-8 -*-
"""Ký hiệu bản vẽ: nhám bề mặt (block có thuộc tính, TCVN 5707 – standards B03 §4) và mã khung dung sai hình học
cho entity TOLERANCE của AutoCAD (font gdt, standards B01 §3–4).

Block nhám vẽ cho h = 1 (h = chiều cao chữ số kích thước): nhánh ngắn cao 1,5h, nhánh dài 3h, góc giữa hai nhánh 60°,
đỉnh tại gốc chạm bề mặt. Chèn với tỷ lệ = h × k (k = drawing_scale)."""
import math

NHAM_BLOCKS = {"co_ban": "STV_NHAM", "cat_got": "STV_NHAM_CAT", "khong_cat": "STV_NHAM_KHONG"}

# đặc trưng → ký tự font gdt của AutoCAD
GDT = {"do_thang": "u", "do_phang": "c", "do_tron": "e", "do_tru": "g", "bien_dang_duong": "k",
       "bien_dang_mat": "d", "song_song": "f", "vuong_goc": "b", "do_nghieng": "a", "vi_tri": "j",
       "dong_tam": "r", "doi_xung": "i", "do_dao": "h", "do_dao_toan_phan": "t"}
GDT_MOD = {"M": "m", "L": "l", "P": "p"}


def nham_geometry():
    """({kiểu: (nét [(a, b)], đường tròn (tâm, r) | None)}, đỉnh nhánh ngắn, đỉnh nhánh dài) cho h = 1."""
    t60 = math.tan(math.radians(60))
    short_top = (-1.5 / t60, 1.5)          # nhánh ngắn lên trái, cao 1,5h (lệch trục đứng 30°)
    long_top = (3.0 / t60, 3.0)            # nhánh dài lên phải, cao 3h
    base = [((0.0, 0.0), short_top), ((0.0, 0.0), long_top)]
    r = 0.5                                # đường tròn tiếp xúc hai nhánh: tâm cách đỉnh r / sin 30°
    return {"co_ban": (base, None),
            "cat_got": (base + [(short_top, (1.5 / t60, 1.5))], None),     # khép tam giác: bỏ vật liệu
            "khong_cat": (base, ((0.0, r / math.sin(math.radians(30))), r))}, short_top, long_top


def nham_value_point():
    """Điểm đặt trị số nhám (căn trái-dưới): trên nhánh ngắn, trái nhánh dài [KN, theo cách ghi TCVN 5707:1993]."""
    _, short_top, _ = nham_geometry()
    return (short_top[0], 1.5 + 0.35)


def gdt_content(frames):
    """Nội dung TOLERANCE: [{'dac_trung': 'song_song', 'dung_sai': '0,05', 'duong_kinh': False,
    'bo_tro': 'M', 'chuan': ['A', 'B']}] → '{\\Fgdt;f}%%v0,05%%vA' (nhiều khung nối '^J')."""
    lines = []
    for f in frames:
        code = GDT.get(f.get("dac_trung"))
        if code is None:
            raise ValueError(f"đặc trưng dung sai không hỗ trợ: {f.get('dac_trung')!r} (có {', '.join(GDT)})")
        tol = ("{\\Fgdt;n}" if f.get("duong_kinh") else "") + str(f.get("dung_sai", ""))
        if f.get("bo_tro"):
            tol += "{\\Fgdt;%s}" % GDT_MOD[f["bo_tro"]]
        parts = ["{\\Fgdt;%s}" % code, tol] + [str(c) for c in f.get("chuan", [])]
        lines.append("%%v".join(parts))
    return "^J".join(lines)


# ---------------------------------------------------------------- block nhám

def ensure_nham_dxf(doc, kieu, text_style="TCVN", layer="Kich thuoc"):
    from ezdxf.enums import TextEntityAlignment
    name = NHAM_BLOCKS[kieu]
    if name in doc.blocks:
        return name
    geo, _, long_top = nham_geometry()
    lines, circ = geo[kieu]
    b = doc.blocks.new(name, base_point=(0, 0))
    for a, c in lines:
        b.add_line(a, c, dxfattribs={"layer": layer})
    if circ:
        b.add_circle(circ[0], circ[1], dxfattribs={"layer": layer})
    ad = b.add_attdef("RA", nham_value_point(), "", dxfattribs={"layer": layer, "style": text_style, "height": 1.0,
                                                                 "prompt": "Trị số nhám (Ra không ghi chữ; Rz40…)"})
    ad.set_placement(nham_value_point(), align=TextEntityAlignment.BOTTOM_LEFT)
    return name


def ensure_nham_com(doc, kieu, text_style="TCVN", layer="Kich thuoc"):
    from .acad_link import com_retry, point
    name = NHAM_BLOCKS[kieu]
    try:
        doc.Blocks.Item(name)
        return name
    except Exception:
        pass
    geo, _, _ = nham_geometry()
    lines, circ = geo[kieu]
    b = com_retry(lambda: doc.Blocks.Add(point((0, 0)), name))
    for a, c in lines:
        com_retry(lambda a=a, c=c: b.AddLine(point(a), point(c))).Layer = layer
    if circ:
        com_retry(lambda: b.AddCircle(point(circ[0]), circ[1])).Layer = layer
    at = com_retry(lambda: b.AddAttribute(1.0, 0, "Trị số nhám", point(nham_value_point()), "RA", ""))
    at.StyleName = text_style
    at.Layer = layer
    return name
