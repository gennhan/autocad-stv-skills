# -*- coding: utf-8 -*-
"""Sinh samples/dxf_can_sua.dxf: bản vẽ tổng hợp có các lỗi thường gặp để thử W3 (tcvn_audit / tcvn_fix).

Lỗi cố ý: đơn vị inch, dấu thập phân '.', layer tên cũ (LD, LM, Hidden, KTHUOC, CHU, TopLayer thừa), chữ TCVN3 font
.VnTime, MTEXT rỗng, đoạn thẳng trùng và dài 0, màu gán riêng, kiểu chữ SHX không Unicode, dimstyle Standard.
Khung A4 đứng đúng lề 20/5 (polyline). Không phải bản vẽ khách hàng."""
import sys
from pathlib import Path

import ezdxf


def make(out):
    doc = ezdxf.new("R2018", setup=True)
    doc.header["$INSUNITS"] = 1
    doc.header["$MEASUREMENT"] = 0
    for name, lt, lw, col in (("LD", "Continuous", 50, 7), ("LM", "Continuous", 18, 1), ("Hidden", "HIDDEN", 18, 6),
                              ("KTHUOC", "Continuous", 18, 2), ("CHU", "Continuous", 18, 3), ("TopLayer", "Continuous",
                                                                                               -3, 1)):
        if lt != "Continuous" and lt not in doc.linetypes:
            doc.linetypes.add(lt, pattern=[0.5, 0.25, -0.25])
        doc.layers.add(name, linetype=lt, lineweight=lw, color=col)
    doc.styles.add("VN", font="vntime.shx")
    doc.styles.add("ROMANS", font="romans.shx")
    doc.styles.add("KHONG_DUNG", font="arial.ttf")
    msp = doc.modelspace()
    # khung A4 đứng
    msp.add_lwpolyline([(0, 0), (210, 0), (210, 297), (0, 297)], close=True, dxfattribs={"layer": "Defpoints"})
    msp.add_lwpolyline([(20, 5), (205, 5), (205, 292), (20, 292)], close=True, dxfattribs={"layer": "LD"})
    # hình
    msp.add_lwpolyline([(50, 150), (150, 150), (150, 200), (50, 200)], close=True, dxfattribs={"layer": "LD"})
    msp.add_line((50, 160), (150, 160), dxfattribs={"layer": "Hidden"})
    msp.add_line((100, 140), (100, 210), dxfattribs={"layer": "LM"})
    msp.add_line((100, 140), (100, 210), dxfattribs={"layer": "LM"})          # trùng
    msp.add_line((60, 170), (60, 170), dxfattribs={"layer": "LD"})            # dài 0
    msp.add_circle((100, 175), 10, dxfattribs={"layer": "LD", "color": 1})    # màu gán riêng
    d = msp.add_linear_dim(base=(100, 135), p1=(50, 150), p2=(150, 150), dimstyle="Standard",
                           dxfattribs={"layer": "KTHUOC"})
    d.render()
    d = msp.add_linear_dim(base=(165, 175), p1=(150, 150), p2=(150, 200), angle=90, text="52",
                           dxfattribs={"layer": "KTHUOC"})
    d.render()
    msp.add_text("B¶n vÏ chi tiÕt – th©n", dxfattribs={"layer": "CHU", "style": "VN", "height": 5}).set_placement((50, 230))
    msp.add_text("Ghi chu", dxfattribs={"layer": "CHU", "style": "ROMANS", "height": 1.8}).set_placement((50, 220))
    msp.add_mtext(" ", dxfattribs={"layer": "CHU", "insert": (10, 10), "char_height": 2.5})
    doc.saveas(out)
    return out


if __name__ == "__main__":
    out = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).with_name("dxf_can_sua.dxf")
    print(make(out))
