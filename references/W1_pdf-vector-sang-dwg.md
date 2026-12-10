# W1 – PDF vector → DWG

Dựng lại một trang bản vẽ PDF **vector** (xuất từ Inventor, AutoCAD, SolidWorks…) thành DWG/DXF chuẩn TCVN: nét đúng layer, chữ Unicode, kích thước là đối tượng DIMENSION thật, rồi tự kiểm bằng chồng hình.

Không dùng cho PDF scan (ảnh). Trang chỉ có ảnh thì bộ phân tích không thấy nét: dùng W2 (GĐ5).

## Lệnh
```
py -3.14 -X utf8 scripts/pdf_to_dwg.py --pdf ban_ve.pdf --page 3 --out outputs/p03.dwg
    [--meta meta.json] [--ty-le 1:2] [--backend dxf|com] [--version 2027]
    [--khung pdf|mau] [--spec-only] [--no-overlay] [--khong-kiem-dwg] [--report r.json]
```
- `--out .dxf`: không cần AutoCAD. `--out .dwg`: ghi DXF rồi mở **phiên AutoCAD riêng** chuyển sang DWG, sau đó mở lại DWG để kiểm (bỏ bằng `--khong-kiem-dwg`).
- `--meta`: JSON khai báo hoặc ghi đè khung tên khi đọc tự động sai, ví dụ `{"ty_le": "1:2", "ky_hieu": "…", "ten": "…"}`.
- `--ty-le`: ép tỷ lệ chính của bản vẽ.
- `--khung mau`: thay nét khung và khung tên của PDF bằng block khung mẫu cơ quan có thuộc tính, điền từ khung tên đọc được (R5). Mặc định `pdf`: giữ nét gốc.

Kết quả nằm cạnh `--out`:

| File | Nội dung |
|---|---|
| `<tên>.dwg` / `.dxf` | Bản vẽ dựng lại |
| `<tên>.spec.json` | Spec `stv.dwg/1.0` sinh từ PDF. Có thể sửa tay rồi vẽ lại bằng `draw_spec.py` |
| `<tên>.phan_tich.json` | Kết quả phân tích: hình chiếu, tỷ lệ, kích thước ghép được, khung tên |
| `<tên>.chong_hinh.png` | PDF gốc (xám) + nét DWG (đỏ) + kích thước (xanh) để người duyệt xem |
| `<tên>.bao_cao.json` | Report contract (R2): trạng thái, mục kiểm, số đo |

## Trình tự
1. **Phân tích** (`scripts/pdf/analyze.py`, lõi pdfparse): đọc nét và chữ, nhóm bề dày, tìm khung bản vẽ và khung tên, phân loại nét (thấy, khuất, tâm, hai chấm gạch, gạch mặt cắt, kích thước, gióng, dẫn, ký hiệu…), ghép chữ số kích thước với đường kích thước và mũi tên, tách hình chiếu, suy tỷ lệ từng hình chiếu.
2. **Khung tên** (`pdf/title_block.py`): đọc theo nhãn ô (Tỉ lệ, Khối lượng, Tờ số…) rồi theo vị trí ô của khung tên 185×55 (`data/pdf_w1.json`). Mỗi trường ghi nguồn `nhan` / `vi_tri` / `meta`.
3. **Spec** (`pdf/to_spec.py`), xem phần dưới.
4. **Vẽ** bằng `draw_spec.py`.
5. **Kiểm** (`pdf/verify.py`), xem phần dưới.

## Hệ tọa độ và tỷ lệ
- Model space = tọa độ tờ (mm giấy) × **k0**, trục y lên, gốc ở góc dưới-trái tờ. In model space ở tỷ lệ 1:k0 sẽ ra đúng tờ gốc.
- **k0** (`metadata.drawing_scale`) lấy từ tỷ lệ khung tên. Có một trường hợp ngoại lệ: nếu ≥ 60 % kích thước ghép được (tối thiểu 3 cái) nằm ở hình chiếu có tỷ lệ đo thống nhất khác khung tên, thì dùng tỷ lệ đo và đưa vào `needs_review`. Trường hợp này thường gặp khi trang bị in thu nhỏ hoặc phóng to. Không có khung tên thì lấy tỷ lệ chiếm đa số, cuối cùng là 1:1 (cần duyệt).
- DIMSCALE = k0. LTSCALE = bề rộng nét đậm × k0. Chiều cao chữ = cỡ chữ PDF × 0,716 × k0 [KN]. Hệ số rộng chữ (`width_factor`) tính theo metric font CAD sao cho dòng chữ dài đúng như PDF (font CAD khác font PDF).
- Hình chiếu có tỷ lệ riêng k_v ≠ k0 (hình trích, mặt cắt 2:1…) vẫn vẽ theo bố cục tờ. Kích thước của hình chiếu đó mang `measure_factor = k_v / k0`, tức DIMLFAC, để chữ số ghi đúng kích thước thật.

