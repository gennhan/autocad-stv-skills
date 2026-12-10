# -*- coding: utf-8 -*-
"""Giải mã chữ TCVN3 (bảng mã ABC: .VnTime, .VnArial, VN*.SHX và font Type3 TTxxx sinh từ chúng khi in PDF)
sang Unicode. Chuyển từ D:\\Claude\\BV XCH37\\0.3D\\_Quan ly\\scripts\\tcvn3.py (dự án XCH37).

Chữ TCVN3 trong PDF và trong DWG đều hiện ra dưới dạng ký tự U+00A1…U+00FE (byte TCVN3 đọc theo
cp1252/latin-1), nên dùng chung một bảng."""
import re

_MAP = {
    0xA1: "Ă", 0xA2: "Â", 0xA3: "Ê", 0xA4: "Ô", 0xA5: "Ơ", 0xA6: "Ư", 0xA7: "Đ",
    0xA8: "ă", 0xA9: "â", 0xAA: "ê", 0xAB: "ô", 0xAC: "ơ", 0xAD: "ư", 0xAE: "đ",
    0xB5: "à", 0xB6: "ả", 0xB7: "ã", 0xB8: "á", 0xB9: "ạ",
    0xBB: "ằ", 0xBC: "ẳ", 0xBD: "ẵ", 0xBE: "ắ", 0xC6: "ặ",
    0xC7: "ầ", 0xC8: "ẩ", 0xC9: "ẫ", 0xCA: "ấ", 0xCB: "ậ",
    0xCC: "è", 0xCE: "ẻ", 0xCF: "ẽ", 0xD0: "é", 0xD1: "ẹ",
    0xD2: "ề", 0xD3: "ể", 0xD4: "ễ", 0xD5: "ế", 0xD6: "ệ",
    0xD7: "ì", 0xD8: "ỉ", 0xDC: "ĩ", 0xDD: "í", 0xDE: "ị",
    0xDF: "ò", 0xE1: "ỏ", 0xE2: "õ", 0xE3: "ó", 0xE4: "ọ",
    0xE5: "ồ", 0xE6: "ổ", 0xE7: "ỗ", 0xE8: "ố", 0xE9: "ộ",
    0xEA: "ờ", 0xEB: "ở", 0xEC: "ỡ", 0xED: "ớ", 0xEE: "ợ",
    0xEF: "ù", 0xF1: "ủ", 0xF2: "ũ", 0xF3: "ú", 0xF4: "ụ",
    0xF5: "ừ", 0xF6: "ử", 0xF7: "ữ", 0xF8: "ứ", 0xF9: "ự",
    0xFA: "ỳ", 0xFB: "ỷ", 0xFC: "ỹ", 0xFD: "ý", 0xFE: "ỵ",
    0x2212: "ư",  # font Type3 TTxxx đặt glyph 0xAD tên "minus"
    0x03BC: "à",  # AutoCAD PDFIMPORT đọc byte 0xB5 thành 'μ' (Greek mu) – benchmark 09/12/2026
}
_UNICODE_FONTS = re.compile(r"^(Arial|Times|Calibri|Tahoma|Verdana|Segoe|Courier|Symbol|ISOCP|GDT|txt|romans|simplex)",
                            re.I)


def _base(font):
    # bỏ đường dẫn, tiền tố subset "ABCDEF+", dấu chấm đầu (.VnTime) và hậu tố ",Bold"
    return (font or "").replace("\\", "/").split("/")[-1].split("+")[-1].lstrip(".").split(",")[0]


def is_tcvn3_font(font):
    """Font thuộc bảng mã TCVN3: tên bắt đầu bằng 'Vn' (.VnTime, VnArialH, VNTIME.SHX…) hoặc Type3 TTxxxtNN."""
    f = _base(font)
    if f.lower().startswith("vn"):
        return True
    if _UNICODE_FONTS.match(f):
        return False
    return bool(re.match(r"^TT[0-9A-F]+t\d+$", f))


def is_upper_font(font):
    """Font chữ hoa của bộ ABC (VnArialH, .VnTimeH, VNTIMEH.SHX…): mã chữ thường hiển thị thành chữ hoa."""
    f = _base(font)
    stem = f.rsplit(".", 1)[0] if f.lower().endswith((".shx", ".ttf")) else f
    return stem.lower().startswith("vn") and stem.endswith("H")


