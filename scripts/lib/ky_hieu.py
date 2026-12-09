# -*- coding: utf-8 -*-
"""Ký hiệu bản vẽ: nhám bề mặt (block có thuộc tính, TCVN 5707 – standards B03 §4) và mã khung dung sai hình học
cho entity TOLERANCE của AutoCAD (font gdt, standards B01 §3–4).

Block nhám vẽ cho h = 1 (h = chiều cao chữ số kích thước): nhánh ngắn cao 1,5h, nhánh dài 3h, góc giữa hai nhánh 60°,
đỉnh tại gốc chạm bề mặt. Chèn với tỷ lệ = h × k (k = drawing_scale)."""
import math

NHAM_BLOCKS = {"co_ban": "STV_NHAM", "cat_got": "STV_NHAM_CAT", "khong_cat": "STV_NHAM_KHONG"}
NHAM_NGOAC = "STV_NHAM_NGOAC"       # "(√)" của nhám chung góc trên phải (B03 §5 mục 5)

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
    """Điểm đặt trị số nhám, căn PHẢI tại chân chữ: trên nhánh ngắn, sát trái nhánh dài (vị trí A, B03 §4).
    Căn phải nên trị số dài bao nhiêu cũng lùi sang trái, không đè nhánh dài [KN, khe 0,35h / 0,15h]."""
    y = 1.5 + 0.35
    return (y / math.tan(math.radians(60)) - 0.15, y)


def nham_ngoac_geometry():
    """(nét, cung) của "(√)" cho h = 1, gốc tại đỉnh ký hiệu chính: ngoặc là cung (không phụ thuộc font),
    cao 3,5h ôm ký hiệu cơ bản cùng cỡ ký hiệu chính (B03 §5 mục 5). Cung: (tâm, r, góc đầu, góc cuối).
    Bề rộng toàn cụm tính từ đỉnh ký hiệu chính: nham_chung_rong() [KN: khe 1h, ngoặc cách √ 0,5h]."""
    t60 = math.tan(math.radians(60))
    long_x = 3.0 / t60                          # mép phải ký hiệu chính
    r = 3.5                                     # cung ±30° có dây = r = 3,5h
    sag = r * (1 - math.cos(math.radians(30)))
    x0 = long_x + 1.0                           # mép trái ngoặc trái
    tip = x0 + sag + 0.5 + 1.5 / t60            # đỉnh √ trong ngoặc
    right_end = tip + long_x + 0.5              # đầu mút ngoặc phải
    cx_r = right_end - r * math.cos(math.radians(30))
    lines = [((tip, 0.0), (tip - 1.5 / t60, 1.5)), ((tip, 0.0), (tip + long_x, 3.0))]
    arcs = [((x0 + r, 1.5), r, 150.0, 210.0), ((cx_r, 1.5), r, 330.0, 30.0)]
    return lines, arcs


def nham_chung_rong():
    """Mép phải của "(√)" tính từ đỉnh ký hiệu chính, đơn vị h."""
    _, arcs = nham_ngoac_geometry()
    (cx, _), r, _, _ = arcs[1]
    return cx + r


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


def parse_gdt(content):
    """Ngược của gdt_content: nội dung TOLERANCE → frames, hoặc None khi có ký hiệu không nhận ra."""
    import re
    inv = {v: k for k, v in GDT.items()}
    inv_mod = {v: k for k, v in GDT_MOD.items()}
    font = re.compile(r"\{\\Fgdt;(\w)\}")
    dia = "{\\Fgdt;n}"
    frames = []
    for line in (content or "").split("^J"):
        parts = line.split("%%v")
        m = font.fullmatch(parts[0].strip())
        if not m or m.group(1) not in inv or len(parts) < 2:
            return None
        f = {"dac_trung": inv[m.group(1)]}
        tol = parts[1]
        if tol.startswith(dia):
            f["duong_kinh"] = True
            tol = tol[len(dia):]
        mods = font.findall(tol)
        if any(c not in inv_mod for c in mods):
            return None
        if mods:
            f["bo_tro"] = inv_mod[mods[0]]
        f["dung_sai"] = font.sub("", tol).strip()
        datums = [font.sub("", c).strip() for c in parts[2:]]
        if any(datums):
            f["chuan"] = [c for c in datums if c]
        frames.append(f)
    return frames or None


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
    ad.set_placement(nham_value_point(), align=TextEntityAlignment.RIGHT)
    return name


def ensure_nham_ngoac_dxf(doc, layer="Kich thuoc"):
    if NHAM_NGOAC in doc.blocks:
        return NHAM_NGOAC
    lines, arcs = nham_ngoac_geometry()
    b = doc.blocks.new(NHAM_NGOAC, base_point=(0, 0))
    for a, c in lines:
        b.add_line(a, c, dxfattribs={"layer": layer})
    for c, r, a0, a1 in arcs:
        b.add_arc(c, r, a0, a1, dxfattribs={"layer": layer})
    return NHAM_NGOAC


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
    at.Alignment = 2                                  # acAlignmentRight: căn phải tại chân chữ, như bản DXF
    at.TextAlignmentPoint = point(nham_value_point())
    return name


def ensure_nham_ngoac_com(doc, layer="Kich thuoc"):
    from .acad_link import com_retry, point
    try:
        doc.Blocks.Item(NHAM_NGOAC)
        return NHAM_NGOAC
    except Exception:
        pass
    lines, arcs = nham_ngoac_geometry()
    b = com_retry(lambda: doc.Blocks.Add(point((0, 0)), NHAM_NGOAC))
    for a, c in lines:
        com_retry(lambda a=a, c=c: b.AddLine(point(a), point(c))).Layer = layer
    for c, r, a0, a1 in arcs:
        com_retry(lambda c=c, r=r, a0=a0, a1=a1: b.AddArc(point(c), r, math.radians(a0), math.radians(a1))).Layer = layer
    return NHAM_NGOAC
