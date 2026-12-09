# -*- coding: utf-8 -*-
"""W3 – sửa bản vẽ (ezdxf doc, bản sao) theo kết quả tcvn_audit. Mỗi bước bật/tắt riêng, ghi nhật ký thay đổi.

Bước: don_vi · thiet_lap (layer/kiểu chữ/dimstyle TCVN, sửa thuộc tính layer TCVN có sẵn) · layer (chuyển đối
tượng sang layer TCVN theo ánh xạ) · bylayer · chu (TCVN3 → Unicode, kiểu chữ TCVN) · kich_thuoc (dimstyle TCVN,
dựng lại) · don_dep (chữ rỗng, nét dài 0, nét trùng, layer/kiểu chữ/dimstyle/block không dùng)."""
import re
from collections import Counter

from . import config, tcvn3, tcvn_setup
from .tcvn_audit import _has_override, _spaces, _style_font

STEPS = ("don_vi", "thiet_lap", "layer", "bylayer", "chu", "kich_thuoc", "don_dep")
OPTIONAL_STEPS = ("don_block",)      # xóa block không dùng: tắt mặc định (file mẫu thường chứa thư viện ký hiệu)


def _layer_rows(group):
    return {name: (color, ltype, lw, plot) for name, color, ltype, lw, plot in tcvn_setup.layer_rows(group)}


def fix(doc, findings, metrics, steps=STEPS, mapping=None, group=None, apply_guesses=False):
    """Sửa doc tại chỗ. mapping: {layer cũ: layer mới | None (giữ)} ghi đè gợi ý. Gợi ý loại 'suy_doan' (chỉ dựa bề
    rộng nét/loại đối tượng) chỉ áp khi apply_guesses=True hoặc có trong mapping. Trả nhật ký (Counter + ghi chú)."""
    tc = config.tcvn_cad()
    log, notes = Counter(), []
    k = float(metrics.get("ty_le_k") or 1.0)
    grp = group or metrics.get("nhom_net") or "0.5"
    ts_name, ds_name = tc["text_style"]["ten"], tc["dim_style"]["ten"]
    by_handle = {}

    def ent(h):
        if not by_handle:
            for _, sp in _spaces(doc):
                for e in sp:
                    by_handle[e.dxf.handle] = e
        return by_handle.get(h)

    if "don_vi" in steps:
        for var, val in (("$INSUNITS", 4), ("$MEASUREMENT", 1), ("$LUNITS", 2), ("$DIMDSEP", ord(","))):
            if doc.header.get(var) != val:
                doc.header[var] = val
                log["don_vi:" + var] += 1

    if "thiet_lap" in steps:
        tcvn_setup.setup_dxf(doc, grp, scale=k, force=True)
        rows = _layer_rows(grp)
        for L in list(doc.layers):
            name = next((n for n in rows if n.lower() == L.dxf.name.lower()), None)
            if name is None:
                continue
            if L.dxf.name != name:              # 'CHU' → 'Chu': đúng chữ hoa/thường của bảng TCVN
                L.rename("_stv_tam_" + name)    # ezdxf coi tên khác hoa/thường là trùng → đổi qua tên tạm
                L.rename(name)
                log["thiet_lap:doi_ten_layer"] += 1
            color, ltype, lw, plot = rows[name]
            changed = False
            for attr, val in (("color", color), ("linetype", ltype), ("lineweight", lw), ("plot", 1 if plot else 0)):
                if L.dxf.get(attr) != val:
                    L.dxf.set(attr, val)
                    changed = True
            log["thiet_lap:layer_sua_thuoc_tinh"] += changed
        log["thiet_lap:ap_thiet_lap_tcvn"] += 1

    if "layer" in steps:
        m = {old: d["layer"] for old, d in findings["layer_map"].items() if apply_guesses or not d["suy_doan"]}
        kept = sorted(old for old, d in findings["layer_map"].items()
                      if d["suy_doan"] and not apply_guesses and old not in (mapping or {}))
        m.update({k2: v for k2, v in (mapping or {}).items()})
        if kept:
            notes.append({"giu_layer_suy_doan": kept})
        m = {old: new for old, new in m.items() if new}
        for new in set(m.values()):
            if new not in doc.layers:
                doc.layers.add(new)
        for _, sp in _spaces(doc):
            for e in sp:
                new = m.get(e.dxf.get("layer"))
                if new:
                    e.dxf.layer = new
                    log["layer:doi_layer"] += 1
                    if "bylayer" in steps and _has_override(e):
                        _bylayer(e)
                        log["bylayer"] += 1
        notes.append({"anh_xa_layer": m})

    if "bylayer" in steps:
        for h in findings["override"]:
            e = ent(h)
            if e is not None and _has_override(e):
                _bylayer(e)
                log["bylayer"] += 1

    if "chu" in steps:
        for h in findings["tcvn3_text"]:
            e = ent(h)
            if e is None:
                continue
            font = _style_font(doc, e.dxf.get("style", "Standard"))
            if e.dxftype() == "MTEXT":
                e.text = _decode_mtext(e.text, font)
            else:
                e.dxf.text = tcvn3.decode(e.dxf.text, font if tcvn3.is_tcvn3_font(font) else "")
            log["chu:tcvn3_unicode"] += 1
        for _, sp in _spaces(doc):
            for e in sp:
                if e.dxftype() in ("TEXT", "MTEXT", "ATTDEF") and e.dxf.get("style", "Standard") != ts_name:
                    e.dxf.style = ts_name
                    log["chu:doi_kieu_chu"] += 1
                if e.dxftype() == "MTEXT" and re.search(r"\\f[^;]*;", e.text):
                    e.text = re.sub(r"\\f[^;]*;", "", e.text)        # bỏ mã font riêng trong MTEXT
                    log["chu:bo_ma_font_mtext"] += 1
                if e.dxftype() == "INSERT":
                    for a in e.attribs:
                        font = _style_font(doc, a.dxf.get("style", "Standard"))
                        if tcvn3.is_tcvn3_font(font) or tcvn3.looks_tcvn3(a.dxf.text):
                            a.dxf.text = tcvn3.decode(a.dxf.text, font if tcvn3.is_tcvn3_font(font) else "")
                            log["chu:thuoc_tinh_tcvn3"] += 1
                        if a.dxf.get("style", "Standard") != ts_name:
                            a.dxf.style = ts_name

    if "kich_thuoc" in steps:
        bad = 0
        for e in doc.modelspace().query("DIMENSION"):
            if e.dxf.get("dimstyle") != ds_name:
                e.dxf.dimstyle = ds_name
                log["kich_thuoc:doi_dimstyle"] += 1
            try:
                e.override().render()
                log["kich_thuoc:dung_lai"] += 1
            except Exception:
                bad += 1
        if bad:
            notes.append({"kich_thuoc_khong_dung_lai_duoc": bad})

    if "don_dep" in steps:
        for key, label in (("empty_text", "chu_rong"), ("zero_len", "net_dai_0"), ("dup_line", "net_trung")):
            for h in findings[key]:
                e = ent(h)
                if e is not None and e.is_alive:
                    e.destroy()
                    log["don_dep:" + label] += 1
        _purge(doc, log, keep_layers={l.lower() for l in tc["layers"]} | {"0", "defpoints"},
               keep_styles={ts_name, "Standard"}, keep_dims={ds_name, "Standard"}, blocks="don_block" in steps)
    # kiểm toàn vẹn sau khi sửa (tham chiếu layer/kiểu chữ/block hỏng…) – ezdxf tự sửa được thì sửa
    aud = doc.audit()
    if aud.has_errors or aud.has_fixes:
        notes.append({"ezdxf_audit": {"loi": len(aud.errors), "da_sua": len(aud.fixes),
                                      "mau": [str(x.message) for x in (aud.errors + aud.fixes)[:8]]}})
    return {"thay_doi": dict(log), "ghi_chu": notes}


