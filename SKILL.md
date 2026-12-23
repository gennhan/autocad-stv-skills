---
name: autocad-stv
description: AutoCAD STV Skills – dựng, vẽ, sao chép và chuẩn hóa bản vẽ cơ khí trong AutoCAD (DWG/DXF) theo TCVN. Dùng khi cần chuyển PDF bản vẽ (vector, scan) hay ảnh chụp, ảnh chụp màn hình thành DWG; vẽ bản vẽ chi tiết/lắp từ kích thước mô tả hoặc spec JSON (khung tên mẫu cơ quan, DIMENSION, mặt cắt, số vị trí, nhám, dung sai hình học, tham số đổi được); xuất AutoLISP tái tạo bản vẽ; dựng khối 3D đơn giản (đùn, xoay) trong AutoCAD; chép nguyên một DWG, lập hồ sơ, so hai bản vẽ, trích DWG thành spec; chồng hình bản vẽ với ảnh/PDF gốc; lập bảng kê A4; tạo template .dwt (layer, nét, Arial nghiêng, dimstyle TCVN); rà soát, sửa DWG cũ theo TCVN, kể cả chữ TCVN3 lỗi font; in PDF theo khung bằng STVPlot. Từ khóa: AutoCAD, DWG, DXF, redraw, copy DWG, PDF to DWG, image to CAD, AutoLISP, 3D solid, khung tên, bảng kê, layer TCVN, dimstyle. Điều khiển AutoCAD qua COM trên phiên riêng. Không dùng cho Inventor, SolidWorks, Revit hay mô hình 3D phức tạp, cho việc chỉ tra tiêu chuẩn mà không vẽ, hay trích bảng PDF sang Excel.
---

# AutoCAD STV Skills

Skill **thao tác AutoCAD**. Trị số tiêu chuẩn (nét, chữ, kích thước, khung tên, dung sai…) lấy từ **STV Mechanical Standard** nhúng ở `standards/` (đọc `standards/SKILL.md` khi cần tra). Mọi đường dẫn dưới đây tính từ thư mục chứa file này; dựng đường dẫn đầy đủ trước khi chạy script.

## Nguyên tắc bắt buộc
1. **Không đụng phiên AutoCAD người dùng đang làm việc.** Script mặc định mở phiên AutoCAD riêng rồi tự đóng. Chỉ dùng `--attach` khi người dùng yêu cầu. Không bao giờ ghi đè file nguồn: luôn ghi ra file mới (`draw_spec` tự đổi tên khi đích đã có, trừ `--ghi-de`).
2. **Không ghi cứng trị số tiêu chuẩn trong code.** Thiết lập CAD nằm ở `data/tcvn_cad.json` (có trích nguồn tới `standards/`). Chữ: **Arial nghiêng**, không dùng chữ đứng. Trị số gắn **[KN]** (kinh nghiệm) phải báo cho người dùng.
3. **Mọi luồng hội tụ về một spec** `stv.dwg/1.0` → `scripts/draw_spec.py` → DXF/DWG chuẩn TCVN (+ ảnh `*.xem_truoc.png`, `*.manifest.json`) → `scripts/inspect_dwg.py`. Kiểm spec trước khi mở AutoCAD.
4. **Ghi rõ bằng chứng.** Mỗi trị số quan trọng có `evidence_level`: `known`, `scaled`, `inferred`, `unreadable`. Không im lặng chọn giữa hai số mâu thuẫn: đưa vào `needs_review`. Chồng hình chỉ chứng minh hình dạng, không chứng minh kích thước.
5. **Kết luận theo trạng thái** của báo cáo: `pass`, `pass_with_warnings`, `needs_review`, `blocked`, `fail` (`references/R2_nghiem-thu.md`). Báo đúng trạng thái, kể cả khi không đạt.
6. Kích thước giữ trị số đo (`<>`). Chỉ ghi đè chữ khi chữ khác hình, và việc ghi đè phải được báo.

