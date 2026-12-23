# W4 – Vẽ tự động từ spec

Từ thông số hoặc đặc tả, viết spec `stv.dwg/1.0` (R1), rồi `draw_spec.py` vẽ thành DXF/DWG chuẩn TCVN. Bản vẽ có thể kèm khung và khung tên mẫu cơ quan (R5), bảng kê, ký hiệu. Sau đó in PDF bằng STVPlot.

## Trình tự
```
scripts/validate_spec.py --spec bv.json                       # kiểm trước
scripts/draw_spec.py --spec bv.json --out bv.dwg              # ezdxf → DXF → AutoCAD lưu DWG
scripts/draw_spec.py --spec bv.json --out bv.dwg --backend com  # vẽ trực tiếp trong AutoCAD
scripts/stvplot_run.py --dwg bv.dwg --out bv.pdf              # in PDF bằng STVPlot
scripts/tao_bang_ke.py --in bk.csv --out bk.dwg --ky-hieu … --ten …   # tờ bảng kê A4 riêng
```
Mẫu:
- `samples/mau_toi_thieu.json`: chi tiết đơn giản, không khung.
- `samples/mau_co_khung.json`: A4 có khung tên.
- `samples/mau_ban_ve_lap.json`: A3 bản vẽ lắp, đủ các entity mới.
- `samples/bang_ke_mau.csv`: 46 hàng, ra 2 tờ.

## Entity mới của GĐ3
| `type` | Trường | AutoCAD | Ghi chú |
|---|---|---|---|
| `hatch` | `boundary` (danh sách vòng, mỗi vòng ≥ 3 điểm; vòng đầu là biên ngoài), `pattern` (mặc định ANSI31, `SOLID`), `pattern_scale`, `pattern_angle` | HATCH | Tỷ lệ mẫu mặc định 0,8·k [KN], tức gạch cách ≈ 2,5 mm trên giấy. Chi tiết kề nhau dùng `pattern_angle` 90 để gạch ngược hướng (C03) |
| `spline` | `points`, `fit` (mặc định true: điểm đi qua; false: điểm điều khiển), `closed` | SPLINE | |
| `ellipse` | `center`, `major_axis` (vector bán trục lớn), `ratio` (0–1], `start_angle`, `end_angle` | ELLIPSE | |
| `mleader` | `text`, `points` (từ đầu mũi tên tới điểm cuối giá), `dau` (`mui_ten` / `cham` / `khong`), `gach` (gạch chân), `height`, `gia` | MULTILEADER | Mũi tên `_TCVN30` |
| `balloon` | `number`, `points`, `dau` (mặc định `cham`), `height` (mặc định 5 [KN]) | MULTILEADER | Số vị trí nằm trên giá ngang (gạch chân toàn bộ chữ), đầu chấm đậm (C09 §5) |
| `roughness` | `point` (đỉnh ký hiệu chạm bề mặt), `value`, `kieu` (`co_ban` / `cat_got` / `khong_cat`, mặc định `cat_got`), `rotation`, `chung` | block `STV_NHAM*` có thuộc tính RA | Nhánh ngắn 1,5h, nhánh dài 3h, góc 60° (B03 §4); h = 3,5·k. Trị số căn phải sát nhánh dài, dài bao nhiêu cũng lùi sang trái. `chung: true` thêm block `STV_NHAM_NGOAC` "(√)" (ngoặc là cung, cao 3,5h) cho nhám chung góc trên phải. Cả cụm chiếm từ đỉnh sang phải ≈ 7,3h (25,4 mm khi k = 1), lên trên 3,25h; đặt đỉnh cách nét khung phải ≥ 8h, nét khung trên ≥ 4h |
| `gdt` | `point`, `frames` [{`dac_trung`, `dung_sai`, `duong_kinh`, `bo_tro` (M/L/P), `chuan` []}], `leader` (điểm, tùy chọn) | TOLERANCE + LEADER | `dac_trung`: do_thang, do_phang, do_tron, do_tru, bien_dang_duong, bien_dang_mat, song_song, vuong_goc, do_nghieng, vi_tri, dong_tam, doi_xung, do_dao, do_dao_toan_phan (B01 §3) |
| `parts_list` | `rows` [{`vi_tri`, `ky_hieu`, `ten`, `so_luong`, `vat_lieu`, `ghi_chu`}], `vi_tri` (`tren_khung_ten` mặc định hoặc điểm `point`) | LINE + TEXT | Bảng kê trên bản vẽ lắp (C09 §6.2): tiêu đề ở dưới, số vị trí tăng từ dưới lên, rộng 140, căn mép phải khung tên |

Chữ `text` có thêm `align` (`trai`, `trai_giua`, `giua`, `phai_giua`) và `width_factor`. `metadata.khung` có thể là **danh sách** (nhiều tờ trên một model, ví dụ bảng kê nhiều trang).

