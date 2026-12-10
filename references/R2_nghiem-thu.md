# R2 – Nghiệm thu và báo cáo

Nghiệm thu là chuỗi bằng chứng. Một bản vẽ chồng hình khớp vẫn có thể sai tỷ lệ. Một bản vẽ đúng kích thước vẫn có thể trông khác ảnh chụp do phối cảnh. Mã: `scripts/lib/report.py`.

## Profile
| Profile | Dùng cho | Đơn vị vật lý | Hiệu chuẩn | Ghi chú |
|---|---|---|---|---|
| `thiet-ke` | W4: vẽ từ thông số thiết kế | bắt buộc (thiếu → blocked) | không cần | Mọi trị số là `known` |
| `strict-dimensioned` | Sản phẩm kỹ thuật từ PDF/ảnh | bắt buộc | mỗi view có mốc `known`/`scaled` | Giá trị `inferred` → needs_review |
| `general` | Mặc định cho PDF, ảnh, phác thảo | nên có | khi khẳng định độ chính xác | |
| `hybrid` | Có số ghi một phần | bắt buộc ở vùng có số ghi | theo view có số ghi | Ghi rõ phần suy đoán |
| `visual-trace` | Đồ lại nét, không khẳng định tỷ lệ | không | chỉ mốc chồng hình | |
| `geometry-only` | Chỉ hình học | tùy khẳng định | tùy khẳng định | Cấm text và kích thước |

Chọn profile **trước khi vẽ**. Đổi profile phải ghi lại. Không hạ profile chỉ để báo cáo đạt.

## Mức của mục kiểm → trạng thái
| Mức (`level`) | Khi không đạt | Trạng thái |
|---|---|---|
| `loi` | Vi phạm bắt buộc: spec sai, file hỏng, ràng buộc không đạt, entity bị cấm | `fail` |
| `chan` | Thiếu bằng chứng mà profile bắt buộc (đơn vị, mốc) | `blocked` |
| `can_duyet` | Cần người quyết định: mâu thuẫn số, dùng giá trị không đọc được | `needs_review` |
| `canh_bao` | Không nghiêm trọng nhưng phải liệt kê: chữ kích thước ghi đè, thiết lập lệch TCVN | `pass_with_warnings` |
| `thong_tin` | Chỉ ghi nhận | — |

Thứ tự ưu tiên: fail > blocked > needs_review > pass_with_warnings > pass.

## Report contract
```json
{
  "tool": "stv.draw_spec",
  "timestamp_utc": "2026-12-09T04:50:00+00:00",
  "inputs": [{"path": "…", "sha256": "…"}],
  "profile": "thiet-ke",
  "status": "pass_with_warnings",
  "checks": [{"name": "…", "ok": false, "level": "canh_bao", "detail": "…"}],
  "metrics": {},
  "warnings": [], "blockers": [], "errors": [], "review": [],
  "assumptions": [],
  "next_actions": []
}
```
`assumptions` liệt kê các trị số [KN] đã dùng. Khi trả lời người dùng, nêu trạng thái và các mục `errors`, `blockers`, `review`, `warnings`.

## Các bước kiểm hiện có
1. **Spec** (`validate_spec.py`): schema, profile, đơn vị, id trùng, trường bắt buộc, tọa độ hữu hạn, trị số dương, mức bằng chứng, `view_id`, hiệu chuẩn, ràng buộc, layer bắt buộc, entity bị cấm.
2. **Vẽ** (`draw_spec.py`): toàn bộ bước 1, cộng số entity đã vẽ hoặc bỏ qua, chữ kích thước bị ghi đè, file đầu ra tồn tại.
3. **DWG** (`inspect_dwg.py`, chỉ đọc): ModelSpace không rỗng (template thì được rỗng); layer TCVN đúng linetype, lineweight, cờ in; dimstyle TCVN; INSUNITS; DIMDSEP; DIMBLK; DIMTXT, DIMASZ, DIMEXE; text style; kích thước bị ghi đè.

4. **Chồng hình với nguồn**: W1 so nét vector PDF ↔ spec hai chiều (`pdf/verify.py`); W2 so mực ảnh đã nắn ↔ nét vẽ trong 0,5 mm (`image/verify.py`).
5. **Rà soát TCVN / C10** (`tcvn_audit.py`): layer, chữ, dimstyle, khung và các mục checklist C10 tự kiểm được (W3).

## GĐ7 (v1.1.0): xem trước, chồng hình có điểm neo, kiểm ảnh, manifest
**Xem trước** (`scripts/xem_truoc.py`, `lib/preview.py`): PNG/PDF khổ cố định. Bản vẽ có khung A0–A4 thì trang = tờ giấy của khung (đúng tỷ lệ 1:k); không có khung thì khổ `--kho` (mặc định A3, hướng theo nội dung), vừa lề 10 mm. Mặc định in đen; `--mau` giữ màu. Kèm audit DXF. `draw_spec` (CLI), W1, W2 tự ghi `<out>.xem_truoc.png`. Khung dung sai hình học (TOLERANCE) – bộ vẽ ezdxf bỏ qua – được vẽ thay bằng nét và chữ ảo (`lib/preview_gdt.py`, cùng điểm chèn và chiều cao với AutoCAD), nên có trong ảnh xem trước và chồng hình (từ 1.1.4). PNG và PDF lấy từ cùng một lần dựng (bản 1.1.3 trở về trước PDF bị phóng to, chỉ còn một góc tờ). Từ 1.2.0 đường nét được ghi thẳng thành toán tử PDF (`lib/preview_nhanh.py`) – nhanh hơn, nội dung PDF giống hệt bản dựng của ezdxf.

