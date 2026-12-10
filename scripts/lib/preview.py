# -*- coding: utf-8 -*-
"""Ảnh xem trước PNG/PDF khổ giấy cố định từ bản vẽ (ezdxf doc), kèm audit DXF và phép đổi tọa độ model → pixel
(dùng cho chồng hình có điểm neo). Trình vẽ: ezdxf.addons.drawing, backend PyMuPDF (không cần AutoCAD/matplotlib).

Khổ trang: khung khổ A0–A4 tìm thấy trong bản vẽ (vùng vẽ = tờ giấy của khung, tỷ lệ 1:k đúng); không có khung thì
khổ chỉ định (mặc định A3, hướng theo tỉ lệ nội dung) và nội dung được thu/phóng cho vừa trong lề 10 mm.
Kế thừa ý tưởng render_dxf_preview của repo tham khảo (NOTICE.md); mã viết lại."""
from pathlib import Path

from . import khung, preview_gdt, preview_nhanh, tcvn_audit


def _extents(lay):
    from ezdxf import bbox
    b = bbox.extents(lay, fast=True)
    if not b.has_data:
        return None
    return (b.extmin.x, b.extmin.y, b.extmax.x, b.extmax.y)


def plan(doc, kho=None, layout_name="Model", margin=10.0):
    """{box (model), page (W, H mm), margin, scale (mm giấy / đơn vị model), k, nguon}."""
    lay = doc.modelspace() if layout_name == "Model" else doc.layouts.get(layout_name)
    frames = tcvn_audit.find_frames(doc) if layout_name == "Model" and not kho else []
    if frames:
        f = frames[0]
        W, H, _ = khung.paper(f["kho"])
        if f["huong"] == "ngang" and W < H or f["huong"] == "dung" and W > H:
            W, H = H, W
        x0, y0, x1, y1 = f["giay"]
        return {"box": (x0, y0, x1, y1), "page": (W, H), "margin": 0.0, "scale": 1.0 / f["k"], "k": f["k"],
                "nguon": f"khung {f['kho']} ({f['nguon']}), k = {f['k']:g}", "layout": lay}
    ext = _extents(lay)
    if ext is None:
        ext = (0.0, 0.0, 1.0, 1.0)
    x0, y0, x1, y1 = ext
    bw, bh = max(x1 - x0, 1e-9), max(y1 - y0, 1e-9)
    W, H, _ = khung.paper(kho or "A3")
    if (bw >= bh) != (W >= H):
        W, H = H, W
    s = min((W - 2 * margin) / bw, (H - 2 * margin) / bh)
    # nới hộp thêm 1,5 mm giấy mỗi phía: nét nằm đúng mép bao hình (cạnh hình chữ nhật) không bị cắt nửa bề rộng
    pad = 1.5 / s
    x0, y0, x1, y1 = ext = (x0 - pad, y0 - pad, x1 + pad, y1 + pad)
    s = min((W - 2 * margin) / (x1 - x0), (H - 2 * margin) / (y1 - y0))
    return {"box": ext, "page": (W, H), "margin": margin, "scale": s, "k": 1.0 / s,
            "nguon": f"không có khung: khổ {kho or 'A3'}, thu/phóng vừa lề {margin:g} mm", "layout": lay}


def transform(pl, dpi):
    """Hàm (x, y) model → (px, py) ảnh PNG; gốc ảnh góc trên-trái."""
    W, H = pl["page"]
    m, sc = pl["margin"], pl["scale"]
    x0, y0, x1, y1 = pl["box"]
    ox = m + ((W - 2 * m) - (x1 - x0) * sc) / 2
    oy = m + ((H - 2 * m) - (y1 - y0) * sc) / 2
    s = dpi / 25.4

    def f(x, y):
        return ((ox + (x - x0) * sc) * s, (oy + (y1 - y) * sc) * s)
    return f


def render(doc, png=None, pdf=None, kho=None, dpi=200, mono=True, layout_name="Model"):
    """Vẽ bản vẽ ra PNG/PDF. Trả {png, pdf, trang_mm, dpi, px_mm, k, nguon, box, audit}."""
    from ezdxf.addons.drawing import Frontend, RenderContext, layout, pymupdf
    from ezdxf.addons.drawing.config import BackgroundPolicy, ColorPolicy, Configuration, LineweightPolicy
    from ezdxf.math import BoundingBox2d
    aud = doc.audit()
    pl = plan(doc, kho, layout_name)
    cfg = Configuration(background_policy=BackgroundPolicy.WHITE,
                        color_policy=ColorPolicy.BLACK if mono else ColorPolicy.COLOR,
                        lineweight_policy=LineweightPolicy.ABSOLUTE, lineweight_scaling=1.0)
    backend = pymupdf.PyMuPdfBackend()
    fe = Frontend(RenderContext(doc), backend, config=cfg)
    fe.draw_layout(pl["layout"], finalize=False)
    fe.draw_entities(preview_gdt.virtual_entities(doc, pl["layout"]))   # ezdxf không vẽ TOLERANCE
    backend.finalize()
    W, H = pl["page"]
    m = pl["margin"]
    page = layout.Page(W, H, layout.Units.mm, margins=layout.Margins.all(m))
    x0, y0, x1, y1 = pl["box"]
    rbox = BoundingBox2d([(x0, y0), (x1, y1)])
    settings = layout.Settings(fit_page=True)
    out = {"trang_mm": [W, H], "dpi": dpi, "px_mm": round(dpi / 25.4, 4), "k": pl["k"], "nguon": pl["nguon"],
           "box": [round(v, 4) for v in pl["box"]],
           "audit": {"loi": len(aud.errors), "da_sua": len(aud.fixes)}}
    # MỘT lần replay cho cả PNG và PDF: replay lần hai trên cùng backend cộng dồn phép biến đổi, PDF ra phóng to
    # chỉ còn một góc tờ (lỗi tìm ra khi thử kịch bản 10/12/2026)
    with preview_nhanh.patched():                    # dựng đường nhanh hơn, PDF giống hệt (lib/preview_nhanh.py)
        replay = backend.get_replay(page, settings=settings, render_box=rbox)
    if png:
        Path(png).parent.mkdir(parents=True, exist_ok=True)
        Path(png).write_bytes(replay.get_pixmap(dpi=dpi).tobytes(output="png"))
        out["png"] = str(png)
    if pdf:
        Path(pdf).parent.mkdir(parents=True, exist_ok=True)
        Path(pdf).write_bytes(replay.get_pdf_bytes())
        out["pdf"] = str(pdf)
    out["_plan"] = pl
    return out


def render_array(doc, dpi=200, kho=None, layout_name="Model"):
    """(ảnh xám numpy, hàm model → px, thông tin) – dùng cho chồng hình."""
    import tempfile

    import cv2
    with tempfile.TemporaryDirectory(prefix="stv_xt_") as d:
        p = Path(d) / "x.png"
        info = render(doc, png=p, kho=kho, dpi=dpi, layout_name=layout_name)
        img = cv2.imdecode(__import__("numpy").fromfile(str(p), dtype="uint8"), cv2.IMREAD_GRAYSCALE)
    return img, transform(info.pop("_plan"), dpi), info
