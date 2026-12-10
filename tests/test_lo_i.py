# -*- coding: utf-8 -*-
"""Test offline Lô I (v1.1.4): lỗi tìm ra khi chạy kịch bản test trên AutoCAD – ảnh xem trước thiếu khung dung sai
hình học (ezdxf không vẽ TOLERANCE), gán thuộc tính COM không thử lại khi AutoCAD bận."""
import ezdxf
import numpy as np
import pytest

from lib import acad_link, ky_hieu, preview, preview_gdt


def _doc_with_fcf():
    doc = ezdxf.new("R2018")
    doc.dimstyles.get("Standard").dxf.dimtxt = 3.5
    doc.modelspace().new_entity("TOLERANCE", dxfattribs={
        "content": ky_hieu.gdt_content([{"dac_trung": "do_dao", "dung_sai": "0,02", "chuan": ["A"]}]),
        "insert": (168.0, 238.0, 0.0), "dimstyle": "Standard"})
    return doc


def test_tolerance_virtual_frame_matches_autocad():
    doc = _doc_with_fcf()
    ents = preview_gdt.virtual_entities(doc, doc.modelspace())
    lines = [e for e in ents if e.dxftype() == "LINE"]
    xs = [p for e in lines for p in (e.dxf.start.x, e.dxf.end.x)]
    ys = [p for e in lines for p in (e.dxf.start.y, e.dxf.end.y)]
    # AutoCAD 2027 cho khung này: bao [168, 234,5] – [195,923, 241,5] (điểm chèn = giữa cạnh trái)
    assert min(xs) == pytest.approx(168.0) and min(ys) == pytest.approx(234.5) and max(ys) == pytest.approx(241.5)
    assert max(xs) == pytest.approx(195.923, abs=2.0)
    assert sorted(t.dxf.text for t in ents if t.dxftype() == "TEXT") == ["0,02", "A"]
    assert len(doc.modelspace()) == 1                     # thực thể ảo, không thêm vào bản vẽ


def test_preview_draws_tolerance_frame():
    doc = _doc_with_fcf()
    doc.modelspace().add_line((150, 220), (210, 220))
    img, to_px, _ = preview.render_array(doc, 200)
    x0, y0 = to_px(170, 240)
    x1, y1 = to_px(194, 236)
    ink = img[int(min(y0, y1)):int(max(y0, y1)), int(min(x0, x1)):int(max(x0, x1))] < 128
    assert ink.sum() > 50                                 # trước đây vùng khung trống trơn


class _Busy(Exception):
    pass


def test_setattr_retry_on_busy(monkeypatch):
    calls, busy_left = [], [2]

    def orig(self, attr, value):
        calls.append(attr)
        if busy_left[0] > 0:
            busy_left[0] -= 1
            raise _Busy()
        object.__setattr__(self, attr, value)

    monkeypatch.setattr(acad_link, "is_busy", lambda exc: isinstance(exc, _Busy))

    class Fake:
        __setattr__ = acad_link._retrying_setattr(orig)

    f = Fake()
    f.ScaleFactor = 0.8                                   # bận 2 lần rồi được
    assert f.ScaleFactor == 0.8 and calls == ["ScaleFactor"] * 3
    calls.clear()
    busy_left[0] = 1
    with pytest.raises(_Busy):                           # thuộc tính riêng của pywin32: không thử lại
        f._oleobj_ = 1
    assert calls == ["_oleobj_"]
    monkeypatch.setattr(acad_link, "is_busy", lambda exc: False)
    calls.clear()
    busy_left[0] = 1
    with pytest.raises(_Busy):                           # lỗi không phải "bận" thì báo ngay
        f.Layer = "0"
    assert calls == ["Layer"]