## Nét → layer
Ánh xạ ở `data/pdf_w1.json` → `layer_theo_loai_net`. Tóm tắt:
- thấy → Net dam
- khuất → Net khuat
- tâm → Duong tam
- hai chấm gạch → Net hai cham
- gạch mặt cắt → Mat cat
- liền mảnh → Net manh
- kích thước, gióng, mũi tên chưa ghép → Kich thuoc
- dẫn, ký hiệu, bóng, chữ thành nét → Chu
- vết cắt → Net cat
- khung, khung tên, bảng kê → Khung ten
- ngoài khung → Phu tro

Nét đứt nối liền lại thành một đoạn và dùng linetype của layer. Có hai kiểu nét đứt trong PDF:
- vẽ từng gạch rời (kiểu Inventor), do `detect_dashes` xử lý;
- dùng thuộc tính `dashes` của nét (kiểu AutoCAD). Mẫu 2 số là nét khuất, 4 số là nét tâm, 6 số là nét hai chấm gạch.

Mọi nét của trang đều được dựng lại. Ngoại lệ duy nhất là những nét đã được thay bằng DIMENSION: đường kích thước, mũi tên, đường gióng nằm trong phạm vi DIMENSION sẽ vẽ, và giá chữ của kích thước ghi qua đường dẫn.

## Kích thước
| Ghép được kiểu | Dựng thành |
|---|---|
| thẳng (2 mũi tên) | `linear_dimension` xoay theo hướng đường kích thước. Điểm định nghĩa là đầu xa của đường gióng (chạm hình) |
| nửa (1 mũi tên tới trục) | `linear_dimension` ẩn đường gióng 2 và nửa đường kích thước 2 (`suppress: ["ext2","dim2"]`) |
| R/Ø qua đường dẫn tới cung | `radial_dimension` / `diameter_dimension` (tâm cung + đầu mũi tên) |
| Ø hai mũi tên qua tâm | `diameter_dimension` |
| góc | `angular_dimension` (tâm, hai đầu mũi tên, điểm trên cung) |

Các thuộc tính đi kèm:
- Vị trí chữ giữ đúng như bản gốc (`text_point`).
- Sai lệch ghi chồng chuyển thành dung sai của DIMENSION (`tolerance`). Cấp chính xác như H7 được nối sau chữ số (`fit`).
- **Làm tròn theo số ghi.** Tọa độ PDF bị lượng tử hóa, nên hình đo lệch số ghi vài phần trăm mm, ví dụ 109,9 so với 110. Nếu pdfparse xác nhận kích thước khớp (sai số trong giới hạn lượng tử) thì gán `round_to` (DIMRND) theo chữ số có nghĩa của số ghi và `decimals` (DIMDEC). Như vậy AutoCAD tự hiển thị đúng số mà kích thước vẫn giữ `<>`, tức vẫn liên kết với hình.
- Số ghi lệch hình thật (pdfparse đánh dấu không khớp) thì ghi đè chữ và đưa vào `needs_review`.
- Chữ kích thước không ghép được: giữ chữ rời và nét trên layer Kich thuoc, có cảnh báo.

**Chữ in hoa font H trong font Type3 (1.1.6).** PDF xuất từ Inventor đổi tên font thành `TT312t00`…, không còn biết là font chữ hoa (`VnArialH`). Cả dòng gõ chữ hoa ASCII (≥ 2 chữ, không chữ thường) thì in hoa mọi từ, kể cả từ chỉ có một chữ ASCII: "VIÖN Tù §éNG…" → "VIỆN TỰ ĐỘNG HÓA KTQS" (trước là "Tự"). Trên 12 384 đoạn chữ TCVN3 của 394 trang XCH37: 224 đoạn sửa đúng, không đoạn nào sai.

**Chuỗi kích thước liền nhau (1.1.5).** Hai kích thước chung đỉnh mũi tên (40 | 70 | 50 | 30), đường kích thước dừng ở đáy mũi tên (kiểu AutoCAD): nét mang được tìm cả trong vùng thân mũi tên, và khi có mũi tên chung đỉnh chĩa ngược chiều thì chỉ nhận nét phía thân. Trước đây chữ "50" lấy hình của "30" (kịch bản nâng cao N01). Sai lệch trên/dưới bằng 0 in liền với chữ ("35 0") được bỏ khỏi chữ kích thước, giữ trong `tolerance`.

