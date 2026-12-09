# -*- coding: utf-8 -*-
"""Kết quả vector hóa ảnh → spec stv.dwg/1.0, vùng chữ (ảnh cắt cho agent đọc), chữ đã đọc → TEXT.

Hệ tọa độ như W1: model = (x_tờ·k, (H − y_tờ)·k). Mọi entity hình học mang evidence 'scaled' (hiệu chuẩn theo khổ
giấy chuẩn suy từ khung) – không phải số đo vật lý; profile mặc định 'visual-trace'."""
import json
import math
from pathlib import Path

import cv2

from lib import chu, config


def _layer_map():
    return config.load_data("pdf_w1.json")["layer_theo_loai_net"]


def crop_regions(rect_img, regions, s, out_dir, pad_mm=0.8, scale_to=48):
    """Cắt ảnh từng vùng chữ (xoay về ngang, phóng sao cho cao ≈ scale_to px) → [{id, bbox_mm, xoay, anh}]."""
    out_dir = Path(out_dir).resolve()
    out_dir.mkdir(parents=True, exist_ok=True)
    h, w = rect_img.shape[:2]
    items = []
    for i, (x0, y0, x1, y1, rot) in enumerate(regions, 1):
        X0, Y0 = max(0, int((x0 - pad_mm) * s)), max(0, int((y0 - pad_mm) * s))
        X1, Y1 = min(w, int((x1 + pad_mm) * s)), min(h, int((y1 + pad_mm) * s))
        crop = rect_img[Y0:Y1, X0:X1]
        if rot == 90:
            crop = cv2.rotate(crop, cv2.ROTATE_90_CLOCKWISE)
        f = scale_to / max(1, crop.shape[0])
        crop = cv2.resize(crop, None, fx=f, fy=f, interpolation=cv2.INTER_CUBIC)
        name = f"T{i:03d}.png"
        cv2.imwrite(str(out_dir / name), crop)
        items.append({"id": f"T{i:03d}", "bbox_mm": [round(x0, 2), round(y0, 2), round(x1, 2), round(y1, 2)],
                      "xoay": rot, "anh": str(out_dir / name)})
    return items


def build(traced, prep, k=1.0, texts=None, regions_meta=None, khung_mau=None):
    """(spec, ghi chú). texts: {id: "chữ" | {"text", "evidence"}} do agent đọc từ ảnh cắt."""
    W, H = prep["giay"]
    lm = _layer_map()

    def M(x, y):
        return [round(x * k, 4), round((H - y) * k, 4)]

    ents, notes = [], []
    drop_frame = bool(khung_mau)
    for x1, y1, x2, y2, t, cls in traced["lines"]:
        if drop_frame and cls == "khung_ten":
            continue
        ents.append({"type": "line", "start": M(x1, y1), "end": M(x2, y2), "layer": lm.get(cls, "Gia dinh"),
                     "evidence_level": "scaled", "source_refs": ["anh:net:" + cls]})
    for cx, cy, r in traced["circles"]:
        ents.append({"type": "circle", "center": M(cx, cy), "radius": round(r * k, 4), "layer": lm["thay"],
                     "evidence_level": "scaled", "source_refs": ["anh:tron"]})
    for cx, cy, r in traced.get("center_circles", []):
        ents.append({"type": "circle", "center": M(cx, cy), "radius": round(r * k, 4), "layer": lm["duong_tam"],
                     "evidence_level": "scaled", "source_refs": ["anh:tron_tam"]})
    for cx, cy, r, a0, a1 in traced["arcs"]:
        # ảnh: góc theo chiều kim đồng hồ (y xuống) → model: ngược chiều, đổi dấu và đảo đầu/cuối
        ents.append({"type": "arc", "center": M(cx, cy), "radius": round(r * k, 4),
                     "start_angle": round((-a1) % 360, 3), "end_angle": round((-a0) % 360, 3),
                     "layer": lm["thay"], "evidence_level": "scaled", "source_refs": ["anh:cung"]})
    unread = 0
    tb = khung_mau.get("o_khung_ten") if khung_mau else None
    for reg in regions_meta or []:
        x0, y0, x1, y1 = reg["bbox_mm"]
        if drop_frame and tb and x0 >= tb[0] - 0.5 and y0 >= tb[1] - 0.5:
            continue                                      # chữ trong khung tên: thuộc tính khung mẫu
        if texts is not None and reg["id"] in texts and texts[reg["id"]] in (None, ""):
            continue
        val = (texts or {}).get(reg["id"])
        if val is None:
            unread += 1
            continue
        txt, ev = (val, "known") if isinstance(val, str) else (val.get("text", ""), val.get("evidence", "known"))
        if not txt or not txt.strip():
            continue                     # agent ghi rỗng: không phải chữ (image_to_dwg đã đồ lại nét trong vùng)
        rot = reg["xoay"] if isinstance(val, str) else int(val.get("xoay", reg["xoay"]))
        short = (y1 - y0) if rot == 0 else (x1 - x0)
        long_ = (x1 - x0) if rot == 0 else (y1 - y0)
        h = short / 1.45                                   # [KN] hộp chữ ≈ 1,45 × chiều cao chữ hoa
        e = {"type": "text", "text": txt if ev != "unreadable" else "[UNREADABLE]", "height": round(h * k, 4),
             "rotation": float(rot), "layer": "Chu", "evidence_level": ev, "source_refs": ["anh:" + reg["id"]]}
        base = (x0, y1 - 0.2 * short) if rot == 0 else (x1 - 0.2 * short, y1)
        e["point"] = M(*base)
        w = chu.width(e["text"], h)
        if w > 0:
            e["width_factor"] = round(max(0.5, min(1.4, long_ / w)), 3)
        ents.append(e)
    if unread:
        notes.append(("can_duyet", "chu_chua_doc", f"{unread} vùng chữ chưa đọc (xem *.vung_chu.json, đọc ảnh cắt rồi "
                      "ghi chu.json, chạy lại với --chu)"))
    spec = {"schema": "stv.dwg/1.0",
            "metadata": {"title": prep.get("ten", "Ảnh"), "units": "mm", "profile": "visual-trace",
                         "kho_giay": prep["kho"], "drawing_scale": k, "luong": "W2 image_to_dwg"}
            | ({"khung": {k2: v for k2, v in khung_mau.items() if k2 != "o_khung_ten"}} if khung_mau else {}),
            "source": {"anh": prep.get("nguon"), "H_px2mm": prep["H_px2mm"], "can_cu_kho": prep["can_cu"],
                       "transform": "model = (x_tờ·k, (H − y_tờ)·k); tờ suy từ khung chuẩn của ảnh"},
            "calibration": [{"id": "khung", "method": "sheet-scale", "value": k, "units": "mm/mm giấy",
                             "evidence_level": "scaled", "source_refs": [prep["can_cu"]]}],
            "entities": ents}
    return spec, notes


def read_texts(path):
    return json.loads(Path(path).read_text(encoding="utf-8")) if path else None
