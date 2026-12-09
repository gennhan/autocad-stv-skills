# W5 – DWG nguồn: hồ sơ, bản sao chính xác, đối chứng, trích spec

Khi người dùng **có sẵn DWG/DXF** và cần: biết bản vẽ gồm những gì, chép nguyên sang file mới, dựng lại bằng mã nguồn kiểm tra được, hoặc so hai bản vẽ. Kế thừa luồng "Source DWG" của repo tham khảo (`dwg_prompt_builder.py`, `dwg_redraw.py`, xem `NOTICE.md`), viết lại trên lõi chung của skill.

## Lệnh
```
scripts/dwg_profile.py --dwg nguon.dwg [--md nguon.ho_so.md] [--report r.json]     # hồ sơ (chỉ đọc)
scripts/dwg_copy.py    --src nguon.dwg --out ban_sao.dwg [--chi-dang-dung] [--chi-model] [--report r.json]
scripts/dwg_compare.py --a nguon.dwg --b dich.dwg [--che-do chep|chep_dang_dung|dung_lai] [--report r.json]
scripts/dwg_to_spec.py --dwg nguon.dwg --out nguon.spec.json [--dung-lai moi.dwg] [--report r.json]
```
Tất cả nhận `.dwg` hoặc `.dxf`. DWG được AutoCAD (phiên riêng) lưu **bản sao** thành DXF tạm rồi đọc bằng ezdxf. File nguồn không bị mở để ghi. Đích trùng tên thì `dwg_copy` thêm hậu tố thời gian, không ghi đè.

## Chọn cách dựng lại
| Người dùng cần | Lệnh | Kết quả |
|---|---|---|
| Bản sao giống hệt (giao nộp, tách file, file mẫu/template) | `dwg_copy.py` | Nguyên file: mọi entity, layout, thiết lập in **và cả định nghĩa không dùng** (block khung tên, layer, kiểu chữ, dimstyle, linetype) |
| Bản sao gọn, bỏ định nghĩa thừa (như PURGE) | `dwg_copy.py --chi-dang-dung` | Entity của model và từng layout; chỉ layer, kiểu, block đang dùng đi theo |
| Mã nguồn tái tạo được, sửa được tham số | `dwg_to_spec.py` → `draw_spec.py` (hoặc `spec_to_lisp.py`) | Spec JSON; vẽ lại theo TCVN (kiểu chữ, dimstyle TCVN; layer giữ tên gốc) |
| Chuẩn hóa theo TCVN | W3 (`tcvn_audit.py`, `tcvn_fix.py`) | Xem `W3_chuan-hoa-dwg-tcvn.md` |

## Hồ sơ bản vẽ (`dwg_profile.py`)
Markdown dùng làm "prompt riêng" của bản vẽ đó. Nội dung:
1. Định danh: sha256, phiên bản DWG, INSUNITS, phân loại (`chi_tiet`, `ban_ve_lap`, `bang_ke`, `khung_mau`, `chi_hinh_hoc`) kèm lý do.
2. Khung khổ A0–A4 nhận được và thuộc tính khung tên.
3. Lệnh dựng lại khuyến nghị.
4. Phân bố entity theo **từng không gian** (Model, mỗi layout). Kích thước tách theo kiểu, ví dụ `DIMENSION:linear`, `DIMENSION:diameter`.
5. Các bảng: layer (kèm số entity), block (số lần chèn, thuộc tính, xref), kiểu chữ (font, SHX không Unicode, annotative, đang dùng), dimstyle, kích thước (trị số đo, chữ).
6. Tiêu chí nghiệm thu và rủi ro: proxy, ACIS, ảnh raster, xref, SHX, chữ TCVN3, annotative, kích thước ghi đè chữ, kích thước tọa độ.

Phân loại dựa trên: block khung tên BK hoặc chữ "Bảng kê" → bảng kê; tiêu đề Vị trí/Ký hiệu/Số lượng hoặc ≥ 3 MLEADER → bản vẽ lắp; có kích thước → chi tiết.

## Bản sao chính xác (`dwg_copy.py`)
**Mặc định – chép nguyên** (khi người dùng nói "chép nguyên", "giữ nguyên", hoặc nguồn là file mẫu/template):
- Cùng định dạng (DWG → DWG): sao nguyên byte, kiểm sha256 nguồn = đích. Khác định dạng (DXF → DWG): AutoCAD mở **bản sao tạm** chỉ đọc rồi `SaveAs` (không mở chính file nguồn, nên không đổi tên tài liệu người dùng đang mở khi `--attach`).
- Giữ mọi định nghĩa, kể cả không được dùng: với file mẫu, block như `Khung ten BK`, `Khung A4 Dung` không được chèn vẫn là nội dung.
- Đối chứng chế độ `chep`: thiếu **bất kỳ** block, layer, kiểu chữ, dimstyle, linetype nào là **lỗi** (`fail`).

