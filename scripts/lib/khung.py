# -*- coding: utf-8 -*-
"""Khung bản vẽ A0–A4 và khung tên có thuộc tính theo mẫu cơ quan (data/khung_mau.json).

Mỗi khổ là một block khung (gốc = góc dưới-phải tờ giấy; nét xén trên layer không in, nét khung trên Khung ten),
khung tên là block riêng (gốc = góc dưới-phải khung tên) có ATTDEF, chèn ở góc dưới-phải khung. Chèn theo tỷ lệ
k của bản vẽ (model = tờ × k) để STVPlot nhận khung theo tên block và tự chọn khổ theo tỷ lệ chèn.
Hai nơi dựng: ezdxf (DXF) và AutoCAD COM."""
import re
import unicodedata

from . import config

LAYER_DAM, LAYER_MANH, LAYER_XEN = "Khung ten", "Net manh", "Phu tro"

# khóa khung tên đọc từ PDF (pdf/title_block.py) → tag thuộc tính
TITLE_KEYS = {"ten": "TEN", "ky_hieu": "KY_HIEU", "vat_lieu": "VAT_LIEU", "ty_le": "TY_LE", "khoi_luong": "KHOI_LUONG",
              "to_so": "TO", "so_to": "SO_TO", "san_pham": "SAN_PHAM", "don_vi": "CO_QUAN", "co_quan": "CO_QUAN"}


def data():
    return config.load_data("khung_mau.json")


def paper(kho):
    """(rộng, cao, lề) của khổ."""
    d = data()["kho_giay"]
    k = str(kho).upper()
    if k not in d:
        raise ValueError(f"Khổ giấy không hỗ trợ: {kho} (có A0–A4)")
    return float(d[k]["rong"]), float(d[k]["cao"]), d["le"]


def block_names(kho, mau):
    n = data()["ten_block"]
    return n["khung"][str(kho).upper()], n["khung_ten"][mau]


def default_mau(kho):
    return data()["khung_mac_dinh"].get(str(kho).upper(), "TK")


def plain(mtext):
    """Bỏ mã định dạng MTEXT: '\\pxqc;{\\W0.75;\\T0.9;HỌC VIỆN}' → 'HỌC VIỆN'."""
    s = re.sub(r"\\[pP][^;]*;", "", mtext or "")
    s = re.sub(r"\\[WTHQACFfLlOoKk][^;]*;", "", s)
    return s.replace("{", "").replace("}", "").replace("\\P", " ").strip()


def _norm(s):
    s = unicodedata.normalize("NFD", (s or "").lower())
    return re.sub(r"[^a-z0-9]", "", "".join(c for c in s if not unicodedata.combining(c)).replace("đ", "d"))


def _same_role(a, b):
    """'K.T.T.C' ~ 'KTTC'; 'Vẽ' ~ 'Người vẽ' (một bên là đuôi của bên kia)."""
    x, y = _norm(a), _norm(b)
    return bool(x and y) and (x == y or (min(len(x), len(y)) >= 2 and (x.endswith(y) or y.endswith(x))))


def title_spec(mau):
    """(rộng, cao, nét, nhãn, thuộc tính) của khung tên; nét/nhãn từ phần 'nguon' (trích từ DWG mẫu)."""
    d = data()
    src = d["nguon"].get("khung_ten", {}).get(mau)
    if not src:
        raise RuntimeError(f"Chưa trích khung tên {mau}: chạy scripts/tao_khung.py --trich <thư mục mẫu>")
    return src["rong"], src["cao"], src["net"], src["nhan"], d["khung_ten"][mau]["thuoc_tinh"], \
        src.get("mac_dinh_tu_mau", {})


