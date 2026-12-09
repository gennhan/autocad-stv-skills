# -*- coding: utf-8 -*-
"""Trích khung bản vẽ và khung tên từ các DWG mẫu của cơ quan → data/khung_mau.json (phần 'nguon').

Đọc bằng AutoCAD (phiên riêng) trên **bản sao** của file mẫu, không ghi vào thư mục mẫu. Lấy:
- khổ giấy, lề khung (đo từ nét khung trong file) để đối chiếu C01;
- block khung tên ('Khung ten 1' 185×55, 'Khung ten BK' 185×40): nét (đậm/mảnh) và chữ, đổi về gốc góc dưới-trái.
Chữ nằm trong ô có thuộc tính (bảng ô viết tay trong khung_mau.json) thành giá trị mặc định; còn lại là nhãn cố
định. Họ tên/ngày trong mẫu ghi vào config/site.local.json (không đưa lên git).

  py -3.14 -X utf8 scripts/tao_khung.py --trich "D:\\Claude\\AutoCAD STV Skills\\Template"
"""
import argparse
import hashlib
import json
import shutil
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from lib import config  # noqa: E402

DATA = config.DATA_DIR / "khung_mau.json"
TB_SOURCES = {"TK": ("A0", "Khung ten 1"), "BK": ("A4", "Khung ten BK")}
DAM_LAYERS = {"net dam", "ld", "liendam", "khung ten", "visible (iso)", "border (ansi)", "dbao"}


def _sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def _r(v, n=3):
    return round(float(v), n)


def _block_content(blk, com_attr):
    lines, texts = [], []
    for i in range(com_attr(blk, "Count")):
        o = blk.Item(i)
        t = com_attr(o, "ObjectName")
        if t == "AcDbLine":
            s, e = o.StartPoint, o.EndPoint
            kind = "dam" if com_attr(o, "Layer").lower() in DAM_LAYERS else "manh"
            lines.append([_r(s[0]), _r(s[1]), _r(e[0]), _r(e[1]), kind])
        elif t in ("AcDbMText", "AcDbText"):
            txt = com_attr(o, "TextString")
            x, y = o.InsertionPoint[0], o.InsertionPoint[1]
            h = float(com_attr(o, "Height"))
            if t == "AcDbMText":
                # điểm tham chiếu để xếp ô: GetBoundingBox của MTEXT trong block trả theo bề rộng hộp, không dùng được.
                # Căn trên-trái (1): đầu dòng chữ; đoạn căn giữa (\pxqc) thì giữa hộp
                att = int(com_attr(o, "AttachmentPoint"))
                w = float(com_attr(o, "Width") or 0)
                col, row = (att - 1) % 3, (att - 1) // 3
                cx = x + (w / 2 if r"\pxqc" in txt and w > 0 else 1.0) - col * w / 2
                cy = y - h / 2 + row * h / 2
            else:
                cx, cy = x + 1.0, y + h / 2
            texts.append({"chu": txt, "tam": [_r(cx), _r(cy)], "chen": [_r(x), _r(y)], "cao": _r(h, 2),
                          "loai": "mtext" if t == "AcDbMText" else "text",
                          "can": int(com_attr(o, "AttachmentPoint")) if t == "AcDbMText" else 7,
                          "rong_hop": _r(com_attr(o, "Width"), 2) if t == "AcDbMText" else 0})
    x0 = min(min(l[0], l[2]) for l in lines)
    y0 = min(min(l[1], l[3]) for l in lines)
    for l in lines:
        l[0], l[1], l[2], l[3] = _r(l[0] - x0), _r(l[1] - y0), _r(l[2] - x0), _r(l[3] - y0)
    for t in texts:
        t["tam"] = [_r(t["tam"][0] - x0), _r(t["tam"][1] - y0)]
        t["chen"] = [_r(t["chen"][0] - x0), _r(t["chen"][1] - y0)]
    w = max(max(l[0], l[2]) for l in lines)
    h = max(max(l[1], l[3]) for l in lines)
    return {"rong": _r(w, 2), "cao": _r(h, 2), "net": lines, "chu": texts}


