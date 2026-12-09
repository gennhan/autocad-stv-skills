# W6 – Bản vẽ tham số, AutoLISP, khối 3D

Kế thừa chế độ "ảnh + thông số → AutoLISP/khối 3D, giữ khối tham số để vẽ lại" của repo tham khảo (`NOTICE.md`), viết lại trên spec `stv.dwg/1.0`.

## 1. Tham số và biểu thức
```json
"params": {"L": 160, "B": 100, "a": 15, "d": 11, "D": 30, "B2": "=B/2"},
"entities": [
  {"id": "bao", "type": "rectangle", "p1": [0, 0], "p2": ["=L", "=B"]},
  {"id": "lo1", "type": "circle", "center": ["=a", "=a"], "radius": "=d/2"},
  {"id": "kt-lo", "type": "diameter_dimension", "center": ["=L-a", "=a"],
   "chord": ["=L-a+d/2*cos(45)", "=a-d/2*sin(45)"], "text": "4 lỗ Ø{d}"}
]
```
- Mọi trường số (kể cả tọa độ trong danh sách, trường của block, `metadata.khung.goc`, ràng buộc) nhận chuỗi `"=…"`.
- Được dùng: số (dấu chấm thập phân), tên tham số, `+ - * / ** %`, ngoặc, `min max abs round sqrt`, `sin cos tan` (đối số **độ**), `asin acos atan atan2` (trả độ), `pi`. Không có `eval`: biểu thức được duyệt theo cây cú pháp. Tên lạ, thuộc tính, gọi hàm khác đều bị từ chối và báo lỗi (`bieu_thuc`, mức lỗi).
- Tham số được tham chiếu nhau. Vòng tròn hoặc thiếu tham số thì báo lỗi.
- Chữ có `{ten}` (ví dụ `"4 lỗ Ø{d}"`, `"Chiều dày tấm {s}"`) được thay bằng trị số dạng TCVN (dấu phẩy). Mã định dạng MTEXT kiểu `{\W0.75;…}` không bị đụng tới.
- Vẽ lại với kích thước khác: `draw_spec.py --spec s.json --out ra.dxf --param L=200 --param D=40`. Kích thước không ghi `text` tự đo theo hình (`<>`), nên luôn đúng sau khi đổi tham số.
- Ràng buộc kiểm sau khi tính: `sum/difference/equality` (số hạng nhận biểu thức), `trong_bao` (`entities` hoặc `"*"`, `bao` là `[x0, y0, x1, y1]` hoặc id một rectangle), `khong_chong` (các hình kín không chồng nhau; chạm biên không tính). Kích thước âm/0 sau khi tính bị bắt ở bước kiểm trị số dương.

Mẫu: `samples/tam_de_tham_so.json` (tấm đế TD-01: 6 tham số, block `LO_BAT`, khung A4).

## 2. Block của spec
```json
"blocks": {"LO_BAT": {"base": [0, 0], "entities": [{"type": "circle", "center": [0, 0], "radius": "=d/2"}],
                      "attdefs": [{"tag": "SO", "point": [4, 0], "height": 2.5, "default": ""}]}},
"entities": [{"type": "insert", "name": "LO_BAT", "point": ["=a", "=a"], "scale": 1, "rotation": 0,
              "attribs": {"SO": "1"}}]
```
Block định nghĩa một lần, chèn nhiều lần, lồng nhau được. `dwg_to_spec` giữ block của DWG thành `blocks` + `insert` (`--phan-ra-block` để phân rã).

## 3. Khối 3D (`solid3d`)
| Trường | Ý nghĩa |
|---|---|
| `op` | `dun` (đùn) hoặc `xoay` |
| `bien_dang` | `{"points": [...]}` (đa giác kín), `{"center", "radius"}` (tròn) hoặc `{"ref": "<id entity>"}` (circle, rectangle, polyline kín) |
| `chieu_cao`, `goc_vat` | Đùn: chiều cao (âm = đùn ngược), góc vát (độ) |
| `truc`, `goc` | Xoay: trục `[[x, y], [x, y]]`, góc (độ, mặc định 360) |
| `z` | Cao độ đáy |
| `boolean` | `{"phep": "cong" | "tru" | "giao", "voi": "<id khối đứng trước>"}`: khối này cộng/trừ/giao vào khối kia |
| `the_tich_mong_doi` | Thể tích kỳ vọng (nhận biểu thức) → kiểm `the_tich:<id>` sau khi vẽ |

- Chỉ backend **COM** (`draw_spec --backend com`) và **AutoLISP** tạo được khối (ACIS). Backend dxf bỏ qua và cảnh báo.
- Mẫu `samples/tam_de_3d.json`: tấm 160×100×8 trừ 5 trụ lỗ, thể tích 119 304,0715 mm³ (= L·B·s − 4π(d/2)²s − π(D/2)²s); trụ xoay R15×40 = 28 274,3339 mm³. AutoCAD 2027 cho đúng hai số này.
- Phạm vi: khối đơn giản dựng từ biên dạng 2D trong AutoCAD. Mô hình chi tiết, lắp ráp, bản vẽ từ mô hình → dùng Inventor/SolidWorks, không thuộc skill này.