**Chồng hình có điểm neo** (`scripts/so_chong_hinh.py`, `image/compare.py`):
- Nguồn: ảnh hoặc trang PDF. CAD: DXF/DWG (tự vẽ xem trước) hoặc PNG.
- `--neo`: `{source_points, cad_points}` (≥ 4 cặp) hoặc `{views: [{id, source_roi, source_points, cad_points}]}`. Mỗi view một homography (RANSAC). `cad_points` theo tọa độ bản vẽ khi CAD là DXF/DWG. Không có `--neo`: tự lấy 4 góc khung trên hai ảnh (không thấy khung → `blocked`).
- Đầu ra: `canh_nhau`, `chong_hinh` (đỏ = nét CAD, xanh = mực nguồn thiếu nét), `sai_khac`, `thieu`, `thua` (PNG); metrics: khoảng cách nét CAD → mực nguồn (trung vị, p95; px và mm giấy), tỷ lệ nét trong ngưỡng 0,25/0,5/1 mm, độ phủ mực nguồn.
- Mức kiểm: sai số điểm neo > 3 px, p95 > 0,5 mm, độ phủ < 90 % → `can_duyet`. Đây là bằng chứng **hình dạng**, không phải kích thước.
- **Sàn 1 px nguồn**: ngưỡng mm đổi ra px ảnh nguồn nhỏ hơn 1 px thì được nâng lên 1 px (ảnh thô 1 px = 0,69 mm giấy thì 0,25 và 0,5 mm đều thành 0,69 mm); metrics ghi `nguong_nang`, báo cáo có mục thông tin `nguong_duoi_1px`. Dưới mức đó chồng hình không phân biệt được sai lệch, nên không được kết luận lệch. `pdf_to_dwg --che-do tho` dùng cùng sàn.

**Kiểm ảnh đầu vào** (`scripts/kiem_anh.py`, `image/preflight.gate`): đọc được, hash, xoay EXIF, cạnh ngắn ≥ 700 px, tương phản (độ lệch chuẩn ≥ 18), độ nét (Laplacian ≥ 45), giống tờ giấy, khung. Theo profile: `strict-dimensioned` thiếu đơn vị vật lý hoặc mốc → `blocked`; `hybrid` thiếu → `can_duyet`. Có mốc thì **kiểm mốc**: mỗi mốc phải có 2 điểm ảnh và độ dài thật (`cad_points` hoặc `value`) – `moc_do_duoc`; các mốc cho tỷ lệ px/đơn vị lệch nhau ≤ `--dung-sai-moc` (2 %) – `moc_nhat_quan`; ảnh có dpi và khai `--ty-le` thì tỷ lệ suy ra phải khớp – `moc_ty_le`. Sai ở `strict-dimensioned` là `blocked`, `hybrid` cần duyệt, profile khác cảnh báo; chỉ 1 mốc thì cảnh báo không kiểm chéo được. W2 chạy bước này trước khi dựng.

**`inspect_dwg.py` thêm:** `--spec` (lấy đơn vị, `required_layers`, `forbidden_entity_types`, profile geometry-only), `--don-vi`, `--layer-bat-buoc`, `--chi-hinh-hoc` (mức lỗi); số entity mỗi layout; đối tượng nằm xa vùng chính; chữ có ký tự thay thế (`??`, U+FFFD); khối 3D kèm thể tích (cảnh báo); kiểu chữ TCVN phải nghiêng (`chu_nghieng`); có block khung STV_KHUNG_A* thì mọi đối tượng phải nằm trong khung trong (lề 20/5 × k) – `trong_khung` (**lỗi**), đối tượng chồng lên khung tên – `de_khung_ten` (cảnh báo). `draw_spec` kiểm cùng hai mục này ngay sau khi vẽ (cả backend dxf và com).

**Manifest** (`report.manifest`): `*.manifest.json` liệt kê file kết quả (vai trò, sha256, byte), các báo cáo (trạng thái, lỗi, cần duyệt, cảnh báo), giả định, trạng thái tổng = trạng thái nặng nhất. Do `draw_spec`, `pdf_to_dwg`, `image_to_dwg`, `dwg_copy`, `dwg_to_spec` ghi.

**Đổi profile** (1.1.3): manifest so với manifest lần dựng trước cùng đích (cùng tên, hoặc cùng tên gốc khác hậu tố thời gian). Profile khác thì ghi `doi_profile` {`truoc`, `sau`, `manifest_truoc`, `ha_profile`}. Hạ profile (strict-dimensioned/thiet-ke → hybrid → general → visual-trace/geometry-only) thì trạng thái tổng ít nhất `pass_with_warnings` kèm cảnh báo – ghi lý do trong báo cáo giao.

**Nguồn không đổi** (1.1.3): mọi báo cáo lưu sha256 đầu vào lúc nhận; khi ghi báo cáo (hoặc in tóm tắt) tính lại và thêm mục `nguon_khong_doi` – đầu vào bị sửa hoặc mất là **lỗi**.

**Duyệt theo độ tin cậy** (1.1.3): `validate_spec` liệt kê entity `confidence` < 0,6 (`tin_cay_thap`, cảnh báo) và evidence `inferred`/`unreadable` (`can_xem_suy_doan`, thông tin) trong `metrics.can_xem`; `draw_spec --danh-dau-suy-doan` vẽ bản sao của chúng lên layer `Gia dinh`.