def _bylayer(e):
    e.dxf.color = 256
    e.dxf.linetype = "BYLAYER"
    e.dxf.lineweight = -1


def _decode_mtext(text, font):
    """Giải mã TCVN3 phần chữ của MTEXT, giữ nguyên mã định dạng (\\P, \\f…;, {})."""
    parts = re.split(r"(\\[A-Za-z][^;\\{}]*;|\\P|[{}])", text)
    f = font if tcvn3.is_tcvn3_font(font) else ""
    return "".join(p if (p.startswith("\\") or p in "{}") else tcvn3.decode(p, f or ".VnTime") for p in parts)


def _purge(doc, log, keep_layers, keep_styles, keep_dims, blocks=False):
    """Xóa dimstyle, block, kiểu chữ, layer không còn dùng (thứ tự: dimstyle → block → kiểu chữ → layer)."""
    used_layers, used_styles, used_dims, used_blocks = set(), set(), set(), set()
    # quét MỌI block, kể cả ẩn danh (*D kích thước, *X, *U): layer/kiểu chữ chỉ dùng trong đó vẫn là đang dùng –
    # xóa nhầm để lại tham chiếu treo, AutoCAD không xuất được DXF ("Error saving the document")
    for b in doc.blocks:
        for e in b:
            used_layers.add(e.dxf.get("layer", "0").lower())
            if e.dxftype() in ("TEXT", "MTEXT", "ATTDEF"):
                used_styles.add(e.dxf.get("style", "Standard"))
            if e.dxftype() == "DIMENSION":
                used_dims.add(e.dxf.get("dimstyle", "Standard"))
            if e.dxftype() == "INSERT":
                used_blocks.add(e.dxf.name)
                for a in e.attribs:
                    used_styles.add(a.dxf.get("style", "Standard"))
                    used_layers.add(a.dxf.get("layer", "0").lower())
    for d in list(doc.dimstyles):
        n = d.dxf.name
        if n not in used_dims and n not in keep_dims:
            try:
                doc.dimstyles.remove(n)
                log["don_dep:dimstyle"] += 1
            except Exception:
                pass
    arrow_blocks, ref_styles = set(), set()
    for d in doc.dimstyles:
        for a in ("dimblk", "dimblk1", "dimblk2", "dimldrblk"):
            if d.dxf.get(a):
                arrow_blocks.add(d.dxf.get(a))
        ref_styles.add(d.dxf.get("dimtxsty", "Standard"))
    for st in getattr(doc, "mleader_styles", []):
        try:
            h = st.dxf.text_style_handle
            ref_styles.add(doc.entitydb[h].dxf.name)
        except Exception:
            pass
    for b in (list(doc.blocks) if blocks else []):
        n = b.name
        if b.is_any_layout or n.startswith("*") or n.startswith("_") or n in used_blocks or n in arrow_blocks:
            continue
        try:
            doc.blocks.delete_block(n, safe=True)
            log["don_dep:block"] += 1
        except Exception:
            pass
    for s in list(doc.styles):
        n = s.dxf.name
        if not n or n in used_styles or n in keep_styles or n in ref_styles:
            continue
        try:
            doc.styles.remove(n)
            log["don_dep:kieu_chu"] += 1
        except Exception:
            pass
    for L in list(doc.layers):
        n = L.dxf.name
        if n.lower() in used_layers or n.lower() in keep_layers:
            continue
        try:
            doc.layers.remove(n)
            log["don_dep:layer"] += 1
        except Exception:
            pass