## Chọn luồng
| Việc người dùng cần | Luồng | Đọc |
|---|---|---|
| Vẽ bản vẽ 2D từ thông số/đặc tả (hình học, kích thước, hatch, mleader, số vị trí, nhám, GD&T, bảng kê, bảng, khung tên, block) | W4 – `draw_spec.py` | `references/W4_ve-tu-dong-tu-spec.md` |
| Bản vẽ **tham số** (đổi L, B… rồi vẽ lại), xuất **AutoLISP**, khối **3D** đơn giản | W6 – `draw_spec.py --param`, `spec_to_lisp.py`, entity `solid3d` | `references/W6_tham-so-autolisp-3d.md` |
| Dựng DWG từ PDF vector (bản vẽ cơ khí) / PDF bất kỳ (sơ đồ, mặt bằng) | W1 – `pdf_to_dwg.py` / `--che-do tho` | `references/W1_pdf-vector-sang-dwg.md` |
| Dựng DWG từ ảnh/scan tờ bản vẽ / ảnh bất kỳ (chụp màn hình CAD nền tối, phác thảo) | W2 – `image_to_dwg.py` / `--che-do tu-do`; kiểm ảnh trước: `kiem_anh.py` | `references/W2_anh-scan-sang-dwg.md` |
| Rà soát – sửa DWG có sẵn theo TCVN, chuyển chữ TCVN3 | W3 – `tcvn_audit.py`, `tcvn_fix.py` | `references/W3_chuan-hoa-dwg-tcvn.md` |
| Có sẵn DWG: hồ sơ bản vẽ, bản sao chính xác (mọi layout), trích spec để dựng lại, so hai bản vẽ | W5 – `dwg_profile.py`, `dwg_copy.py`, `dwg_to_spec.py`, `dwg_compare.py` | `references/W5_dwg-nguon.md` |
| Ảnh xem trước PNG/PDF; chồng hình bản vẽ với ảnh/PDF gốc bằng điểm neo | `xem_truoc.py`, `so_chong_hinh.py` | `references/R2_nghiem-thu.md` |
| Kiểm cấu trúc DWG (đơn vị, layer bắt buộc, chỉ hình học, đối tượng lạc, khối 3D) | `inspect_dwg.py` | `references/R2_nghiem-thu.md` |
| Khung bản vẽ / khung tên A0–A4 theo mẫu cơ quan; template TCVN | `tcvn_setup.py [--khung]` | `references/R5_khung-ban-ve-mau.md` |
| Tờ bảng kê A4 (TCVN 3824); in PDF theo khung (STVPlot) | `tao_bang_ke.py`, `stvplot_run.py` | `references/W4_ve-tu-dong-tu-spec.md` |

Luồng chưa xong hoặc entity chưa hỗ trợ: nói rõ với người dùng, không tự chế quy trình thay thế âm thầm.

## Lệnh chính (`py -3.14 -X utf8`; thư mục skill có `.venv` thì dùng `.venv/Scripts/python -X utf8`)
```
scripts/validate_spec.py --spec spec.json [--profile thiet-ke] [--report r.json]
scripts/draw_spec.py --spec spec.json --out ra.dxf                 # ezdxf, không cần AutoCAD (+ xem trước, manifest)
scripts/draw_spec.py --spec spec.json --out ra.dwg [--backend com] # qua AutoCAD (com: vẽ trực tiếp, cần cho solid3d)
scripts/draw_spec.py --spec spec.json --out ra.dxf --param L=200   # bản vẽ tham số: đổi kích thước
scripts/draw_spec.py ... --chi-hinh-hoc | --bo hatch | --khong-gian paper | --template m.dwt | --font simhei.ttf
scripts/spec_to_lisp.py --spec spec.json --out ra.lsp [--chay ra_lisp.dwg]   # AutoLISP; --chay: chạy thử + đối chứng
scripts/tcvn_setup.py --out STV_A3.dwt --kho-giay A3 --khung --com # template có khung + khung tên mẫu cơ quan
scripts/inspect_dwg.py --dwg ra.dwg --kho-giay A3 [--spec spec.json] --report i.json
scripts/xem_truoc.py --in ra.dwg --png ra.png --pdf ra.pdf         # xem trước khổ cố định
scripts/so_chong_hinh.py --nguon anh.jpg --cad ra.dxf --out-dir ss [--neo neo.json]   # chồng hình có điểm neo
scripts/kiem_anh.py --anh scan.jpg --profile strict-dimensioned --don-vi mm --neo neo.json
scripts/image_to_dwg.py --anh scan.png --out ra.dxf --ty-le 1:2     # W2 lượt 1: nét + ảnh cắt vùng chữ
scripts/image_to_dwg.py --anh scan.png --out ra.dxf --chu chu.json  # W2 lượt 2: thêm chữ agent đã đọc
scripts/image_to_dwg.py --anh man_hinh.png --out ra.dxf --che-do tu-do [--mm-px 0.1]  # ảnh bất kỳ (dò cả đường tròn)
scripts/pdf_to_dwg.py --pdf bv.pdf --page 3 --out ra.dwg           # W1: PDF vector → DWG + chồng hình
scripts/pdf_to_dwg.py --pdf so_do.pdf --page 1 --out ra.dxf --che-do tho [--vung-to]   # PDF bất kỳ
scripts/tcvn_audit.py --in cu.dwg                                   # W3: rà soát (chỉ đọc) + hồ sơ .md
scripts/tcvn_fix.py --in cu.dwg --out cu_tcvn.dwg                   # W3: sửa trên bản sao, báo cáo trước/sau
scripts/dwg_profile.py --dwg nguon.dwg --md nguon.ho_so.md           # W5: hồ sơ bản vẽ (chỉ đọc)
scripts/dwg_copy.py --src nguon.dwg --out ban_sao.dwg                # W5: chép nguyên file (giữ cả block/layer không dùng) + đối chứng
scripts/dwg_to_spec.py --dwg nguon.dwg --out nguon.spec.json --dung-lai moi.dwg   # W5: trích spec, vẽ lại, đối chứng
scripts/dwg_compare.py --a nguon.dwg --b dich.dwg [--che-do dung_lai]  # W5: so hai bản vẽ
scripts/stvplot_run.py --dwg ra.dwg --out ra.pdf                   # in PDF bằng STVPlot (khung = block)
scripts/tao_bang_ke.py --in bk.csv --out bk.dwg --ky-hieu X --ten Y # tờ bảng kê A4
scripts/chay_lo.py --lenh lo.txt [--report lo.json]                 # nhiều lệnh, MỘT phiên AutoCAD (nhanh hơn ~13 s/lệnh COM)
scripts/dong_goi.py                                                 # đóng gói dist/autocad_stv.pyz chạy độc lập
```
- W5: chỉ cần chép bản vẽ thì `dwg_copy` (mặc định chép nguyên, kể cả block khung tên không chèn của file mẫu; `--chi-dang-dung` khi muốn bản gọn như PURGE); cần sửa tham số hoặc chuẩn TCVN thì `dwg_to_spec` rồi vẽ lại. Mất kích thước hoặc thiếu định nghĩa khi chép nguyên là `fail`.
- Bản vẽ có khung: `draw_spec`/`inspect_dwg` báo `trong_khung` khi hình tràn khung trong – đổi tỷ lệ (`drawing_scale "=k"`, `--param k=2`) hoặc khổ lớn hơn, không bỏ qua lỗi này.
- W1: `needs_review` thường do tỷ lệ khung tên khác tỷ lệ đo, kích thước lệch hình, hoặc chữ đã thành nét. Gửi người dùng ảnh `*.chong_hinh.png` kèm danh sách mục cần duyệt.
- Ảnh + thông số do người dùng cho: thông số là chuẩn, ảnh chỉ cho bố cục. Viết spec W4 có `params`, vẽ, rồi `so_chong_hinh.py` để so bố cục (chỉ tham khảo).
- Từ 2 lệnh qua AutoCAD trở lên (vẽ COM, inspect, dwg_copy, tcvn_fix…): ghi các lệnh vào `lo.txt` (mỗi dòng `<script> <tham số>`, đường dẫn tính từ thư mục lô) rồi chạy `chay_lo.py` – AutoCAD chỉ mở/đóng một lần. Xem `references/R3_ket-noi-autocad.md` mục Chạy lô.
- Khổ giấy chọn nhóm nét: A4–A3 → 0,5/0,25; A2–A0 → 0,7/0,35 (`standards/…/C02` §2.2).

