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
