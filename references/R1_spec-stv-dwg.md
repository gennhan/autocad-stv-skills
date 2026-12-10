# R1 – Spec `stv.dwg/1.0`

Spec là JSON mô tả bản vẽ cần dựng, kèm nguồn gốc từng trị số. Mọi luồng (PDF, ảnh, thiết kế) sinh spec này. `scripts/draw_spec.py` vẽ spec thành DXF/DWG. Mã kiểm: `scripts/lib/spec.py`.

Kế thừa ý tưởng từ spec image-redraw v2 của repo tham khảo (xem `NOTICE.md`). Spec cũ có `"schema_version": "2.0"` vẫn đọc được: hệ thống tự gắn `schema`, phần còn lại giữ nguyên.

## Khung
```json
{
  "schema": "stv.dwg/1.0",
  "metadata": {"title": "…", "units": "mm", "profile": "thiet-ke", "kho_giay": "A3", "nhom_net": "0.5", "nguon": "…"},
  "source": {},
  "views": [],
  "calibration": [],
  "constraints": [],
  "layers": [],
  "entities": [],
  "validation": {"required_layers": [], "forbidden_entity_types": []}
}
```
- `units`: `unitless`, `mm`, `cm`, `m`, `in`, `ft`. Khi không có căn cứ tỷ lệ vật lý thì dùng `unitless`, không mặc định mm.
- `profile`: `thiet-ke`, `strict-dimensioned`, `general`, `hybrid`, `visual-trace`, `geometry-only` (xem R2).
- `kho_giay` chọn nhóm nét. `nhom_net` ghi đè trực tiếp (`0.5` hoặc `0.7`).
- `khung` (tùy chọn): `true` hoặc `{"kho", "mau": "TK"|"BK", "goc": [x, y], "thuoc_tinh": {...}, "mac_dinh": true}` – chèn khung + khung tên mẫu cơ quan (R5). `title_block` (tùy chọn): `ten`, `ky_hieu`, `vat_lieu`, `ty_le`, `khoi_luong`, `san_pham`, `to_so`, `so_to`, `chu_ky` – điền vào thuộc tính khung tên.
- `drawing_scale` (tùy chọn, mặc định 1): hệ số k của bản vẽ vẽ trong model space ở tỷ lệ 1:k (mm thật / mm giấy). Đặt DIMSCALE = k và LTSCALE = nét đậm × k. Chiều cao chữ trong entity `text` đã tính theo model nên không nhân thêm.
- `layers`: chỉ khai báo layer **thêm** ngoài bảng TCVN, dạng `{"name", "color", "linetype", "net": "dam"|"manh", "in": true}`.

## Mức bằng chứng
| `evidence_level` | Nghĩa |
|---|---|
| `known` | Người dùng cho, hoặc đọc rõ trên nguồn (số ghi kích thước) |
| `scaled` | Đo sau hiệu chuẩn có ghi lại (tọa độ vector × tỷ lệ, ảnh đã hiệu chuẩn) |
| `inferred` | Suy từ đối xứng, liên tục, kinh nghiệm |
| `unreadable` | Thấy nhưng không đọc chắc. Chữ ghi `[UNREADABLE]` |

Trường phụ cho mọi entity: `id`, `view_id`, `layer`, `color`, `linetype`, `evidence_level`, `source_refs`, `confidence` (0–1, chỉ để hỗ trợ duyệt), `notes`.

## Entity
Tọa độ là tọa độ CAD (không phải pixel). Góc tính bằng độ.

