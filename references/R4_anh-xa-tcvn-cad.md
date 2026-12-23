# R4 – Ánh xạ TCVN → AutoCAD

Dữ liệu máy đọc nằm ở `data/tcvn_cad.json`. Mã áp dụng: `scripts/lib/tcvn_setup.py`. Trị số gốc lấy từ `standards/` (STV Mechanical Standard v1.1.0). Muốn đổi trị số tiêu chuẩn thì sửa ở `standards/`. Ở đây chỉ là ánh xạ sang cài đặt AutoCAD.

## Nhóm nét (C02 §2.2)
| Khổ giấy | Nhóm | Nét đậm | Nét mảnh | AutoCAD lineweight |
|---|---|---|---|---|
| A4, A3 | 0,5 | 0,5 | 0,25 | 50 / 25 |
| A2, A1, A0 | 0,7 | 0,7 | 0,35 | 70 / 35 |

## Layer
Tên layer theo `standards/config/site.example.json` (mục `inventor.layer`), để Inventor và AutoCAD dùng chung tên.

| Layer | Nét ISO 128-24 | Linetype | Đậm/mảnh | Màu [KN] | In |
|---|---|---|---|---|---|
| Net dam | 01.2 | Continuous | đậm | 7 | có |
| Net manh | 01.1 | Continuous | mảnh | 3 | có |
| Net khuat | 02.1 | ACAD_ISO02W100 | mảnh | 6 | có |
| Duong tam | 04.1 | ACAD_ISO04W100 | mảnh | 1 | có |
| Net hai cham | 05.1 | ACAD_ISO05W100 | mảnh | 5 | có |
| Net cat | vết mặt phẳng cắt (C03) | Continuous | đậm | 7 | có |
| Mat cat | 01.1 | Continuous | mảnh | 8 | có |
| Kich thuoc | 01.1 | Continuous | mảnh | 2 | có |
| Chu | 01.1 | Continuous | mảnh | 2 | có |
| Khung ten | 01.2 | Continuous | đậm | 7 | có |
| Phu tro | – | Continuous | mảnh | 9 | **không** |
| Gia dinh | – | Continuous | mảnh | 1 | **không** (nét suy đoán chờ duyệt) |

**LTSCALE [KN]** = bề rộng nét đậm của nhóm (0,5 hoặc 0,7). Với nhóm 0,5, nét đứt cho gạch 6 mm và khe 1,5 mm, nằm trong khoảng thường dùng (gạch 2–8 mm, khe 1–2 mm). PSLTSCALE = 1. Bản vẽ đặt trong model space ở tỷ lệ 1:k thì nhân thêm k; phần này GĐ3 xử lý cùng layout.

## Chữ (C02 §3)
- Text style `TCVN`, font **Arial nghiêng** (Arial Italic, `ariali.ttf`) theo quyết định của người dùng (09/12/2026): không dùng chữ đứng. DXF ghi file font `ariali.ttf` kèm dữ liệu font mở rộng (họ Arial, cờ nghiêng); COM dùng `SetFont("Arial", False, True, 0, 34)`. `inspect_dwg` và `tcvn_audit` báo cảnh báo `chu_nghieng` khi kiểu chữ đang đứng; `tcvn_fix` bước `chu` đặt lại thành nghiêng. Toàn bản vẽ dùng một font. ISOCPEUR không có chữ có dấu; TCVN 7284 có trên máy nhưng không dùng.
- Khổ chữ chọn trong dãy 1,8 · 2,5 · 3,5 · 5 · 7 · 10 · 14 · 20. Mặc định 3,5; chữ số kích thước ≥ 2,5 (C04 §3).
- Font TCVN3 (`VNTIME.TTF`, `VN*.SHX`) chỉ dùng để **đọc** bản vẽ cũ. `lib/tcvn3.py` giải mã chữ TCVN3 sang Unicode.

## Dimstyle `TCVN` (C04 §2–3)
| Biến | Trị số nhóm 0,5 / 0,7 | Căn cứ |
|---|---|---|
| DIMBLK | `_TCVN30`: block mũi tên kín, góc 30°, dài 1 | C04 §2: mũi tên ≈ 30°. AutoCAD không có sẵn mũi tên kín 30° |
| DIMASZ | 3,0 / 4,2 (= 6 × nét đậm) | [KN]: C04 chỉ nói "tỉ lệ với chiều rộng nét đậm" |
| DIMEXE | 1,5 / 2,1 (= 3 × nét đậm) | C04 §2: đường gióng kẻ quá đường kích thước 2–3 lần nét đậm |
| DIMEXO | 0 | [KN]: đường gióng bắt đầu từ đường bao |
| DIMTXT | 3,5 | C02 §3, C04 §3 (≥ 2,5) |
| DIMGAP | 1,0 | [KN] |
| DIMTAD = 1, DIMTIH = DIMTOH = 0 | chữ phía trên, song song đường kích thước | C04 §3 |
| DIMDSEP | `,` | dấu phẩy thập phân (C04 §9) |
| DIMDEC = 2, DIMZIN = 8 | bỏ số 0 thừa (120 thay vì 120,00) | [KN] |
| DIMCEN | 0 | [KN]: kích thước bán kính/đường kính không tự vẽ dấu tâm (nhiều kích thước chung tâm thì dấu "+" chồng nhau); tâm vẽ bằng `center_mark` |
| DIMTXSTY | TCVN | |
| DIMCLRD/E/T | ByBlock (theo layer Kich thuoc) | |

Header bản vẽ: INSUNITS = 4 (mm), MEASUREMENT = 1, LUNITS = 2, LWDISPLAY = 1.

## Khoảng trống của bộ tiêu chuẩn
STV Mechanical Standard mới có phần áp dụng cho Inventor (S01) và SolidWorks (S02). Đề xuất bổ sung `S03_ap-dung-autocad.md` và mục `autocad` vào `site.example.json` của repo tiêu chuẩn. Việc này làm ở repo riêng và cần duyệt.
