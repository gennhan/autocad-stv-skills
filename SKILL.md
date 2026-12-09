---
name: autocad-stv
description: AutoCAD STV Skills – dựng, vẽ và chuẩn hóa bản vẽ cơ khí 2D trong AutoCAD (DWG/DXF) theo TCVN. Dùng khi người dùng cần: chuyển PDF bản vẽ (vector hoặc scan) hay ảnh chụp bản vẽ giấy thành DWG; vẽ bản vẽ chi tiết/lắp từ kích thước mô tả hoặc spec JSON (khung tên mẫu cơ quan, kích thước DIMENSION, mặt cắt, số vị trí, ký hiệu nhám, dung sai hình học); lập tờ bảng kê A4; tạo template .dwt với layer, nét, kiểu chữ Arial nghiêng, dimstyle TCVN (mũi tên 30°, dấu phẩy thập phân); rà soát hoặc sửa DWG cũ theo TCVN, kể cả chữ TCVN3 (.VnTime, VN*.SHX) lỗi font; kiểm cấu trúc DWG; in PDF hàng loạt theo khung bằng STVPlot. Từ khóa: AutoCAD, DWG, DXF, redraw, PDF to DWG, image/scan to CAD, khung tên, bảng kê, layer TCVN, dimstyle. Điều khiển AutoCAD qua COM trên phiên riêng hoặc nodal-acad MCP. Không dùng cho mô hình 3D hay bản vẽ Inventor/SolidWorks/Revit, cho việc chỉ tra trị số tiêu chuẩn (dung sai, nhám) mà không vẽ, hay trích bảng từ PDF sang Excel.
---

# AutoCAD STV Skills

Skill **thao tác AutoCAD**. Trị số tiêu chuẩn (nét, chữ, kích thước, khung tên, dung sai…) lấy từ **STV Mechanical Standard** nhúng ở `standards/` (đọc `standards/SKILL.md` khi cần tra). Mọi đường dẫn dưới đây tính từ thư mục chứa file này; dựng đường dẫn đầy đủ trước khi chạy script.

## Nguyên tắc bắt buộc
1. **Không đụng phiên AutoCAD người dùng đang làm việc.** Script mặc định mở phiên AutoCAD riêng rồi tự đóng. Chỉ dùng `--attach` khi người dùng yêu cầu. Không bao giờ ghi đè file nguồn: luôn ghi ra file mới.
2. **Không ghi cứng trị số tiêu chuẩn trong code.** Thiết lập CAD nằm ở `data/tcvn_cad.json` (có trích nguồn tới `standards/`). Trị số gắn **[KN]** (kinh nghiệm) phải báo cho người dùng.
3. **Mọi luồng hội tụ về một spec** `stv.dwg/1.0` → `scripts/draw_spec.py` → DXF/DWG chuẩn TCVN → `scripts/inspect_dwg.py` → báo cáo JSON. Kiểm spec trước khi mở AutoCAD.
4. **Ghi rõ bằng chứng.** Mỗi trị số quan trọng có `evidence_level`: `known`, `scaled`, `inferred`, `unreadable`. Không im lặng chọn giữa hai số mâu thuẫn: đưa vào `needs_review`.
5. **Kết luận theo trạng thái** của báo cáo: `pass`, `pass_with_warnings`, `needs_review`, `blocked`, `fail` (`references/R2_nghiem-thu.md`). Báo đúng trạng thái, kể cả khi không đạt.
6. Kích thước giữ trị số đo (`<>`). Chỉ ghi đè chữ khi chữ khác hình, và việc ghi đè phải được báo.

## Chọn luồng
| Việc người dùng cần | Luồng | Trạng thái |
|---|---|---|
| Vẽ bản vẽ 2D từ thông số/đặc tả | W4 – `draw_spec.py` | Dùng được: hình học, kích thước, hatch, mleader, số vị trí, nhám, GD&T, bảng kê, khung tên. Đọc `references/W4_ve-tu-dong-tu-spec.md` |
| Tờ bảng kê A4 (TCVN 3824) | `tao_bang_ke.py` | Dùng được |
| In PDF theo khung (STVPlot) | `stvplot_run.py` | Dùng được (nạp STVPlot vào phiên AutoCAD riêng) |
| Khung bản vẽ / khung tên A0–A4 theo mẫu cơ quan | `lib/khung.py`, `tcvn_setup.py --khung` | Dùng được. Đọc `references/R5_khung-ban-ve-mau.md` |
| Tạo template / áp layer, nét, dimstyle TCVN | `tcvn_setup.py` | Dùng được |
| Kiểm cấu trúc một DWG | `inspect_dwg.py` | Dùng được |
| Dựng DWG từ PDF vector | W1 – `pdf_to_dwg.py` | Dùng được. Đọc `references/W1_pdf-vector-sang-dwg.md` |
| Rà soát – sửa DWG có sẵn theo TCVN, chuyển chữ TCVN3 | W3 – `tcvn_audit.py`, `tcvn_fix.py` | Dùng được. Đọc `references/W3_chuan-hoa-dwg-tcvn.md` |
| Dựng DWG từ ảnh/scan | W2 – `image_to_dwg.py` | Dùng được: nét tự động, chữ do agent đọc từ ảnh cắt. Đọc `references/W2_anh-scan-sang-dwg.md` |
| Có sẵn DWG: hồ sơ bản vẽ, bản sao chính xác (mọi layout), trích spec để dựng lại, so hai bản vẽ | W5 – `dwg_profile.py`, `dwg_copy.py`, `dwg_to_spec.py`, `dwg_compare.py` | Dùng được. Đọc `references/W5_dwg-nguon.md` |