def defaults(mau):
    """Giá trị mặc định của thuộc tính: mẫu → config (co_quan, khung_ten_mac_dinh)."""
    *_, from_tpl = title_spec(mau)
    out = {k: plain(v) for k, v in from_tpl.items()}
    site = config.site()
    co = site.get("co_quan", {}).get("ten_hien_thi_khung_ten")
    if co and not co.startswith("<"):
        out["CO_QUAN"] = co
    out.update({k: plain(v) for k, v in site.get("khung_ten_mac_dinh", {}).get(mau, {}).items()})
    return out


def values_from_title(title, mau):
    """Giá trị thuộc tính từ khung tên đọc được (khóa ten, ky_hieu…, chu_ky {chức danh: họ tên})."""
    attrs = {a["tag"] for a in title_spec(mau)[4]}
    out = {}
    for k, v in (title or {}).items():
        tag = TITLE_KEYS.get(k)
        if tag in attrs and v not in (None, "") and not isinstance(v, dict):
            out[tag] = str(v)
    rows_dy = (title or {}).get("chu_ky_hang") or []
    cells = {a["tag"]: a["o"] for a in title_spec(mau)[4]}
    placed = False
    if rows_dy:
        # đúng hàng như bản gốc: hàng CHUC_DANH_i có ô chứa cao độ dòng chữ
        for r in rows_dy:
            i = next((t.rsplit("_", 1)[1] for t, o in cells.items()
                      if t.startswith("CHUC_DANH_") and o[1] <= r["dy"] < o[3]), None)
            if i is None:
                break
            out[f"CHUC_DANH_{i}"], out[f"HO_TEN_{i}"] = r["chuc_danh"], r["ho_ten"]
        else:
            placed = True
    sig = (title or {}).get("chu_ky") or {}
    if sig and not placed:
        for t in [t for t in out if t.startswith(("CHUC_DANH_", "HO_TEN_"))]:
            out.pop(t)
        d = defaults(mau)
        rows = sorted(int(t.rsplit("_", 1)[1]) for t in attrs if t.startswith("CHUC_DANH_"))
        free = list(rows)
        for role, name in sig.items():
            i = next((i for i in rows if _same_role(d.get(f"CHUC_DANH_{i}"), role) and i in free), None)
            if i is None or i not in free:
                i = free[0] if free else None
            if i is None:
                break
            free.remove(i)
            out[f"CHUC_DANH_{i}"] = role
            out[f"HO_TEN_{i}"] = name
    return out


def _attr_place(a, w):
    """Điểm đặt thuộc tính (hệ block, gốc góc dưới-phải: x âm) và kiểu căn."""
    x0, y0, x1, y1 = a["o"]
    cy = (y0 + y1) / 2
    if a.get("can") == "trai":
        return (x0 + 1.0 - w, cy), "trai"
    return ((x0 + x1) / 2 - w, cy), "giua"


# ---------------------------------------------------------------- ezdxf

def ensure_blocks_dxf(doc, kho, mau, text_style="TCVN"):
    """Tạo (nếu chưa có) block khung của khổ và block khung tên. Trả (tên khung, tên khung tên)."""
    from ezdxf.enums import TextEntityAlignment
    bn_frame, bn_tb = block_names(kho, mau)
    W, H, le = paper(kho)
    if bn_frame not in doc.blocks:
        b = doc.blocks.new(bn_frame, base_point=(0, 0))
        b.add_lwpolyline([(-W, 0), (0, 0), (0, H), (-W, H)], close=True, dxfattribs={"layer": LAYER_XEN})
        b.add_lwpolyline([(-W + le["trai"], le["duoi"]), (-le["phai"], le["duoi"]), (-le["phai"], H - le["tren"]),
                          (-W + le["trai"], H - le["tren"])], close=True, dxfattribs={"layer": LAYER_DAM})
    if bn_tb not in doc.blocks:
        w, h, lines, labels, attrs, _ = title_spec(mau)
        dflt = defaults(mau)
        b = doc.blocks.new(bn_tb, base_point=(0, 0))
        for x1, y1, x2, y2, kind in lines:
            b.add_line((x1 - w, y1), (x2 - w, y2), dxfattribs={"layer": LAYER_DAM if kind == "dam" else LAYER_MANH})
        for t in labels:
            m = b.add_mtext(t["chu"], dxfattribs={"layer": LAYER_DAM, "style": text_style, "char_height": t["cao"],
                                                  "insert": (t["chen"][0] - w, t["chen"][1]),
                                                  "attachment_point": t.get("can", 1)})
            if t.get("rong_hop"):
                m.dxf.width = t["rong_hop"]
        for a in attrs:
            (px, py), can = _attr_place(a, w)
            ad = b.add_attdef(a["tag"], (px, py), dflt.get(a["tag"], ""),
                              dxfattribs={"layer": LAYER_DAM, "style": text_style, "height": a["cao"],
                                          "prompt": a["prompt"], "width": a.get("rong_chu", 1.0)})
            ad.set_placement((px, py), align=TextEntityAlignment.MIDDLE_CENTER if can == "giua"
                             else TextEntityAlignment.MIDDLE_LEFT)
    return bn_frame, bn_tb