def _frame(doc, com_attr):
    """Khổ (theo nét khung ngoài, layer Defpoints) và lề (nét khung trong) – từ polyline ở model hoặc block khung."""
    ms = com_attr(doc, "ModelSpace")
    polys, tb = [], None

    def add_poly(o, ox=0.0, oy=0.0):
        mn, mx = o.GetBoundingBox()
        polys.append((com_attr(o, "Layer"), mn[0] + ox, mn[1] + oy, mx[0] + ox, mx[1] + oy))

    for i in range(com_attr(ms, "Count")):
        o = ms.Item(i)
        t = com_attr(o, "ObjectName")
        if t == "AcDbPolyline":
            add_poly(o)
        elif t == "AcDbBlockReference":
            nm = com_attr(o, "Name")
            if nm.lower().startswith("khung ten"):
                tb = nm
            elif nm.lower().startswith("khung"):
                p = o.InsertionPoint
                blk = com_attr(doc, "Blocks").Item(nm)
                for j in range(com_attr(blk, "Count")):
                    q = blk.Item(j)
                    if com_attr(q, "ObjectName") == "AcDbPolyline":
                        add_poly(q, p[0], p[1])
    if not polys:
        return {"loi": "không thấy nét khung"}, tb
    outer = max(polys, key=lambda b: (b[3] - b[1]) * (b[4] - b[2]))
    inner = max([b for b in polys if b is not outer] or [outer], key=lambda b: (b[3] - b[1]) * (b[4] - b[2]))
    return {"rong": _r(outer[3] - outer[1], 2), "cao": _r(outer[4] - outer[2], 2),
            "le": {"trai": _r(inner[1] - outer[1], 2), "phai": _r(outer[3] - inner[3], 2),
                   "duoi": _r(inner[2] - outer[2], 2), "tren": _r(outer[4] - inner[4], 2)}}, tb


def _in_cell(pt, cell):
    return cell[0] - 0.2 <= pt[0] <= cell[2] + 0.2 and cell[1] - 0.2 <= pt[1] <= cell[3] + 0.2


def classify(tb_src, attrs):
    """(nhãn cố định, {tag: giá trị mặc định lấy từ mẫu})."""
    labels, defaults = [], {}
    for t in tb_src["chu"]:
        a = next((a for a in attrs if _in_cell(t["tam"], a["o"])), None)
        if a is None:
            labels.append(t)
        elif a["tag"] not in defaults:
            defaults[a["tag"]] = t["chu"]
    return labels, defaults


def trich(src_dir, version=None):
    from lib.acad_link import ComSession, com_attr
    src_dir = Path(src_dir)
    data = json.loads(DATA.read_text(encoding="utf-8"))
    nguon = {"thu_muc": str(src_dir), "file": {}, "khung_ten": {}}
    tmp = Path(tempfile.mkdtemp(prefix="stv_khung_"))
    try:
        with ComSession(version=version) as s:
            for k in ("A0", "A1", "A2", "A3", "A4"):
                f = src_dir / f"Mau {k}.dwg"
                if not f.is_file():
                    nguon["file"][k] = {"loi": f"không có {f.name}"}
                    continue
                cp = tmp / f"Mau_{k}.dwg"
                shutil.copy2(f, cp)
                doc = s.open(cp, read_only=True)
                try:
                    fr, tb = _frame(doc, com_attr)
                    nguon["file"][k] = {"ten": f.name, "sha256": _sha(f), "khung": fr, "khung_ten": tb}
                    for mau, (kk, name) in TB_SOURCES.items():
                        if kk == k:
                            blk = com_attr(doc, "Blocks").Item(name)
                            nguon["khung_ten"][mau] = {"ten_goc": name, "file": f.name, **_block_content(blk, com_attr)}
                finally:
                    s.close_doc(doc)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    personal = {}
    for mau, src in nguon["khung_ten"].items():
        labels, defaults = classify(src, data["khung_ten"][mau]["thuoc_tinh"])
        src["nhan"] = labels
        src.pop("chu")
        src["mac_dinh_tu_mau"] = {t: v for t, v in defaults.items() if not t.startswith(("HO_TEN", "NGAY"))}
        personal[mau] = {t: v for t, v in defaults.items() if t.startswith(("HO_TEN", "NGAY"))}
    data["nguon"] = nguon
    DATA.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    # họ tên / ngày → config/site.local.json (riêng máy)
    local = config.CONFIG_DIR / "site.local.json"
    cfg = json.loads((local if local.exists() else config.CONFIG_DIR / "site.example.json").read_text(encoding="utf-8"))
    cfg.setdefault("khung_ten_mac_dinh", {}).update(personal)
    local.write_text(json.dumps(cfg, ensure_ascii=False, indent=2), encoding="utf-8")
    return nguon, personal


def main(argv=None):
    ap = argparse.ArgumentParser(description="Trích khung bản vẽ / khung tên từ DWG mẫu của cơ quan.")
    ap.add_argument("--trich", required=True, metavar="THU_MUC", help="Thư mục chứa 'Mau A0.dwg' … 'Mau A4.dwg'")
    ap.add_argument("--version", help="Phiên bản AutoCAD trong config")
    a = ap.parse_args(argv)
    nguon, personal = trich(a.trich, a.version)
    for k, v in nguon["file"].items():
        print(k, json.dumps(v.get("khung"), ensure_ascii=False), v.get("khung_ten"))
    for mau, v in nguon["khung_ten"].items():
        print(mau, v["ten_goc"], f"{v['rong']}×{v['cao']}", len(v["net"]), "nét,", len(v["nhan"]), "nhãn, mặc định:",
              json.dumps(v["mac_dinh_tu_mau"], ensure_ascii=False))
    print("Họ tên/ngày ghi vào config/site.local.json:", json.dumps(personal, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
