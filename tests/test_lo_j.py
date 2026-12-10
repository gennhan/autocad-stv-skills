# -*- coding: utf-8 -*-
"""Test offline Lô J (v1.1.5): lỗi tìm ra ở kịch bản test nâng cao – chuỗi kích thước liền nhau trong PDF (W1),
đuôi sai lệch "0" dính vào chữ kích thước, ảnh chụp tờ giấy trên nền xám (W2), câu Unicode chỉ có dấu Latin-1 bị
nhận là TCVN3."""
import importlib.util

import cv2
import numpy as np
import pymupdf
import pytest

from conftest import ROOT
from image import preflight
from lib import tcvn3


def _pdf_helpers():
    spec = importlib.util.spec_from_file_location("tao_pdf_mau", ROOT / "samples" / "tao_pdf_mau.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def test_w1_chain_dimensions_tip_to_tip(tmp_path):
    """Kiểu AutoCAD: đường kích thước bắt đầu từ ĐÁY mũi tên; hai kích thước liền nhau chung đỉnh mũi tên. Trước đây
    mũi tên trái của kích thước giữa bám nhầm nét của kích thước bên cạnh → chữ ghép sai cặp mũi tên."""
    from pdf import analyze
    m = _pdf_helpers()
    base = m.make(tmp_path / "goc.pdf")
    doc = pymupdf.open(base)
    pg = doc[0]
    y, xs, L = 160.0, [40.0, 70.0, 110.0, 140.0], 2.5             # 1:2 theo khung tên → 60, 80, 60
    for x in xs:
        m.line(pg, (x, 140.0), (x, y + 2))
    for a, b, s in zip(xs, xs[1:], ("60", "80", "60")):
        m.line(pg, (a + L, y), (b - L, y))                          # nét dừng ở đáy hai mũi tên
        m.arrow(pg, (a, y), (-1, 0), L)
        m.arrow(pg, (b, y), (1, 0), L)
        m.text(pg, ((a + b) / 2 - 2.5, y - 1), s)
    out = tmp_path / "chuoi.pdf"
    doc.save(str(out))
    S, res = analyze.run(str(out), 1)
    got = sorted((d.get("chu"), bool(d.get("khop"))) for d in res["dimensions"] if d.get("chu") in ("60", "80"))
    # 2 kích thước "60" + 1 "80" của chuỗi, cộng "60" cạnh đứng của tấm có sẵn trong pdf_mau
    assert got == [("60", True)] * 3 + [("80", True)], res["dimensions"]
    chain = [dl for dl in S.dimlines if dl["kind"] == "line" and abs(dl["w"][1]) < 0.01
             and abs(float(dl["origin"][1]) - y) < 0.5]
    assert sorted((round(dl["t0"]), round(dl["t1"])) for dl in chain) == [(40, 70), (70, 110), (110, 140)]


def test_w1_unsigned_zero_deviation_stripped():
    from pdf.to_spec import RE_DEV_TAIL
    clean = lambda s: RE_DEV_TAIL.sub("", s).strip()            # noqa: E731
    assert clean("35 0") == "35" and clean("Ø30 0") == "Ø30" and clean("50 +0,02") == "50"
    assert clean("Ø40k6") == "Ø40k6" and clean("M6x1.0") == "M6x1.0" and clean("100") == "100"


def _sheet_on_table(table=175):
    """Tờ A3 (khung trong + khung tên 185×55) đặt nghiêng trên mặt bàn xám, nhiễu, JPEG."""
    s = 4.0                                                          # px/mm
    W, H = int(420 * s), int(297 * s)
    paper = np.full((H, W), 250, np.uint8)
    cv2.rectangle(paper, (int(20 * s), int(5 * s)), (int(415 * s), int(292 * s)), 0, 3)
    x0, y0 = int((415 - 185) * s), int((292 - 55) * s)
    cv2.rectangle(paper, (x0, y0), (int(415 * s), int(292 * s)), 0, 3)
    for k in (8, 15, 22, 30, 40):
        cv2.line(paper, (x0, y0 + int(k * s)), (x0 + int(120 * s), y0 + int(k * s)), 0, 2)
    cv2.rectangle(paper, (int(80 * s), int(80 * s)), (int(250 * s), int(180 * s)), 0, 3)
    pad = 100
    img = np.full((H + 2 * pad, W + 2 * pad), table, np.uint8)
    img[pad:pad + H, pad:pad + W] = paper
    src = np.float32([[pad, pad], [pad + W, pad], [pad + W, pad + H], [pad, pad + H]])
    dst = np.float32([[pad + 20, pad + 8], [pad + W - 12, pad + 30], [pad + W + 8, pad + H - 15], [pad - 8, pad + H - 4]])
    img = cv2.warpPerspective(img, cv2.getPerspectiveTransform(src, dst), img.shape[::-1], borderValue=table)
    rng = np.random.default_rng(3)
    img = np.clip(img.astype(np.float32) + rng.normal(0, 6, img.shape), 0, 255).astype(np.uint8)
    return cv2.imdecode(cv2.imencode(".jpg", img, [cv2.IMWRITE_JPEG_QUALITY, 60])[1], cv2.IMREAD_GRAYSCALE)


def test_w2_sheet_on_grey_table_finds_inner_frame():
    img = _sheet_on_table()
    ink = preflight.binarize(img)
    assert ink[5, 5] == 0                                            # mặt bàn không phải mực
    r = preflight.rectify(img)
    assert r["kho"] == "A3" and r["khung_trong"] and r["do_phan_giai_goc_px_mm"] == pytest.approx(4.0, rel=0.06)


@pytest.mark.parametrize("text,want", [
    ("Ke góc tam giác vuông 200x200x10mm", False), ("Ke góc tam giác vuông 200x100x8", False),
    ("Tê sè", True), ("Mét c¸i b¸nh xe", True), ("Chi tiÕt", True)])
def test_tcvn3_latin1_only_unicode_sentence(text, want):
    assert tcvn3.looks_tcvn3(text) is want


@pytest.mark.parametrize("raw,font,want", [
    ("VIÖN Tù §éNG HãA KTQS", "TT312t00", "VIỆN TỰ ĐỘNG HÓA KTQS"),     # font Type3 không cho biết là font H
    ("HÖ THèNG THñY LùC", "TT1t0", "HỆ THỐNG THỦY LỰC"),
    ("DÇM Vµ", "TT1t0", "DẦM VÀ"),
    ("VIÖN Tù §éNG HãA KTQS", "VnArialNarrowH", "VIỆN TỰ ĐỘNG HÓA KTQS"),
    ("Vá bäc", "TT1t0", "Vỏ bọc"), ("ThÐp C45", "", "Thép C45"), ("Chi tiÕt GLLADS-M3", "TT1t0", "Chi tiết GLLADS-M3")])
def test_tcvn3_uppercase_line_type3_font(raw, font, want):
    """Cả dòng gõ chữ hoa ASCII → font H, kể cả từ chỉ có một chữ ASCII ("Tù", "Vµ") – lỗi tìm ra khi so bản 1.1.5."""
    assert tcvn3.decode(raw, font) == want