def insert_values(mau, values, use_defaults=True):
    """Giá trị gán cho mọi thuộc tính. use_defaults=False (dựng lại tài liệu có sẵn, W1): ô không có giá trị để
    trống – không điền chức danh/họ tên/cơ quan mặc định của máy vào bản vẽ của người khác."""
    vals = defaults(mau) if use_defaults else {}
    vals.update({k: str(v) for k, v in (values or {}).items() if v not in (None, "")})
    return {a["tag"]: vals.get(a["tag"], "") for a in title_spec(mau)[4]}


def fit_widths(mau, vals):
    """{tag: hệ số rộng chữ} để mỗi giá trị vừa ô (chừa 1 mm mỗi bên), không vượt rong_chu của ô."""
    from . import chu
    out = {}
    for a in title_spec(mau)[4]:
        v = vals.get(a["tag"], "")
        room = a["o"][2] - a["o"][0] - 2.0
        out[a["tag"]] = round(chu.fit_factor(v, a["cao"], room, a.get("rong_chu", 1.0)), 3) if v else             a.get("rong_chu", 1.0)
    return out


def insert_dxf(layout, kho, mau=None, origin=(0.0, 0.0), scale=1.0, values=None, text_style="TCVN",
               use_defaults=True):
    """Chèn khung + khung tên: origin = góc dưới-trái tờ giấy (model), scale = k. Trả thông tin khung (model)."""
    mau = mau or default_mau(kho)
    doc = layout.doc
    bn_frame, bn_tb = ensure_blocks_dxf(doc, kho, mau, text_style)
    W, H, le = paper(kho)
    k = float(scale)
    ox, oy = origin
    layout.add_blockref(bn_frame, (ox + W * k, oy), dxfattribs={"layer": LAYER_DAM, "xscale": k, "yscale": k})
    tb_pt = (ox + (W - le["phai"]) * k, oy + le["duoi"] * k)
    ref = layout.add_blockref(bn_tb, tb_pt, dxfattribs={"layer": LAYER_DAM, "xscale": k, "yscale": k})
    vals = insert_values(mau, values, use_defaults)
    ref.add_auto_attribs(vals)
    wf = fit_widths(mau, vals)
    for att in ref.attribs:
        att.dxf.width = wf.get(att.dxf.tag, 1.0)
    return frame_info(kho, mau, origin, k)


def frame_info(kho, mau, origin, k):
    W, H, le = paper(kho)
    w, h = title_spec(mau)[:2]
    ox, oy = origin
    return {"kho": kho, "mau": mau, "ty_le_chen": k,
            "giay": [ox, oy, ox + W * k, oy + H * k],
            "khung": [ox + le["trai"] * k, oy + le["duoi"] * k, ox + (W - le["phai"]) * k, oy + (H - le["tren"]) * k],
            "khung_ten": [ox + (W - le["phai"] - w) * k, oy + le["duoi"] * k, ox + (W - le["phai"]) * k,
                          oy + (le["duoi"] + h) * k]}