## 4. AutoLISP (`spec_to_lisp.py`)
```
scripts/spec_to_lisp.py --spec s.json --out s.lsp [--param L=250]
scripts/spec_to_lisp.py --spec s.json --out s.lsp --chay s_lisp.dwg     # chạy thử trong AutoCAD + đối chứng
```
Cấu trúc file `.lsp`:
1. Khối tham số `(setq p:_l 160.0) ; L = 160`. AutoLISP không phân biệt hoa thường, nên chữ hoa X đổi thành `_x` (D → `p:_d`, d → `p:d`). Sửa số ở đây rồi gõ lại `STV_VE` trên bản vẽ mới.
2. Hàm phụ `stv:*` (đặt layer/màu, thuộc tính block, MLEADER).
3. `stv:setup`: layer, linetype, lineweight TCVN; kiểu chữ TCVN **Arial nghiêng** (`vla-setfont … :vlax-true`); block mũi tên `_TCVN30`; dimstyle TCVN (biến DIM* như `tcvn_setup.setup_com`, rồi `CopyFrom`).
4. `stv:static-blocks`: khung, khung tên, nhám, mũi tên dựng bằng `entmake` từ chính định nghĩa ezdxf của skill.
5. `stv:block-<tên>`: block của spec, tọa độ theo biểu thức tham số.
6. Lệnh `C:STV_VE`: mọi entity, tọa độ là biểu thức LISP (`(- p:_l p:a)`), góc đổi sang radian.

- Entity hỗ trợ: line, polyline, rectangle, circle, arc, center_mark, text, mtext, 5 kiểu kích thước (kể cả DIMLFAC, ẩn đường gióng, dung sai, làm tròn, số lẻ, vị trí chữ), hatch, spline, ellipse, mleader, balloon, roughness, gdt (+ leader gắn vào khung dung sai), table, parts_list, insert, solid3d, khung.
- Chữ ngoài ASCII ghi dạng `\U+XXXX`, nên chạy được bất kể bảng mã AutoCAD dùng đọc `.lsp`.
- Tỷ lệ bản vẽ là tham số (`"drawing_scale": "=k"`, `params.k`): khung và khung tên chèn với tỷ lệ `p:k`, vị trí khung theo biểu thức, DIMSCALE/LTSCALE, cỡ ký hiệu nhám, mũi tên/chữ leader đều nhân `p:k`. Đổi `k` trong .lsp rồi gõ lại STV_VE là đổi tỷ lệ. Chữ và khoảng cách đường kích thước muốn to theo tỷ lệ thì ghi biểu thức có `k` (`"height": "=3.5*k"`, `"dimline": ["=L/2", "=B+22*k"]`) – xem `samples/tam_de_tham_so.json`.
- Chữ có `{tham số}` được ghép khi chạy bằng `(strcat … (stv:fmt p:s) …)` (4 số lẻ, bỏ số 0 thừa, dấu phẩy): text, mtext, leader, thuộc tính khung tên (vd `"ty_le": "1:{k}"`), thuộc tính block, chữ kích thước ghi đè nguyên văn. Chữ kích thước có trị số trùng hình đo (`"4 lỗ Ø{d}"` → `4 lỗ <>`) vốn tự đổi theo hình.
- Còn tĩnh: nội dung bảng/bảng kê (tính từ giá trị tham số lúc sinh).
- Tấm lớn hơn khổ ở 1:1: `draw_spec`/`inspect_dwg` báo `trong_khung` (lỗi); vẽ lại với `--param k=2`.
- `--chay`: mở phiên AutoCAD riêng, bản vẽ trống, thêm tạm thư mục `.lsp` vào TRUSTEDPATHS (trả lại sau), nạp và gọi `STV_VE` trong `vl-catch-all-apply`, ghi lỗi LISP (nếu có) vào báo cáo. Sau đó vẽ cùng spec bằng `draw_spec --backend com` và đối chứng hai DWG (`dwg_compare`, chế độ `dung_lai`, kèm thể tích khối 3D).

## 5. Kiểm (09/12/2026, AutoCAD 2027, phiên riêng)
| Spec | Kết quả LISP ↔ draw_spec COM |
|---|---|
| `tam_de_tham_so.json` | 18/18 entity, 7/7 kích thước, chữ khung tên giống hệt; với `--param L=200 --param D=40` vẫn khớp |
| `tam_de_td01.json` | 26/26 entity, 7/7 kích thước |
| `mau_ban_ve_lap.json` | 52/52 entity (hatch, spline, ellipse, mleader, số vị trí, nhám, dung sai + leader, bảng kê, khung A3) |
| `tam_de_3d.json` | 2 khối, thể tích LISP = COM = tính tay |