## Cài đặt môi trường (một lần)
- `py -3.14 -m venv .venv` rồi `.venv/Scripts/python -m pip install -r requirements.txt` (hoặc `py -3.14 -m pip install --user -r requirements.txt`); kiểm máy: `scripts/kiem_moi_truong.py` (Python, thư viện, standards/, font, AutoCAD trong config).
- Chép `config/site.example.json` → `config/site.local.json`, sửa phiên bản/ProgID AutoCAD nếu khác.
- Kiểm offline: `py -3.14 -X utf8 -m pytest -q tests`.

## Tài liệu
- `references/00_index.md` – mục lục.
- `references/R1_spec-stv-dwg.md` – cấu trúc spec, entity, ràng buộc, tham số, tương thích spec v2.
- `references/R2_nghiem-thu.md` – profile, trạng thái, report contract, manifest, xem trước, chồng hình, kiểm ảnh.
- `references/R3_ket-noi-autocad.md` – COM, lỗi thường gặp, dọn phiên, chạy AutoLISP.
- `references/R4_anh-xa-tcvn-cad.md` – bảng layer, nét, chữ (Arial nghiêng), dimstyle và nguồn.
- `references/R5_khung-ban-ve-mau.md` – khung A0–A4, khung tên có thuộc tính, cập nhật khi cơ quan đổi mẫu.
- `references/W1_pdf-vector-sang-dwg.md` – PDF vector → DWG, chế độ thô.
- `references/W2_anh-scan-sang-dwg.md` – ảnh/scan → DWG (hai lượt, agent đọc chữ), chế độ tự do, cửa kiểm ảnh.
- `references/W3_chuan-hoa-dwg-tcvn.md` – rà soát và sửa DWG có sẵn theo TCVN.
- `references/W4_ve-tu-dong-tu-spec.md` – entity mở rộng, bảng, block, cờ draw_spec, bảng kê, in STVPlot.
- `references/W5_dwg-nguon.md` – DWG nguồn: hồ sơ, bản sao chính xác, đối chứng, trích spec.
- `references/W6_tham-so-autolisp-3d.md` – tham số và biểu thức, AutoLISP, khối 3D.
