# -*- coding: utf-8 -*-
"""Tăng tốc ảnh xem trước: thay `add_path_to_shape` của ezdxf (backend PyMuPDF) bằng bản ghi thẳng toán tử PDF.

Bản gốc gọi `Shape.draw_line/draw_bezier` cho từng đoạn; mỗi lần tạo 2–4 đối tượng `Point`, nhân ma trận bằng Python và
cập nhật hộp bao – chữ (đường cong của nét chữ) chiếm phần lớn thời gian vẽ: tờ A0 của XCH37 mất ~14 s chỉ để dựng
đường. Bản này tính phép biến đổi một lần, làm tròn và định dạng số y như PyMuPDF (`JM_TUPLE` 5 chữ số, `%g` của
mupdf, phép biến đổi float32 như fz_transform_point), nên nội dung PDF giống hệt từng byte; hộp bao cập nhật
một lần mỗi đường."""
import contextlib

_fmt = None


def _g(v):
    # JM_TUPLE: làm tròn 5 chữ số, |v| < 1e-4 → 0; rồi fz_format_double('%g') như _format_g của PyMuPDF
    return _fmt("%g", round(v, 5) if abs(v) >= 1e-4 else 0)


def fast_add_path_to_shape(shape, path, close):
    import numpy as np
    import pymupdf
    from ezdxf.path import Command
    ops, pts = [], []                       # ops: ("m"|"l"|"c", số điểm); pts: điểm chưa biến đổi (theo thứ tự)
    last = shape.last_point
    last_xy = (last.x, last.y) if last is not None else None

    def moveto_if_needed(p):
        if last_xy != (p.x, p.y):
            ops.append(("m", 1))
            pts.append((p.x, p.y))

    def line(p1, p2):
        nonlocal last_xy
        moveto_if_needed(p1)
        ops.append(("l", 1))
        pts.append((p2.x, p2.y))
        last_xy = (p2.x, p2.y)

    def bezier(p1, p2, p3, p4):
        nonlocal last_xy
        moveto_if_needed(p1)
        ops.append(("c", 3))
        pts.extend(((p2.x, p2.y), (p3.x, p3.y), (p4.x, p4.y)))
        last_xy = (p4.x, p4.y)

    start = path.start
    sub_path_start = start
    last_point = start
    for cmd in path.commands():
        end = cmd.end
        if cmd.type == Command.MOVE_TO:
            if close and not sub_path_start.isclose(end):
                line(start, sub_path_start)
            sub_path_start = end
        elif cmd.type == Command.LINE_TO:
            line(start, end)
        elif cmd.type == Command.CURVE3_TO:
            kappa = 0.55228474983                         # như Shape.draw_curve
            bezier(start, start + (cmd.ctrl - start) * kappa, end + (cmd.ctrl - end) * kappa, end)
        elif cmd.type == Command.CURVE4_TO:
            bezier(start, cmd.ctrl1, cmd.ctrl2, end)
        start = end
        last_point = end
    if close and not sub_path_start.isclose(last_point):
        line(last_point, sub_path_start)
    if not ops:
        return
    m = shape.ipctm
    f32 = np.float32
    P = np.array(pts, dtype=np.float64).astype(f32)
    # MuPDF biến đổi điểm bằng float32: x' = x·a + y·c + e, y' = x·b + y·d + f
    X = (P[:, 0] * f32(m.a) + P[:, 1] * f32(m.c) + f32(m.e)).astype(np.float64)
    Y = (P[:, 0] * f32(m.b) + P[:, 1] * f32(m.d) + f32(m.f)).astype(np.float64)
    out, k = [], 0
    for op, n in ops:
        vals = []
        for j in range(k, k + n):
            vals += [_g(float(X[j])), _g(float(Y[j]))]
        out.append(" ".join(vals) + " " + op + "\n")
        k += n
    shape.draw_cont += "".join(out)
    xs, ys = [q[0] for q in pts], [q[1] for q in pts]
    shape.updateRect(pymupdf.Rect(min(xs), min(ys), max(xs), max(ys)))
    shape.last_point = pymupdf.Point(*last_xy)


@contextlib.contextmanager
def patched():
    """Trong khối `with`, backend PyMuPDF của ezdxf dùng bản ghi nhanh. Thiếu thư viện thì giữ nguyên bản gốc."""
    global _fmt
    try:
        import pymupdf
        from ezdxf.addons.drawing import pymupdf as P
        _fmt = pymupdf.mupdf.fz_format_double
    except Exception:
        yield
        return
    orig = P.add_path_to_shape
    P.add_path_to_shape = fast_add_path_to_shape
    try:
        yield
    finally:
        P.add_path_to_shape = orig
