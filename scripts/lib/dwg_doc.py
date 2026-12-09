# -*- coding: utf-8 -*-
"""Đọc/ghi bản vẽ cho W3 (rà soát – sửa DWG): DXF đọc thẳng bằng ezdxf; DWG thì AutoCAD (phiên riêng) lưu bản
sao thành DXF tạm rồi ezdxf đọc. Ghi DWG: ezdxf ghi DXF tạm → AutoCAD lưu DWG. Không bao giờ ghi vào file nguồn."""
import shutil
import tempfile
import uuid
from pathlib import Path


def load(path, session=None, version=None):
    """(ezdxf doc, thông tin nguồn). session: ComSession đang mở (tái dùng), không có thì tự mở khi cần."""
    import ezdxf
    p = Path(path).resolve()
    if p.suffix.lower() == ".dxf":
        return ezdxf.readfile(p), {"nguon": str(p), "qua_autocad": False}
    if p.suffix.lower() != ".dwg":
        raise ValueError(f"Chỉ đọc .dwg hoặc .dxf: {p.name}")
    tmp = Path(tempfile.mkdtemp(prefix="stv_w3_"))
    try:
        tag = uuid.uuid4().hex[:8]       # tên riêng mỗi lần: AutoCAD không cho lưu trùng tên tài liệu vừa mở
        cp = tmp / f"{p.stem}_{tag}{p.suffix}"
        shutil.copy2(p, cp)
        dxf = tmp / f"{p.stem}_{tag}.dxf"
        _convert(cp, dxf, session, version)
        doc = ezdxf.readfile(dxf)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    return doc, {"nguon": str(p), "qua_autocad": True}


def save(doc, out, session=None, version=None):
    """Ghi doc ra .dxf hoặc .dwg (qua AutoCAD). Trả đường dẫn."""
    out = Path(out).resolve()
    out.parent.mkdir(parents=True, exist_ok=True)
    if out.suffix.lower() == ".dxf":
        doc.saveas(out)
        return out
    tmp = Path(tempfile.mkdtemp(prefix="stv_w3_"))
    try:
        dxf = tmp / f"{out.stem}_{uuid.uuid4().hex[:8]}.dxf"
        doc.saveas(dxf)
        _convert(dxf, out, session, version)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    return out


def _convert(src, dst, session, version):
    if session is not None:
        return session.convert(src, dst)
    from .acad_link import ComSession
    with ComSession(version=version) as s:
        return s.convert(src, dst)