## Bảng kê trên tờ riêng (`tao_bang_ke.py`)
- **Đầu vào:** CSV (UTF-8) với các cột `phan, kho, mien, vi_tri, ky_hieu, ten, so_luong, ghi_chu`, hoặc JSON `{"thuoc_tinh": {...}, "hang": [...]}`.
- **Mẫu tờ** (C09 §6.1 / TCVN 3824): A4 đứng, khung tên BK 185×40. Cột Khổ 6 | Miền 6 | Vị trí 8 | Ký hiệu 70 | Tên gọi 63 | Số lượng 10 | Chú thích 22. Hàng tiêu đề cao 15, hàng ghi cao 8, mỗi tờ 29 hàng.
- **Cột Miền:** VK2 ghi 8 mm, cộng lại thành 187 mm, rộng hơn khung 185 mm. Skill dùng 6 mm theo ГОСТ 2.106 [KN].
- **Sắp xếp:** tiêu đề phần được gạch chân, theo thứ tự Tài liệu → Tổ hợp → Đơn vị lắp → Chi tiết → Sản phẩm tiêu chuẩn → Sản phẩm khác → Vật liệu → Bộ.
- **Sang tờ:** hết hàng thì sang tờ mới. Các tờ đặt cạnh nhau, cách nhau 20 mm. Ô Tờ / Số tờ đánh tự động.

## In bằng STVPlot (`stvplot_run.py`)
Lệnh mở một phiên AutoCAD riêng và làm các bước sau:
1. Mở DWG chỉ đọc.
2. Thêm thư mục Lisp vào `TRUSTEDPATHS`, để không bật hộp thoại cảnh báo bảo mật (hộp thoại sẽ chặn COM).
3. Nạp `STVPlot_V<bản>.lsp`.
4. Đặt cấu hình: máy in `DWG To PDF.pc3`, nét in `monochrome.ctb` (in đen), tự chọn khổ theo khung, gộp một file PDF, không tự mở PDF, bookmark theo thuộc tính `KY_HIEU`.
5. Chạy `STVPLOT-AUTO`.

STVPlot in **mọi block khung** của tab hiện hành. Block khung tên nằm lọt trong khung nên tự bị loại. File Lisp khai báo ở `config/site.local.json` → `stvplot.lsp`: file, thư mục của một bản, hoặc thư mục chứa các thư mục `STVPlot …` (lấy bản mới nhất). File khai báo không còn thì lấy bản mới nhất bên cạnh và cảnh báo `stvplot_lsp`.

**Thay đổi trên máy khi nạp lần đầu.** STVPlot tự cài nạp tự động:
- ghi `STVPlot_Autoload.lsp`;
- thêm một dòng vào `acaddoc.lsp`;
- thêm thư mục Lisp vào `TRUSTEDPATHS`.

Gỡ bằng lệnh `STVPLOT-NOAUTOLOAD`. Chi tiết ở README của STVPlot.

## Kiểm (09/12/2026, AutoCAD 2027)
- `mau_ban_ve_lap.json` vẽ bằng hai backend (DXF→DWG và COM) cho cùng số đối tượng từng loại: 3 HATCH, 1 SPLINE, 1 ELLIPSE, 3 MLEADER, 1 FCF (TOLERANCE), 1 LEADER, 5 INSERT, 2 DIMENSION.
- In bằng STVPlot ra 1 trang A3, bookmark `STV-MAU.02.00.00.BL`.
- Ảnh PDF do AutoCAD vẽ cho thấy đúng: khung dung sai, số vị trí trên giá, ghi chú gạch chân, nhám, hatch.

## GĐ7: bảng, block, cờ draw_spec
- Entity `table` (spec v2), `insert` + `spec.blocks`, `solid3d`: R1 và `W6_tham-so-autolisp-3d.md`.
- Cờ `draw_spec.py`:

| Cờ | Tác dụng |
|---|---|
| `--param TEN=GIA_TRI` | Đổi tham số (lặp lại được) |
| `--chi-hinh-hoc` | Bỏ chữ, kích thước, ghi chú, ký hiệu (chữ trong bảng cũng bỏ); số bị bỏ ghi vào báo cáo |
| `--bo hatch,center_mark` | Bỏ các loại entity chỉ định |
| `--khong-gian paper` | Vẽ vào paper space (layout đầu tiên) |
| `--template x.dxf` / `x.dwt` | Template: .dxf với backend dxf, .dwt/.dwg với backend com; thiết lập TCVN còn thiếu được thêm |
| `--font simhei.ttf` | Font thay Arial nghiêng cho kiểu chữ TCVN (chữ CJK…), có cảnh báo |
| `--ghi-de` | Cho ghi đè; mặc định đích đã có thì ghi sang tên mới có hậu tố thời gian |
| `--khong-xem-truoc` | Không ghi `<out>.xem_truoc.png` |
| `--danh-dau-suy-doan` | Chép entity `confidence` < 0,6 hoặc evidence `inferred`/`unreadable` sang layer `Gia dinh` (đỏ, không in) đè lên bản gốc để duyệt trong AutoCAD; bản gốc giữ layer. Xóa layer `Gia dinh` sau khi duyệt |
