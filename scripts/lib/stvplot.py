# -*- coding: utf-8 -*-
"""Tìm file Lisp STVPlot (`STVPlot_V<bản>.lsp`). Tên file và tên thư mục đổi theo từng bản STVPlot, nên đường dẫn ghi
cứng trong config hỏng sau mỗi lần cập nhật."""
import re
from pathlib import Path

from . import config

_NAME = re.compile(r"STVPlot_V(\d+(?:\.\d+)*)\.lsp", re.I)       # không nhận STVPlot_Autoload.lsp


def _version(path):
    return tuple(int(x) for x in _NAME.fullmatch(path.name).group(1).split("."))


def _newest(*folders):
    """Bản mới nhất trong các thư mục (không đệ quy)."""
    files = [p for d in folders if d.is_dir() for p in d.iterdir() if _NAME.fullmatch(p.name) and p.is_file()]
    return max(files, key=_version, default=None)


def _product_dirs(root):
    return [d for d in root.iterdir() if d.is_dir() and d.name.lower().startswith("stvplot")] if root.is_dir() else []


def find_lsp(path, exact=False):
    """(Path | None, ghi chú). `path` là file .lsp, thư mục của một bản, hoặc thư mục chứa các thư mục "STVPlot …".
    File khai báo không còn (và không exact) → bản mới nhất ở cùng thư mục, rồi ở các thư mục "STVPlot …" bên cạnh;
    ghi chú nói rõ đã đổi file. Không quét chỗ nào khác."""
    text = config.expand(path).strip()
    if not text:
        return None, "chưa khai báo stvplot.lsp"
    p = Path(text)
    if p.is_file():
        return p, ""
    if p.is_dir():
        found = _newest(p) or _newest(*_product_dirs(p))
        return found, "" if found else f"không có STVPlot_V*.lsp trong {p}"
    if not exact and p.suffix.lower() == ".lsp":
        found = _newest(p.parent) or _newest(*_product_dirs(p.parent.parent))
        if found:
            return found, f"không còn {p}, dùng {found.name}"
    return None, f"không thấy STVPlot ({p})"
