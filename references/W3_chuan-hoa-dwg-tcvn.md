# W3 – Rà soát và sửa DWG có sẵn theo TCVN

Dùng cho bản vẽ DWG/DXF đã có: bản vẽ cũ, bản vẽ của đơn vị khác, file mẫu. Luồng gồm hai bước:
1. **Rà soát** (chỉ đọc): ra báo cáo, hồ sơ Markdown và gợi ý ánh xạ layer.
2. **Sửa trên bản sao**: ghi ra file mới, có báo cáo trước/sau.

**Không bao giờ ghi vào file nguồn.**

## Lệnh
```
scripts/tcvn_audit.py --in ban_ve.dwg [--report r.json] [--md ho_so.md] [--nhom-net 0.5|0.7]
scripts/tcvn_fix.py   --in ban_ve.dwg --out ban_ve_tcvn.dwg [--anh-xa map.json] [--bo don_dep,chu]
                      [--ap-dung-suy-doan] [--don-block] [--report r.json]
```
**Cách đọc DWG.** AutoCAD (phiên riêng) mở **bản sao**, lưu thành DXF tạm, ezdxf đọc và sửa. Khi ghi kết quả .dwg thì đi theo chiều ngược lại. Sau khi ghi, `tcvn_fix` đọc lại file kết quả thật để rà soát lần nữa. Với DXF thì không cần AutoCAD.

**Kết quả** nằm cạnh file:
- `*.ra_soat.json` / `.md`: báo cáo rà soát.
- `*.sua.json`: nhật ký thay đổi, trạng thái trước/sau, các mục đã hết lỗi, số đối tượng theo loại trước/sau.
- `*.sua.md`: hồ sơ sau sửa.

## Rà soát gì (`lib/tcvn_audit.py`)
| Mục | Kiểm | Mức |
|---|---|---|
| `don_vi` | INSUNITS = 4 (mm), MEASUREMENT = 1 | cảnh báo |
| `layer_tcvn` | Layer có đối tượng mà không thuộc bảng TCVN (R4). Mỗi layer kèm gợi ý ánh xạ | cảnh báo |
| `layer_suy_doan` | Gợi ý chỉ dựa vào bề rộng nét hoặc loại đối tượng | cần duyệt |
| `layer_thuoc_tinh` | Layer TCVN sai bề rộng hoặc kiểu nét theo nhóm nét của khổ | cảnh báo |
| `layer_0` | Đối tượng ở model/layout nằm trên layer 0 | cảnh báo |
| `doi_tuong_bylayer` | Màu, kiểu nét, bề rộng gán riêng ở model/layout. Trong block chỉ ghi để biết (`block_bylayer`) | cảnh báo |
| `chu_font` / `chu_tcvn3` | Kiểu chữ dùng SHX không Unicode; chữ mã TCVN3 (theo font .Vn*/VN*.SHX, mã `\f` trong MTEXT, hoặc ký tự đặc trưng). Không biết font: câu ≥ 3 từ mà mọi chữ có dấu đều là chữ Việt Latin-1 (à á â ã è é ê ì í ò ó ô õ ù ú ý) được coi là Unicode – trên 1 091 dòng TCVN3 thật của XCH37 chỉ mất 1 dòng, hết báo nhầm "Ke góc tam giác vuông" (1.1.5) | cảnh báo |
| `chu_rong` / `chu_co_nho` | Chữ rỗng; chữ cao < 2,5 mm trên giấy (theo tỷ lệ của khung, sai số 5 %) | cảnh báo |
| `kt_dau_phay`, `kt_mui_ten`, `kt_chu_tren` | Dimstyle đang dùng có DIMDSEP ',' không; có mũi tên `_TCVN30` không; DIMTAD = 1 không | cảnh báo |
| `kt_ghi_de` | Kích thước ghi đè chữ mà không gạch dưới (C10 C6) | cần duyệt |
| `net_dai_0`, `net_trung` | Nét dài 0; đoạn thẳng trùng hoàn toàn (cùng layer) | cảnh báo |
| `khung` | Tìm khung khổ A0–A4 theo ba cách: block `STV_KHUNG_A*`; hình chữ nhật polyline (cả trong block); hoặc 4 đoạn LINE rời. Nhận cả trường hợp chỉ có khung trong, lề 20/5. Mỗi hình chữ nhật chọn khổ khớp nhất | cần duyệt nếu không thấy |
| `trong_khung` | Có khung (mọi loại trên) thì đối tượng phải nằm trong khung trong vẽ được, không có thì theo lề chuẩn 20/5 × k. Nét khung và block chứa khung không tính. Danh sách ở `metrics.ngoai_khung` | cảnh báo (bản vẽ cũ có thể ghi chú ngoài lề có chủ ý); `tcvn_fix` kiểm lại sau sửa |
| `don_dep` | Layer, kiểu chữ, dimstyle, block không dùng | thông tin |
| `c10:*` | A1, A2, A3, A5, A6, C5, C6, D7 (bảng dưới) | theo mục |