**`--chi-dang-dung`** (`--chi-model` kéo theo): bản vẽ mới tạo **không dùng template**; `CopyObjects` chép model space, rồi từng layout theo thứ tự tab. Layout được tạo cùng tên, `CopyFrom` chép khổ giấy, máy in và bảng nét in; layout mặc định thừa bị xóa. AutoCAD chỉ kéo theo định nghĩa đang dùng, nên định nghĩa không dùng bị thiếu chỉ ghi thông tin (đối chứng `chep_dang_dung`), kèm số lượng trong `next_actions`.
- Nếu viewport chính của layout không chép được thì bỏ nó (AutoCAD tự tạo lại) và ghi thông tin.
- Báo cáo có `metrics.dinh_nghia` (số block/layer/kiểu/dimstyle/linetype nguồn, đích, thiếu) và `metrics.doi_chung.kich_thuoc_file`.
- Khác bản gốc tham khảo: chép **mọi** layout (bản gốc chỉ chép layout đang mở); không `taskkill` AutoCAD; không gắn vào phiên người dùng trừ khi có `--attach`.

## Đối chứng (`dwg_compare.py`)
| Mục | `chep` (`chep_dang_dung`) | `dung_lai` |
|---|---|---|
| Không gian có trong nguồn | cần duyệt | chỉ Model |
| Số entity, phân bố loại mỗi không gian | cần duyệt | thông tin |
| Số kích thước | **lỗi (fail)** | **lỗi (fail)** |
| Trị số đo từng kích thước | cần duyệt | cần duyệt |
| Bao hình toàn bộ (dung sai 0,01 + 1e-6 × cỡ bản vẽ) | cần duyệt | thông tin |
| Bao hình phần hình học (bỏ chữ, kích thước, block, viewport) | – | cần duyệt |
| Layer (số entity), block (số lần chèn), nội dung chữ | cần duyệt | thông tin |
| Kiểu chữ / dimstyle **đang dùng** bị thiếu | cần duyệt | thông tin |
| Định nghĩa không dùng (block, layer, kiểu chữ, dimstyle, linetype) bị thiếu | **lỗi** (thông tin) | không kiểm |

Dựng lại dùng bao hình phần hình học vì chữ và kích thước do ezdxf và AutoCAD đặt lệch nhau chút ít (đã thấy 0,8 mm trên bản vẽ có kích thước song song).

## Trích spec (`dwg_to_spec.py`)
Chỉ trích model space. Layout giấy có nội dung thì ghi vào mục cần duyệt (dùng `dwg_copy` để giữ layout).

| DWG | Spec | Ghi chú |
|---|---|---|
| LINE, CIRCLE, ARC, ELLIPSE | cùng tên | |
| LWPOLYLINE không cung | `polyline` | có cung (bulge) → phân rã thành line/arc |
| POLYLINE 2D | phân rã | 3D/lưới → cần duyệt |
| SPLINE | `spline` (fit points, không có thì control points `fit: false`) | bậc ≠ 3 ghi chú |
| TEXT, ATTRIB | `text` (căn, xoay, hệ số rộng) | chữ TCVN3 giải mã sang Unicode; kiểu chữ đổi sang TCVN |
| MTEXT | `mtext` | bề rộng 0 → ước theo số ký tự |
| DIMENSION | `linear/aligned/diameter/radial/angular_dimension` | chữ có `<>` → thay trị số hiển thị (DIMDEC, DIMRND); ghi đè giữ nguyên văn; DIMLFAC → `measure_factor`; dung sai; vị trí chữ người dùng đặt → `text_point` |
| HATCH | `hatch` | biên có cung → đa giác (sai ≤ 0,01) |
| MULTILEADER | `mleader` (gạch chân, kiểu đầu) | |
| TOLERANCE + LEADER | `gdt` (frames, leader) | ký hiệu lạ → cần duyệt |
| LEADER lẻ | `polyline` (inferred) | cần duyệt: mất mũi tên |
| INSERT `STV_KHUNG_A*` + `STV_KHUNG_TEN*` | `metadata.khung` (`mac_dinh: false`, `thuoc_tinh`) | |
| INSERT `STV_NHAM*` (+ `STV_NHAM_NGOAC`) | `roughness` (+ `chung`) | |
| INSERT khác | phân rã (tối đa 4 cấp), `source_refs` ghi `block:<tên>` | ghi chú "mất cấu trúc block" |
| POINT, ACIS, proxy, ảnh, ordinate… | – | cần duyệt (không bỏ im lặng) |

`--dung-lai moi.dxf|moi.dwg`: vẽ spec ra file mới và đối chứng ở chế độ `dung_lai`.

## Kiểm (09/12/2026, AutoCAD 2027, phiên riêng)
- `Template\Mau A3.dwg` (535 entity, 662 block định nghĩa, 2 được chèn, 533 MTEXT): hồ sơ đúng phân loại `khung_mau`, khổ A3. Bản 1.1.0 chép bằng `CopyObjects` báo `pass` dù mất 660 block, 41 layer, 38 kiểu chữ, 14 dimstyle (5,2 MB → 38 KB) – lỗi tìm ra khi thử mục 7, sửa ở 1.1.1: mặc định chép nguyên, đối chứng đủ định nghĩa.
- DWG tổng hợp có 2 layout (viewport, chữ, đường tròn) và block có thuộc tính: `dwg_copy` → `pass` cả ba không gian.
- `Test_Skill\ket_qua\TD-01_Tam_de.dwg`: DWG → spec (30 entity, 0 mục chưa ánh xạ) → DWG → đối chứng `pass` (33 → 33 entity, 8/8 kích thước cùng trị số).
- Bốn mẫu `samples/*.json` vẽ bằng ezdxf và bằng COM: khứ hồi `pass`.
