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
- `layers`: chỉ khai báo layer **thêm** ngoài bảng TCVN, dạng `{"name", "color", "linetype", "net": "dam"|"manh", "in": true}`.

## Mức bằng chứng
| `evidence_level` | Nghĩa |
|---|---|
| `known` | Người dùng cho, hoặc đọc rõ trên nguồn (số ghi kích thước) |
| `scaled` | Đo sau hiệu chuẩn có ghi lại (tọa độ vector × tỷ lệ, ảnh đã hiệu chuẩn) |
| `inferred` | Suy từ đối xứng, liên tục, kinh nghiệm |
| `unreadable` | Thấy nhưng không đọc chắc. Chữ ghi `[UNREADABLE]` |

Trường phụ cho mọi entity: `id`, `view_id`, `layer`, `color`, `linetype`, `evidence_level`, `source_refs`, `confidence` (0–1, chỉ để hỗ trợ duyệt), `notes`.

## Entity (GĐ1)
Tọa độ là tọa độ CAD (không phải pixel). Góc tính bằng độ.

| `type` | Trường bắt buộc | Layer mặc định |
|---|---|---|
| `line` | `start`, `end` | Net dam |
| `polyline` | `points` (≥ 2), tùy chọn `closed` | Net dam |
| `rectangle` | `p1` + `p2`, hoặc `x` + `y` + `width` + `height` | Net dam |
| `circle` | `center`, `radius` | Net dam |
| `arc` | `center`, `radius`, `start_angle`, `end_angle` | Net dam |
| `center_mark` | `center`, tùy chọn `size` (tổng dài) hoặc `radius` (khi đó size = 2r + 6) | Duong tam |
| `text` | `text`, `point`, tùy chọn `height` (mặc định 3,5), `rotation` | Chu |
| `mtext` | `text`, `point`, `width` | Chu |
| `linear_dimension` | `p1`, `p2`, `dimline`, tùy chọn `angle` (0 = ngang, 90 = đứng), `text` | Kich thuoc |
| `aligned_dimension` | `p1`, `p2`, `dimline`, tùy chọn `text` | Kich thuoc |
| `radial_dimension` | `center`, `chord` (điểm trên cung), tùy chọn `text` | Kich thuoc |
| `diameter_dimension` | `center`, `chord`, tùy chọn `text` | Kich thuoc |

Layer mặc định theo loại lấy từ `data/tcvn_cad.json` → `layer_mac_dinh_theo_loai`.

**Chữ kích thước.** `text` dùng để đối chiếu. Nếu số trong `text` trùng trị số đo (sai lệch ≤ `text_tolerance`, mặc định 0,01), kích thước giữ `<>`, nghĩa là tự đo theo hình. Tiền tố được giữ lại, ví dụ `Ø20` → `Ø<>`, `2×Ø10` → `2×Ø<>`. Nếu số khác hình, chữ được ghi đè nguyên văn và báo cáo có cảnh báo.

GĐ3 sẽ thêm các loại: `hatch`, `spline`, `ellipse`, `mleader`, `block`/thuộc tính, `angular_dimension`, khung GD&T, ký hiệu nhám, khung tên, bảng kê.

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
- `calibration[]`: `{"id", "view_id", "method", "source_points", "cad_points", "value", "units", "evidence_level", "source_refs"}`. `method` gồm: `dimension-anchor`, `affine`, `homography`, `sheet-scale`, `vector-pdf`, `visual-only`. Homography chỉ giúp chồng hình khớp; nó không chứng minh kích thước thật.

## Mẫu
`samples/mau_toi_thieu.json`: tấm đế 120×60 có 2 lỗ, cung, vát, 6 kích thước và 2 ràng buộc.