Luồng chưa xong: nói rõ với người dùng, không tự chế quy trình thay thế âm thầm.

## Lệnh chính (Python 3.14: `py -3.14 -X utf8`)
```
scripts/validate_spec.py --spec spec.json [--profile thiet-ke] [--report r.json]
scripts/draw_spec.py --spec spec.json --out ra.dxf                 # ezdxf, không cần AutoCAD
scripts/draw_spec.py --spec spec.json --out ra.dwg                 # ezdxf + AutoCAD chuyển DXF→DWG
scripts/draw_spec.py --spec spec.json --out ra.dwg --backend com   # vẽ trực tiếp trong AutoCAD
scripts/draw_spec.py --spec spec.json --dry-run                    # chỉ kiểm, in thiết lập
scripts/tcvn_setup.py --out STV_TCVN_A3.dwt --kho-giay A3 --com    # template TCVN
scripts/tcvn_setup.py --out STV_A3.dwt --kho-giay A3 --khung --com # template có khung + khung tên mẫu cơ quan
scripts/tcvn_setup.py --in cu.dwg --out cu_tcvn.dwg --com          # áp thiết lập vào bản sao
scripts/inspect_dwg.py --dwg ra.dwg --kho-giay A3 --report i.json
scripts/image_to_dwg.py --anh scan.png --out ra.dxf --ty-le 1:2     # W2 lượt 1: nét + ảnh cắt vùng chữ
scripts/image_to_dwg.py --anh scan.png --out ra.dxf --chu chu.json  # W2 lượt 2: thêm chữ agent đã đọc
scripts/tcvn_audit.py --in cu.dwg                                   # W3: rà soát (chỉ đọc) + hồ sơ .md
scripts/tcvn_fix.py --in cu.dwg --out cu_tcvn.dwg                   # W3: sửa trên bản sao, báo cáo trước/sau
scripts/stvplot_run.py --dwg ra.dwg --out ra.pdf                   # in PDF bằng STVPlot (khung = block)
scripts/tao_bang_ke.py --in bk.csv --out bk.dwg --ky-hieu X --ten Y # tờ bảng kê A4
scripts/pdf_to_dwg.py --pdf bv.pdf --page 3 --out ra.dwg           # W1: PDF vector → DWG + chồng hình
scripts/pdf_to_dwg.py --pdf bv.pdf --page 3 --out ra.dxf --meta m.json   # khai báo khung tên khi đọc sai
scripts/dwg_profile.py --dwg nguon.dwg --md nguon.ho_so.md           # W5: hồ sơ bản vẽ (chỉ đọc)
scripts/dwg_copy.py --src nguon.dwg --out ban_sao.dwg                # W5: bản sao chính xác + đối chứng
scripts/dwg_to_spec.py --dwg nguon.dwg --out nguon.spec.json --dung-lai moi.dwg   # W5: trích spec, vẽ lại, đối chứng
scripts/dwg_compare.py --a nguon.dwg --b dich.dwg [--che-do dung_lai]  # W5: so hai bản vẽ
```
W5: khi người dùng chỉ cần chép bản vẽ thì dùng `dwg_copy` (giữ nguyên mọi thứ); cần sửa tham số hoặc chuẩn TCVN thì `dwg_to_spec` rồi vẽ lại. Mất kích thước là `fail`.
W1: báo cáo `*.bao_cao.json` cho trạng thái; `needs_review` thường do tỷ lệ khung tên khác tỷ lệ đo, kích thước lệch hình, hoặc chữ đã thành nét. Gửi người dùng ảnh `*.chong_hinh.png` kèm danh sách mục cần duyệt.
Khổ giấy chọn nhóm nét: A4–A3 → 0,5/0,25; A2–A0 → 0,7/0,35 (`standards/…/C02` §2.2).

## Cài đặt môi trường (một lần)
- `py -3.14 -m pip install --user pywin32 ezdxf opencv-python-headless pillow pytest` (PyMuPDF đã có).
- Chép `config/site.example.json` → `config/site.local.json`, sửa phiên bản/ProgID AutoCAD nếu khác.
- nodal-acad MCP (tùy chọn): người dùng gõ `NODALMCPSTART` trong AutoCAD để bật cầu nối.
- Kiểm offline: `py -3.14 -X utf8 -m pytest -q tests`.

## Tài liệu
- `references/00_index.md` – mục lục.
- `references/R1_spec-stv-dwg.md` – cấu trúc spec, entity, ràng buộc.
- `references/R2_nghiem-thu.md` – profile, trạng thái, report contract.
- `references/R3_ket-noi-autocad.md` – COM/MCP, lỗi thường gặp, dọn phiên.
- `references/R4_anh-xa-tcvn-cad.md` – bảng layer, nét, chữ, dimstyle và nguồn.
- `references/W1_pdf-vector-sang-dwg.md` – luồng PDF vector → DWG.
- `references/R5_khung-ban-ve-mau.md` – khung A0–A4, khung tên có thuộc tính, cập nhật khi cơ quan đổi mẫu.
- `references/W4_ve-tu-dong-tu-spec.md` – entity mở rộng, bảng kê, in STVPlot.
- `references/W3_chuan-hoa-dwg-tcvn.md` – rà soát và sửa DWG có sẵn theo TCVN.
- `references/W2_anh-scan-sang-dwg.md` – ảnh/scan → DWG (hai lượt, agent đọc chữ).
- `references/W5_dwg-nguon.md` – DWG nguồn: hồ sơ, bản sao chính xác, đối chứng, trích spec.