_VN_UNICODE = re.compile(r"[ĂăĐđĨĩŨũƠơƯưẠ-ỹ]")
_COMMON_SYMBOLS = {0xD7, 0xD8}           # × và Ø: gặp thường xuyên trong bản vẽ Unicode (TCVN3 là ì, ỉ)
# chữ có dấu tiếng Việt nằm sẵn trong Latin-1: câu Unicode như "Ke góc tam giác vuông" chỉ có các chữ này
_VN_LATIN1 = set("àáâãèéêìíòóôõùúýÀÁÂÃÈÉÊÌÍÒÓÔÕÙÚÝ")
_WORD = re.compile(r"[^\W\d_]+")


def looks_tcvn3(text):
    """Chuỗi trông như TCVN3 (dùng khi không biết font, ví dụ DWG cũ).
    Chữ Unicode tiếng Việt cũng có các ký tự Latin-1 trùng vùng mã TCVN3 (é, ê, á, ô…), nên:
    - có chữ Việt Unicode ngoài Latin-1 (ă, đ, ơ, ư, ấ, ế…) → không phải TCVN3;
    - dấu hiệu mạnh: ký tự 0xA1–0xBE (¡ ¢ £ … ® µ ¸ ¹ – là Ă Â Ê Ô Ơ Ư Đ ă â ê ô ơ ư đ à á ạ… trong TCVN3),
      hầu như không xuất hiện trong chữ Unicode;
    - còn lại cần ≥ 2 ký tự đặc trưng (bỏ qua × và Ø) – một chữ 'é' đơn lẻ không đủ."""
    s = text or ""
    if _VN_UNICODE.search(s):
        return False
    codes = [ord(c) for c in s if ord(c) in _MAP and ord(c) not in (0x2212, 0x03BC)]
    if any(0xA1 <= o <= 0xBE for o in codes):
        return True
    # chữ hoa Latin-1 (Õ, Ð, Ç…) dính liền chữ thường: 'tiÕt', 'ThÐp' – chữ Unicode không viết hoa giữa từ
    for i, c in enumerate(s):
        o = ord(c)
        if 0xC6 <= o <= 0xDE and o in _MAP and o not in _COMMON_SYMBOLS and any(
                0 <= j < len(s) and s[j].islower() for j in (i - 1, i + 1)):
            return True
    # mọi ký tự có dấu đều là chữ Việt hợp lệ trong Latin-1 và câu đủ dài (≥ 3 từ): câu TCVN3 dài cỡ này gần như
    # luôn có ký tự 0xA1–0xBE (ă â ê ô ơ ư đ, à á ả ã ạ…) – coi là Unicode. Câu ngắn vẫn mơ hồ ("Tê sè" = "Tờ số").
    # Trước đây "Ke góc tam giác vuông" (Unicode) bị nhận là TCVN3 – kịch bản nâng cao N06
    marks = [c for c in s if ord(c) in _MAP and ord(c) not in (0x2212, 0x03BC)]
    if marks and all(c in _VN_LATIN1 for c in marks) and len(_WORD.findall(s)) >= 3:
        return False
    return sum(1 for o in codes if o not in _COMMON_SYMBOLS) >= 2


def decode(text, font=""):
    """Giải mã nếu font là TCVN3; font rỗng thì chỉ giải mã khi chuỗi có ký tự đặc trưng TCVN3."""
    if font:
        if not is_tcvn3_font(font):
            return text
    elif not looks_tcvn3(text):
        return text
    if font and is_upper_font(font):
        return text.translate(_MAP).upper()
    # cả dòng gõ chữ hoa ASCII (≥ 2 chữ, không chữ thường nào): font H – kể cả từ chỉ có 1 chữ ASCII như "Tù"
    # ("VIÖN Tù §éNG HãA KTQS" ở font Type3 TT312t00 không cho biết là font H – trước đây ra "VIỆN Tự ĐỘNG…")
    line_letters = [c for c in text if c.isascii() and c.isalpha()]
    upper_line = len(line_letters) >= 2 and all(c.isupper() for c in line_letters)
    words = []
    for raw in re.split(r"(\s+)", text):
        out = raw.translate(_MAP)
        letters = [c for c in raw if c.isascii() and c.isalpha()]
        if (len(letters) >= 2 or (upper_line and letters)) and all(c.isupper() for c in letters) and out != raw:
            # từ gõ chữ hoa ASCII + mã dấu chữ thường => font H (tên font không cho biết).
            # Từ đứng một mình cần >= 2 chữ ASCII để không biến "Vỏ" (viết hoa đầu câu) thành "VỎ".
            out = out.upper()
        words.append(out)
    return "".join(words)