## Kiểm (tự động trong `pdf_to_dwg.py`)
| Mục | Cách kiểm | Ngưỡng |
|---|---|---|
| Độ phủ PDF → DXF | Lấy điểm mẫu mỗi 0,2 mm trên mọi nét PDF (trừ nét đã thay bằng DIMENSION), đo khoảng cách tới hình DXF đã đổi về tọa độ tờ | ≥ 99 % điểm trong `tol` = max(0,1 mm; 3 × bước lượng tử) trên giấy. 97–99 % là cảnh báo, < 97 % là cần duyệt |
| Độ đúng DXF → PDF | Chiều ngược lại; nét đứt PDF được nối liền theo chuỗi gạch | Như trên |
| DIMENSION (DXF) | Trị số hiển thị (đo × DIMLFAC, làm tròn DIMRND/DIMDEC) phải bằng số ghi | Bằng tuyệt đối, sai thì cần duyệt |
| DWG trong AutoCAD | Mở lại DWG trong phiên riêng: số entity theo loại phải bằng spec; tính lại chữ số hiển thị của từng DIMENSION từ `Measurement` (sau `Update()`), `LinearScaleFactor`, `RoundDistance`, độ chính xác | Bằng tuyệt đối |

Báo cáo có thêm `vung_thieu_net` và `vung_net_thua`: các ô 5 mm trên tờ có nhiều điểm lệch nhất, giúp xem nhanh trên ảnh chồng hình.

Tờ lớn (từ 1.2.0): khi một chiều có trên 100 000 điểm mẫu (tờ A0 nhiều chữ), tỷ lệ trong `tol` và max vẫn tính đủ trên mọi điểm; trung vị và p95 ước lượng trên mẫu con 20 000 điểm (cố định hạt giống), metrics ghi `uoc_luong`. Ngưỡng đạt/không đạt chỉ dựa trên tỷ lệ, nên kết luận không đổi.

## Giới hạn đã biết (GĐ2)
- Gạch mặt cắt giữ thành các đoạn thẳng trên layer Mat cat, chưa thành HATCH. Vùng tô đặc, mũi tên chưa ghép và chữ thành nét giữ thành polyline kín. Phần này làm ở GĐ3.
- Đường dẫn ghi chú, bóng chú thích, ký hiệu nhám, khung dung sai hình học còn là nét và chữ rời. Phần này làm ở GĐ3 (mleader, block).
- Khung tên còn là nét và chữ. Các trường đọc được ghi ở `metadata.title_block`, chưa thành block có thuộc tính (GĐ3, theo block khung tên chuẩn C01).
- Ở tỷ lệ nhỏ (1:10 trở xuống), bước lượng tử của tọa độ đã vượt nửa đơn vị làm tròn, nên không làm tròn được và chữ bị ghi đè (có cảnh báo).
- Trang có chữ đã thành nét (glyph) thì không đọc được số. Báo cáo ra `needs_review` và giữ nguyên nét.
- Bảng ô khung tên mặc định là mẫu 185×55. Mẫu khác thì dùng `--meta`.

## Thử trên bộ XCH37 (09/12/2026, AutoCAD 2027)
5 trang benchmark: chi tiết có mặt cắt, chi tiết tròn xoay, bản vẽ lắp 1:10, bản vẽ lắp xoay 90°, trang chữ thành nét.
- Độ phủ ≥ 99,96 %, độ đúng 100 %, sai lệch lớn nhất 0,32 mm trên giấy.
- DIMENSION tự đo hiển thị đúng số ghi khi kiểm lại trong AutoCAD: 81/81 trên 4 trang đọc được chữ. 4 kích thước ghi đè chữ (có cảnh báo).
- Chi tiết số liệu: `_Nghien_cuu/Bao_cao_GD2.md`.

## Chế độ thô (`--che-do tho`, GĐ7)
Cho PDF **không phải bản vẽ cơ khí** (sơ đồ khối, mặt bằng, biểu đồ) hoặc khi pdfparse không tách được trang. `pdf/raw.py`:
- mọi path → mm tờ giấy (25,4/72 mm mỗi point), gốc dưới-trái của trang **đã xoay**;
- `l` đoạn, `c` Bezier (12 đoạn), `re` và `qu` thành polyline kín; đa giác kín gần tròn → CIRCLE;
- bề rộng nét chia đậm/mảnh (điểm giữa hai cụm khi nét lớn ≥ 1,5 × nét nhỏ), nét có `dashes` → Net khuat;
- path chỉ tô: bỏ, trừ `--vung-to` (→ hatch SOLID); path trắng bỏ;
- chữ đọc được → TEXT (cỡ, góc, TCVN3 → Unicode), hệ số rộng chữ co/giãn để dòng dài đúng như PDF (font gốc thường hẹp hơn Arial).
Profile `visual-trace`; không có DIMENSION, hình chiếu, khung tên ngữ nghĩa. Chồng hình raster trang PDF ↔ nét đã dựng (bỏ vùng chữ ở cả hai phía): p95 ≤ 0,5 mm, độ phủ ≥ 90 %. Thử trên sơ đồ khối tổng hợp (trang thường và trang xoay 90°): p95 0,17 mm, độ phủ 99,99 %. Trên tờ bảng kê XCH37 (`Dai quan sat.pdf` tr.3, chữ TCVN3): p95 0,34 mm, độ phủ 99,5 %, chữ tiếng Việt đúng, không tràn ô.