| `type` | Trường bắt buộc | Layer mặc định |
|---|---|---|
| `line` | `start`, `end` | Net dam |
| `polyline` | `points` (≥ 2), tùy chọn `closed` | Net dam |
| `rectangle` | `p1` + `p2`, hoặc `x` + `y` + `width` + `height` | Net dam |
| `circle` | `center`, `radius` | Net dam |
| `arc` | `center`, `radius`, `start_angle`, `end_angle` | Net dam |
| `center_mark` | `center`, tùy chọn `size` (tổng dài) hoặc `radius` (khi đó size = 2r + 6) | Duong tam |
| `text` | `text`, `point`, tùy chọn `height` (mặc định 3,5), `rotation`, `width_factor` (hệ số rộng chữ) | Chu |
| `mtext` | `text`, `point`, `width` | Chu |
| `linear_dimension` | `p1`, `p2`, `dimline`, tùy chọn `angle` (0 = ngang, 90 = đứng), `text` | Kich thuoc |
| `aligned_dimension` | `p1`, `p2`, `dimline`, tùy chọn `text` | Kich thuoc |
| `radial_dimension` | `center`, `chord` (điểm trên cung), tùy chọn `text` | Kich thuoc |
| `diameter_dimension` | `center`, `chord` (điểm trên đường tròn), tùy chọn `text`. Chữ nằm phía **đối diện** `chord` qua tâm (cùng chỗ ở backend dxf, com, AutoLISP từ 1.2.0) | Kich thuoc |
| `angular_dimension` | `center`, `p1`, `p2`, `dimline` (điểm trên cung kích thước). Góc đo ngược chiều kim đồng hồ từ p1 tới p2 | Kich thuoc |

**Trường tùy chọn của mọi kích thước** (GĐ2):

| Trường | Ý nghĩa | AutoCAD |
|---|---|---|
| `text_point` | Vị trí chữ | TextPosition |
| `measure_factor` | Hệ số nhân trị số đo, dùng cho hình chiếu có tỷ lệ riêng | DIMLFAC / LinearScaleFactor |
| `round_to` | Làm tròn trị số đo, ví dụ 1 hoặc 0,1 | DIMRND / RoundDistance |
| `decimals` | Số chữ số thập phân hiển thị, giữ cả số 0 cuối (`8,50`) | DIMDEC (góc: DIMADEC), DIMZIN 0 |
| `suppress` | Danh sách trong `ext1`, `ext2`, `dim1`, `dim2`: ẩn đường gióng hoặc nửa đường kích thước (kích thước nửa đối xứng) | DIMSE1/2, DIMSD1/2 |
| `tolerance` | `{"upper": 0.1, "lower": -0.05}`, sai lệch giới hạn | DIMTOL, DIMTP, DIMTM |
| `fit` | Cấp chính xác, ví dụ `H7`, nối sau trị số | chữ `<>H7` |

Layer mặc định theo loại lấy từ `data/tcvn_cad.json` → `layer_mac_dinh_theo_loai`.

**Chữ kích thước.** `text` dùng để đối chiếu với trị số AutoCAD sẽ hiển thị: đo × `measure_factor`, rồi làm tròn theo `round_to` / `decimals`. Nếu một số trong `text` trùng trị số đó (sai lệch ≤ `text_tolerance`, mặc định 0,01), kích thước giữ `<>`, nghĩa là tự đo theo hình. Phần đứng trước và sau con số được giữ lại, ví dụ:
- `Ø20` → `Ø<>`
- `2×Ø10` → `2×Ø<>`
- `M10x1,5` → `M<>x1,5`
- `(120)` → `(<>)`

Nếu không số nào trùng, chữ được ghi đè nguyên văn và báo cáo có cảnh báo.

**GĐ3 (đã có):** `hatch`, `spline`, `ellipse`, `mleader`, `balloon` (số vị trí), `roughness` (nhám), `gdt` (khung dung sai hình học), `parts_list` (bảng kê) – trường và quy tắc ở `W4_ve-tu-dong-tu-spec.md`. Khung + khung tên: `metadata.khung` (R5).

## Ràng buộc
Số hạng là số, hoặc tham chiếu `"<id>.<thuộc tính>"`. Thuộc tính gồm: `radius`, `diameter`, `length`, `width`, `height`, `dx`, `dy`, `x`, `y`.

| `type` | Trường | Kiểm |
|---|---|---|
| `sum` | `terms`, `expected`, `absolute_tolerance` | Σterms = expected |
| `difference` | như trên | terms[0] − Σ còn lại = expected |
| `equality` | như trên | mọi term = expected |
| `parallel` / `perpendicular` | `entities` (2 line), `angle_tolerance_deg` (mặc định 0,05) | lệch góc |
| `concentric` | `entities` (2 circle/arc), `tolerance` | lệch tâm |
| `equal_radius` | `entities`, `tolerance` | chênh bán kính |

