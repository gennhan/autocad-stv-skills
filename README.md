# AutoCAD STV Skills

Skill (định dạng Agent Skills, dùng được trên Claude Code và Google Antigravity) để dựng và chuẩn hóa bản vẽ cơ khí 2D trong AutoCAD theo TCVN. Thuộc bộ công cụ STV, cùng với STVPlot và STV Mechanical Standard.

Phiên bản: xem `VERSION`. **Người dùng đọc [HUONG-DAN-SU-DUNG.md](HUONG-DAN-SU-DUNG.md).**

## Các luồng
| Luồng | Lệnh | Nội dung |
|---|---|---|
| W1 – PDF vector → DWG | `scripts/pdf_to_dwg.py` | Lõi pdfparse (`scripts/pdf/`): nét theo layer TCVN, chữ Unicode, DIMENSION thật, đọc khung tên, chồng hình hai chiều, kiểm lại DWG trong AutoCAD |
| W2 – ảnh/scan → DWG | `scripts/image_to_dwg.py` | Nắn khung, khổ giấy theo khung tên, vector hóa nét, ảnh cắt vùng chữ cho agent đọc, chồng hình raster |
| W3 – rà soát, sửa DWG theo TCVN | `scripts/tcvn_audit.py`, `tcvn_fix.py` | Chữ TCVN3 → Unicode, layer, dimstyle, khung, mục C10 tự kiểm; sửa trên bản sao, báo cáo trước/sau |
| W4 – vẽ từ spec | `scripts/draw_spec.py` | Spec `stv.dwg/1.0` → DXF (ezdxf) / DWG (AutoCAD): hình học, kích thước, hatch, mleader, số vị trí, nhám, GD&T, khung tên mẫu |
| Phụ trợ | `tcvn_setup.py`, `tao_bang_ke.py`, `stvplot_run.py`, `inspect_dwg.py`, `tao_khung.py` | Template TCVN, bảng kê A4, in PDF bằng STVPlot, kiểm DWG, trích khung mẫu cơ quan |

## Cài đặt
```bash
git clone --recurse-submodules <repo> AutoCAD-STV-Skills
py -3.14 -m pip install --user pywin32 ezdxf opencv-python-headless pillow pytest pymupdf
py -3.14 -X utf8 -m pytest -q tests
```
Chép `config/site.example.json` thành `config/site.local.json` và sửa cho đúng máy. Nơi đặt skill cho từng nền tảng: HUONG-DAN-SU-DUNG.md §2.

## Cấu trúc
```
SKILL.md              định tuyến cho agent
HUONG-DAN-SU-DUNG.md  hướng dẫn người dùng
config/               cấu hình theo máy (site.local.json không đưa lên Git)
data/                 ánh xạ TCVN → AutoCAD, W1, W3, khung mẫu, bảng kê
standards/            submodule STV Mechanical Standard @ v1.1.0
references/           R1 spec · R2 nghiệm thu · R3 kết nối · R4 ánh xạ TCVN · R5 khung mẫu · W1–W4
scripts/              lệnh chính · lib/ · pdf/ (W1) · image/ (W2)
samples/              spec, PDF, DXF mẫu tổng hợp (không lấy bản vẽ khách hàng)
tests/                pytest offline (kể cả đường chuẩn của eval)
evals/                kich_hoat.json + 5 tình huống theo định dạng `claude plugin eval`
```

Yêu cầu: Windows, AutoCAD (đã thử 2027), Python 3.14. Phần chạy không cần AutoCAD: kiểm spec, ghi DXF, test. Nguồn tham khảo và giấy phép thư viện: `NOTICE.md`.