def test_preview_pdf_matches_png(tmp_path):
    import pymupdf
    from PIL import Image
    doc = ezdxf.new("R2018")
    doc.modelspace().add_lwpolyline([(0, 0), (100, 0), (100, 50), (0, 50)], close=True)
    png, pdf = tmp_path / "x.png", tmp_path / "x.pdf"
    preview.render(doc, png=str(png), pdf=str(pdf), kho="A4", dpi=50)
    pix = pymupdf.open(pdf)[0].get_pixmap(dpi=50)
    a = np.frombuffer(pix.samples, np.uint8).reshape(pix.h, pix.w, pix.n)[..., 0] < 128
    b = np.array(Image.open(png).convert("L")) < 128

    def box(m):
        ys, xs = np.nonzero(m)
        return np.array([xs.min(), ys.min(), xs.max(), ys.max()])

    # trước đây PDF (replay lần hai) bị phóng to: hình tràn khỏi trang, chỉ còn một góc
    assert np.abs(box(a) - box(b)).max() <= 3


def test_lisp_tolerance_format_like_dxf(tmp_path):
    import json
    import spec_to_lisp
    sp = {"schema": "stv.dwg/1.0", "metadata": {"title": "t", "units": "mm"}, "entities": [
        {"id": "d", "type": "linear_dimension", "p1": [0, 0], "p2": [0, 30], "dimline": [10, 15], "angle": 90,
         "tolerance": {"upper": 0, "lower": -0.021}}]}
    (tmp_path / "s.json").write_text(json.dumps(sp), encoding="utf-8")
    spec_to_lisp.build(str(tmp_path / "s.json"), str(tmp_path / "s.lsp"))
    src = (tmp_path / "s.lsp").read_text(encoding="utf-8")
    assert "(vla-put-toleranceprecision" in src and "(vla-put-tolerancesuppresstrailingzeros" in src


def test_com_retry_attribute_error_bounded(monkeypatch):
    monkeypatch.setattr(acad_link.time, "sleep", lambda s: None)
    n = [0]

    def flaky():                                          # AutoCAD bận: GetIDsOfNames lỗi → AttributeError
        n[0] += 1
        if n[0] < 4:
            raise AttributeError("Add.AddAttribute")
        return "ok"

    assert acad_link.com_retry(flaky) == "ok" and n[0] == 4
    n[0] = 0

    def wrong():                                          # tên sai thật: vẫn lỗi sau attr_tries lần
        n[0] += 1
        raise AttributeError("Khong.Co")

    with pytest.raises(AttributeError):
        acad_link.com_retry(wrong, attr_tries=5)
    assert n[0] == 5


def test_getattr_and_method_retry_on_busy(monkeypatch):
    monkeypatch.setattr(acad_link.time, "sleep", lambda s: None)
    monkeypatch.setattr(acad_link, "is_busy", lambda exc: isinstance(exc, _Busy))
    state = {"get": 2, "call": 2}

    class Obj:                                           # thay CDispatch: thuộc tính và phương thức COM
        def __call__(self):
            return "doi_tuong"

    def orig(self, attr):
        if attr.startswith("_"):
            raise AttributeError(attr)
        if state["get"] > 0:
            state["get"] -= 1
            raise AttributeError(f"Item.{attr}")         # GetIDsOfNames thất bại khi bận
        if attr == "GetAttributes":
            def method():
                if state["call"] > 0:
                    state["call"] -= 1
                    raise _Busy()
                return ("a", "b")
            return method
        return Obj() if attr == "ModelSpace" else "AcDbLine"

    class Fake:
        __getattr__ = acad_link._retrying_getattr(orig, Obj)

    f = Fake()
    assert f.ObjectName == "AcDbLine"                    # đọc thuộc tính: thử lại AttributeError
    assert f.GetAttributes() == ("a", "b")              # gọi phương thức: thử lại khi bị từ chối
    assert isinstance(f.ModelSpace, Obj)                 # đối tượng COM (gọi được) không bị bọc thành hàm
    with pytest.raises(AttributeError):
        f.__iter__                                       # tên nội bộ: không thử lại