Ví dụ: `{"id": "buoc-lo", "type": "sum", "terms": [30, 60, 30], "expected": "bao.width", "absolute_tolerance": 0.01}`.

## Views và hiệu chuẩn (luồng PDF/ảnh)
- `views[]`: `{"id", "name", "source_roi": [trái, trên, phải, dưới], "cad_origin", "scale_group", "rotation_degrees"}`. Mỗi vùng có tỷ lệ riêng thì là một view riêng.
- `calibration[]`: `{"id", "view_id", "method", "source_points", "cad_points", "value", "units", "evidence_level", "source_refs"}`. `method` gồm: `dimension-anchor`, `affine`, `homography`, `sheet-scale`, `vector-pdf`, `visual-only`. Với `vector-pdf`, `sheet-scale` và `visual-only`, có thể chỉ cho `value` (hệ số tỷ lệ) mà không cần cặp điểm. Homography chỉ giúp chồng hình khớp; nó không chứng minh kích thước thật.
- Spec sinh từ PDF (W1) có thêm khối `source` (file, trang, khổ giấy, phép đổi tọa độ) và `metadata.title_block`. Xem `W1_pdf-vector-sang-dwg.md`.

## Mẫu
`samples/mau_toi_thieu.json`: tấm đế 120×60 có 2 lỗ, cung, vát, 6 kích thước và 2 ràng buộc.

## GĐ7 (v1.1.0)
**Tham số.** Khối `params` và chuỗi `"=biểu thức"` ở mọi trường số; chữ có `{ten}`. Chi tiết: `W6_tham-so-autolisp-3d.md` §1. Lỗi biểu thức là lỗi spec (`bieu_thuc`). `validate_spec` ghi trị số tham số đã tính vào `metrics.params`.

**Entity mới.**
| `type` | Trường bắt buộc | Ghi chú |
|---|---|---|
| `table` | `origin` (góc dưới-trái), `col_widths`, `row_heights`; tùy chọn `cells` [hàng][cột], `text_height` (mặc định 3,5), `text_padding`, `draw_cell_text` | Nét kẻ layer của bảng (mặc định Net manh), chữ layer Chu căn trái giữa ô; hàng đếm từ trên xuống |
| `insert` | `name`, `point`; tùy chọn `scale` (số hoặc [sx, sy]), `rotation`, `attribs` | Block lấy từ `spec.blocks` (`{tên: {base, entities, attdefs}}`); thiếu block → cảnh báo |
| `solid3d` | `op`, `bien_dang` | Xem `W6_tham-so-autolisp-3d.md` §3 |

**Ràng buộc mới:** `trong_bao`, `khong_chong` (W6 §1).

**`validation`:** thêm `required_view_ids` (mỗi id phải có trong `views`).

**Tương thích spec image-redraw v2 (repo tham khảo).** Spec có `"schema_version": "2.0"` được chuẩn hóa khi đọc:
- entity `leader` (`points`, `text`, `text_height`) → `mleader` có mũi tên;
- layer `OBJECT`, `HIDDEN`, `CENTER`, `DIM`, `TEXT`, `BORDER`, `TABLE`, `CONSTRUCTION`, `ASSUMPTION` → `Net dam`, `Net khuat`, `Duong tam`, `Kich thuoc`, `Chu`, `Khung ten`, `Net manh`, `Phu tro`, `Gia dinh`; layer khác (STRUCTURE, WINDOW, DOOR…) tự khai báo thành layer thêm; `required_layers` đổi theo;
- linetype không có trong bảng TCVN bị bỏ (ghi ở `_ghi_chu_v2`); `metadata.text_style` bị bỏ (chữ theo TCVN; font khác dùng `draw_spec --font`).
Mẫu `minimal-example.json` của repo tham khảo qua `validate_spec` và vẽ được bằng cả hai backend (đã thử 09/12/2026).
