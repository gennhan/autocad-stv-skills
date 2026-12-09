# AutoCAD STV Skills

Skill (định dạng Agent Skills, dùng được trên Claude Code và Google Antigravity) để dựng và chuẩn hóa bản vẽ AutoCAD theo TCVN cho cơ khí. Thuộc bộ công cụ STV, cùng với STVPlot và STV Mechanical Standard.

Phiên bản: xem `VERSION`. Đang ở **GĐ1 – khung skill và lõi dùng chung**.

## Đã có
- Spec `stv.dwg/1.0` và bộ kiểm (`scripts/validate_spec.py`).
- Vẽ spec thành DXF bằng ezdxf, thành DWG qua AutoCAD (`scripts/draw_spec.py`).
- Template và thiết lập TCVN: layer, nét ISO, text style, mũi tên 30°, dimstyle dấu phẩy (`scripts/tcvn_setup.py`).
- Kiểm cấu trúc DWG chỉ đọc (`scripts/inspect_dwg.py`).
- Giải mã chữ TCVN3 → Unicode (`scripts/lib/tcvn3.py`).
- Kết nối AutoCAD qua phiên riêng (COM) hoặc nodal-acad MCP (`scripts/lib/acad_link.py`).

## Lộ trình
| GĐ | Nội dung |
|---|---|
| 2 | W1 – PDF vector → DWG (lõi pdfparse) |
| 3 | W4 mở rộng – khung tên, bảng kê, hatch, GD&T, nhám, layout; in bằng STVPlot |
| 4 | W3 – rà soát và sửa DWG theo TCVN, chuyển chữ TCVN3 |
| 5 | W2 – ảnh/scan → DWG |
| 6 | Eval, hướng dẫn sử dụng, phát hành v1.0.0 |

## Cài đặt
```bash
git clone --recurse-submodules <repo> AutoCAD-STV-Skills
py -3.14 -m pip install --user pywin32 ezdxf opencv-python-headless pillow pytest pymupdf
```
Chép `config/site.example.json` thành `config/site.local.json` và sửa phiên bản/ProgID AutoCAD nếu cần. Chạy test offline:
```bash
py -3.14 -X utf8 -m pytest -q tests
```

## Cấu trúc
```
SKILL.md              định tuyến cho agent
config/               cấu hình theo máy
data/tcvn_cad.json    ánh xạ TCVN → cài đặt AutoCAD (có trích nguồn)
standards/            submodule STV Mechanical Standard @ v1.1.0
references/           R1 spec · R2 nghiệm thu · R3 kết nối · R4 ánh xạ TCVN
scripts/              validate_spec · draw_spec · tcvn_setup · inspect_dwg · lib/
samples/              spec mẫu tổng hợp
tests/                pytest offline
```

Yêu cầu: Windows, AutoCAD (đã thử 2027), Python 3.14. Phần chạy không cần AutoCAD: kiểm spec, ghi DXF, test.