**Mục C10 tự kiểm** (các mục còn lại cần người kiểm, hồ sơ ghi rõ):

| Mục | Nội dung |
|---|---|
| A1 | Khổ giấy dãy A; A4 đặt đứng, A3–A0 đặt ngang |
| A2 | Lề khung 20/5 |
| A3 | Khung tên đủ các ô TEN, KY_HIEU, TY_LE. Chỉ đọc được khi khung tên có thuộc tính |
| A5 | Tỷ lệ thuộc dãy chuẩn |
| A6 | Chữ ≥ 2,5 mm, chữ tiếng Việt là Unicode |
| C5 | Mũi tên 30°, chữ số đặt trên đường kích thước |
| C6 | Kích thước ghi đè chữ có gạch dưới |
| D7 | Dấu thập phân là dấu phẩy |

**Gợi ý layer** (`data/w3_tcvn.json`), theo thứ tự:
1. Theo tên (không dấu, không phân biệt hoa thường), ví dụ LD → Net dam, KTHUOC → Kich thuoc, Hidden → Net khuat.
2. Theo nội dung: ≥ 60 % đối tượng là kích thước, chữ hoặc hatch.
3. Theo kiểu nét: HIDDEN, CENTER, PHANTOM…
4. Theo bề rộng nét: ≥ 0,4 mm là Net dam. Đây là **suy đoán** [KN].

Tên chỉ khác chữ hoa/thường với layer TCVN (ví dụ "CHU") được coi là chính layer TCVN đó.

## Sửa gì (`lib/tcvn_fix.py`)
| Bước | Việc |
|---|---|
| `don_vi` | INSUNITS 4, MEASUREMENT 1, LUNITS 2, $DIMDSEP ',' |
| `thiet_lap` | Thêm layer, kiểu chữ, dimstyle TCVN. Kiểu chữ và dimstyle tên "TCVN" đã có sẵn cũng được đặt lại theo chuẩn. Layer TCVN có sẵn: sửa màu, kiểu nét, bề rộng, cờ in; đổi đúng chữ hoa/thường ("CHU" → "Chu") |
| `layer` | Chuyển đối tượng (cả trong block) sang layer TCVN theo gợi ý và `--anh-xa`. Gợi ý **suy đoán không tự áp**, trừ khi có `--ap-dung-suy-doan` hoặc layer đó nằm trong file ánh xạ. Layer giữ lại được liệt kê trong nhật ký |
| `bylayer` | Đưa màu, kiểu nét, bề rộng về ByLayer (đối tượng ở model/layout và đối tượng vừa đổi layer) |
| `chu` | TCVN3 → Unicode (TEXT, MTEXT giữ nguyên mã định dạng, thuộc tính khung tên). Chuyển mọi chữ sang kiểu chữ TCVN, bỏ mã `\f` font riêng trong MTEXT |
| `kich_thuoc` | Gán dimstyle TCVN cho mọi DIMENSION rồi dựng lại khối kích thước |
| `don_dep` | Xóa chữ rỗng, nét dài 0, đoạn trùng. Xóa dimstyle, kiểu chữ, layer không còn dùng. Có quét mọi block kể cả block ẩn danh để không xóa nhầm thứ còn được tham chiếu |
| `don_block` | Xóa block không dùng. **Tắt mặc định**, vì file mẫu thường chứa thư viện ký hiệu. Bật bằng `--don-block` |

Những việc **không tự sửa**, chỉ báo để người quyết định:
- chữ cao < 2,5 mm (đổi cỡ có thể làm vỡ bố cục);
- kích thước ghi đè chữ;
- khung tên không đúng mẫu (thay bằng khung mẫu R5 là việc thủ công hoặc W1 `--khung mau`);
- ánh xạ layer loại suy đoán.

Sau khi sửa, ezdxf tự kiểm toàn vẹn (`doc.audit()`). Lỗi nào tự sửa được thì sửa, và ghi vào nhật ký.

## Kiểm trên AutoCAD 2027 (09/12/2026)
- **Bản sao `Mau A3.dwg` của người dùng** (file nhiều thứ thừa: inch, 46 layer, 531 chữ rỗng ở model): xem `_Nghien_cuu/Bao_cao_GD4.md`.
- **DWG do W1 dựng** (`dqs_p54.dwg`): `pass`. Nhận khung A4 đứng tỷ lệ 1:2 từ các LINE rời, lề 20/5/5/5.
