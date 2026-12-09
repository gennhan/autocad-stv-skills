# AutoCAD STV Skills

Skill (định dạng Agent Skills, dùng được trên Claude Code, Google Antigravity và Codex) để dựng, sao chép và chuẩn hóa bản vẽ cơ khí trong AutoCAD theo TCVN. Thuộc bộ công cụ STV, cùng với STVPlot và STV Mechanical Standard.

Phiên bản: xem `VERSION`. **Người dùng đọc [HUONG-DAN-SU-DUNG.md](HUONG-DAN-SU-DUNG.md).**

## Các luồng
| Luồng | Lệnh | Nội dung |
|---|---|---|
| W1 – PDF → DWG | `scripts/pdf_to_dwg.py` | Lõi pdfparse (`scripts/pdf/`): nét theo layer TCVN, chữ Unicode, DIMENSION thật, đọc khung tên, chồng hình hai chiều, kiểm lại DWG trong AutoCAD. `--che-do tho`: mọi path của PDF bất kỳ theo mm tờ giấy |
| W2 – ảnh/scan → DWG | `scripts/image_to_dwg.py`, `kiem_anh.py` | Cửa kiểm ảnh theo profile; nắn khung, khổ giấy theo khung tên, vector hóa nét, ảnh cắt vùng chữ cho agent đọc, chồng hình raster. `--che-do tu-do`: ảnh bất kỳ (chụp màn hình nền tối, phác thảo) |
| W3 – rà soát, sửa DWG theo TCVN | `scripts/tcvn_audit.py`, `tcvn_fix.py` | Chữ TCVN3 → Unicode, layer, dimstyle, chữ nghiêng, khung, mục C10 tự kiểm; sửa trên bản sao, báo cáo trước/sau |
| W4 – vẽ từ spec | `scripts/draw_spec.py` | Spec `stv.dwg/1.0` → DXF (ezdxf) / DWG (AutoCAD): hình học, kích thước, hatch, mleader, số vị trí, nhám, GD&T, bảng, block, khung tên mẫu; chỉ hình học, paper space, template, font |
| W5 – DWG nguồn | `scripts/dwg_profile.py`, `dwg_copy.py`, `dwg_compare.py`, `dwg_to_spec.py` | Hồ sơ bản vẽ (prompt riêng), bản sao chính xác mọi layout, đối chứng hai bản vẽ, trích DWG thành spec |
| W6 – tham số, AutoLISP, 3D | `draw_spec.py --param`, `scripts/spec_to_lisp.py` | Biểu thức theo tham số, AutoLISP tham số hóa chạy thử + đối chứng trong AutoCAD, khối 3D đùn/xoay + boolean |
| Nghiệm thu | `xem_truoc.py`, `so_chong_hinh.py`, `inspect_dwg.py` | Xem trước PNG/PDF khổ cố định, chồng hình có điểm neo (homography), kiểm DWG theo spec, manifest |
| Phụ trợ | `tcvn_setup.py`, `tao_bang_ke.py`, `stvplot_run.py`, `tao_khung.py` | Template TCVN, bảng kê A4, in PDF bằng STVPlot, trích khung mẫu cơ quan |

## Cài đặt
```bash
git clone --recurse-submodules <repo> AutoCAD-STV-Skills
py -3.14 -m pip install --user -r requirements.txt
py -3.14 -X utf8 scripts/kiem_moi_truong.py
py -3.14 -X utf8 -m pytest -q tests
```
Chép `config/site.example.json` thành `config/site.local.json` và sửa cho đúng máy. Nơi đặt skill cho từng nền tảng (Claude Code, Antigravity, ứng dụng Claude, Codex): HUONG-DAN-SU-DUNG.md §2. Codex đọc thêm `agents/openai.yaml`.

## Cấu trúc
```
SKILL.md              định tuyến cho agent
HUONG-DAN-SU-DUNG.md  hướng dẫn người dùng
agents/openai.yaml    thông tin hiển thị cho Codex
config/               cấu hình theo máy (site.local.json không đưa lên Git)
data/                 ánh xạ TCVN → AutoCAD, W1, W3, khung mẫu, bảng kê
standards/            submodule STV Mechanical Standard @ v1.1.0
references/           R1 spec · R2 nghiệm thu · R3 kết nối · R4 ánh xạ TCVN · R5 khung mẫu · W1–W6
scripts/              lệnh chính · lib/ · pdf/ (W1) · image/ (W2, chồng hình)
samples/              spec, PDF, DXF mẫu tổng hợp (không lấy bản vẽ khách hàng)
tests/                pytest offline (kể cả đường chuẩn của eval)
evals/                kich_hoat.json, chon_luong.json + 9 tình huống theo định dạng `claude plugin eval`
```

Yêu cầu: Windows, AutoCAD (đã thử 2027), Python 3.14. Phần chạy không cần AutoCAD: kiểm spec, ghi DXF, xem trước, chồng hình, sinh AutoLISP, test. Nguồn tham khảo, bảng kế thừa chức năng và giấy phép thư viện: `NOTICE.md`.