# ---------------------------------------------------------------- AutoCAD COM

def ensure_blocks_com(doc, kho, mau, text_style="TCVN"):
    from .acad_link import com_retry, doubles, point
    bn_frame, bn_tb = block_names(kho, mau)
    W, H, le = paper(kho)
    blocks = doc.Blocks

    def exists(name):
        try:
            blocks.Item(name)
            return True
        except Exception:
            return False

    if not exists(bn_frame):
        b = com_retry(lambda: blocks.Add(point((0, 0)), bn_frame))
        for pts, lay in (([-W, 0, 0, 0, 0, H, -W, H], LAYER_XEN),
                         ([-W + le["trai"], le["duoi"], -le["phai"], le["duoi"], -le["phai"], H - le["tren"],
                           -W + le["trai"], H - le["tren"]], LAYER_DAM)):
            pl = com_retry(lambda pts=pts: b.AddLightWeightPolyline(doubles(pts)))
            pl.Closed = True
            pl.Layer = lay
    if not exists(bn_tb):
        w, h, lines, labels, attrs, _ = title_spec(mau)
        dflt = defaults(mau)
        b = com_retry(lambda: blocks.Add(point((0, 0)), bn_tb))
        for x1, y1, x2, y2, kind in lines:
            ln = com_retry(lambda: b.AddLine(point((x1 - w, y1)), point((x2 - w, y2))))
            ln.Layer = LAYER_DAM if kind == "dam" else LAYER_MANH
        for t in labels:
            m = com_retry(lambda t=t: b.AddMText(point((t["chen"][0] - w, t["chen"][1])), float(t.get("rong_hop") or 0),
                                                 t["chu"]))
            m.AttachmentPoint = int(t.get("can", 1))
            m.Height = float(t["cao"])
            m.StyleName = text_style
            m.Layer = LAYER_DAM
        for a in attrs:
            (px, py), can = _attr_place(a, w)
            at = com_retry(lambda a=a, px=px, py=py: b.AddAttribute(float(a["cao"]), 0, a["prompt"],
                                                                    point((px, py)), a["tag"], dflt.get(a["tag"], "")))
            at.StyleName = text_style
            at.Layer = LAYER_DAM
            at.ScaleFactor = float(a.get("rong_chu", 1.0))
            at.Alignment = 10 if can == "giua" else 9          # acAlignmentMiddleCenter | acAlignmentMiddleLeft
            at.TextAlignmentPoint = point((px, py))
    return bn_frame, bn_tb


def insert_com(doc, kho, mau=None, origin=(0.0, 0.0), scale=1.0, values=None, text_style="TCVN",
               use_defaults=True):
    from .acad_link import com_attr, com_retry, point
    mau = mau or default_mau(kho)
    bn_frame, bn_tb = ensure_blocks_com(doc, kho, mau, text_style)
    W, H, le = paper(kho)
    k = float(scale)
    ox, oy = origin
    ms = doc.ModelSpace
    fr = com_retry(lambda: ms.InsertBlock(point((ox + W * k, oy)), bn_frame, k, k, k, 0.0))
    fr.Layer = LAYER_DAM
    tb = com_retry(lambda: ms.InsertBlock(point((ox + (W - le["phai"]) * k, oy + le["duoi"] * k)), bn_tb, k, k, k, 0.0))
    tb.Layer = LAYER_DAM
    vals = insert_values(mau, values, use_defaults)
    wf = fit_widths(mau, vals)
    for att in tb.GetAttributes():
        tag = com_attr(att, "TagString")
        if tag in vals:
            att.TextString = vals[tag]
            att.ScaleFactor = wf.get(tag, 1.0)
    return frame_info(kho, mau, origin, k)
