# W2 – Ảnh/scan → DWG

Dựng bản vẽ từ ảnh chụp hoặc scan (PNG/JPG/TIFF, hoặc trang PDF chỉ chứa ảnh). Nét được vector hóa tự động. **Chữ do agent đọc** từ các ảnh cắt sẵn, không có OCR tự động.

**Nguyên tắc:** kích thước suy từ pixel chỉ là `scaled`, tức đã hiệu chuẩn theo khổ giấy chuẩn suy ra từ khung. Đó **không phải số đo vật lý**. Profile mặc định là `visual-trace`. Muốn dùng làm bản vẽ chế tạo thì phải đối chiếu từng số ghi (đưa vào spec dưới dạng kích thước `known`, theo W4).

PDF vector thì dùng W1. Chỉ dùng W2 khi trang không có nét vector.

## Lệnh
```
scripts/image_to_dwg.py --anh scan.png --out ra.dxf|.dwg [--trang 3] [--kho A3] [--ty-le 1:2]
                        [--chu chu.json] [--khung anh|mau] [--px-mm 10] [--backend dxf|com]
```
**Quy trình hai lượt:**
1. **Lượt 1** (chưa có `--chu`): ra spec, DXF/DWG chỉ có nét, ảnh nắn `*.nan.png`, ảnh chồng hình `*.chong_hinh.png`, danh sách vùng chữ `*.vung_chu.json` và thư mục ảnh cắt `*_chu/T001.png …`.
2. **Agent đọc từng ảnh cắt**, ghi `chu.json`, rồi chạy **lượt 2** với `--chu`:
   ```json
   {"T001": "Ø20", "T002": "", "T004": {"text": "60", "xoay": 90}, "T009": {"text": "1:2", "evidence": "known"}}
   ```
   - Chuỗi rỗng `""`: vùng đó không phải chữ (đường dẫn, mũi tên, ký hiệu bị nhận nhầm) – lượt 2 **đồ lại nét** trong vùng thay vì bỏ mực đi (báo cáo ghi `khong_phai_chu`).
   - `{"bo": true}`: vết bẩn/nhiễu, bỏ hẳn mực của vùng.
   - Chữ bị nét dài (viền, đường kích thước) cắt ngang được gộp lại thành một vùng, không còn nửa trên/nửa dưới.
   - `xoay`: sửa hướng chữ (0 hoặc 90).
   - `evidence: "unreadable"`: ghi `[UNREADABLE]`, không đoán.

   Agent cũng đọc tỷ lệ ở khung tên để truyền `--ty-le`.
3. Muốn có kích thước thật (DIMENSION) thì thêm vào spec theo số ghi đọc được (`linear_dimension`… với `text`, theo W4/R1), rồi vẽ lại bằng `draw_spec.py`.

## Trình tự xử lý
1. **Preflight** (`image/preflight.py`):
   - Đọc ảnh, xoay theo EXIF.
   - Chỉ số chất lượng: tương phản, độ nét (phương sai Laplacian), tỷ lệ mực.
   - Nhị phân Otsu.
   - **Khung trong**: tứ giác lớn nhất.
   - **Khổ giấy**: suy từ tỉ lệ bề rộng khung tên (185 mm) trên bề rộng khung (A4 1,0 · A3 0,47 · A2 0,33 · A1 0,23 · A0 0,16). Không thấy khung tên thì theo tỉ lệ cạnh khung (khó phân biệt A0–A2, nên khai `--kho`).
   - **Nắn phối cảnh**: 4 góc khung → (20; 5)…(W−5; H−5) mm, ra ảnh 10 px/mm.
2. **Vector hóa** (`image/trace.py`):
   1. **Đường tròn trước** (HOUGH_GRADIENT_ALT). Giữ khi mực phủ ≥ 85 % chu vi và vòng cách ±0,6 mm thưa mực. Xóa vòng lớn khỏi mực.
   2. **Chữ**: thành phần liên thông nhỏ, bỏ thành phần mảnh-dài và chuỗi gạch của nét đứt, gom theo dòng ngang rồi dòng đứng, gộp vùng cùng dòng. Vòng nhỏ nằm trong vùng chữ là chữ O/0.
   3. **Nét ngang/đứng**: phép mở bằng thanh 1,5 mm → dải → đoạn tâm + bề dày. Gộp đoạn hở nhỏ; chuỗi gạch đều → nét khuất (gạch < 9 mm) hoặc đường tâm.
   4. **Phần còn lại**: khớp đoạn xiên, cung, đường tròn trên xương từng thành phần. Nhiều cung rời cùng tâm thành đường tròn tâm. Đoạn xiên mảnh song song dày đặc thành gạch mặt cắt.
   5. **Đậm/mảnh**: tách hai cụm bề dày. Nét nằm trên khung hoặc trong khung tên → Khung ten.
3. **Spec** (`image/to_spec.py`): model = (x·k, (H − y)·k), cùng quy ước với W1. Layer theo `data/pdf_w1.json`. `--khung mau` thay nét khung và chữ khung tên bằng block mẫu (R5).
4. **Chồng hình raster** (`image/verify.py`): độ phủ (mực được nét vẽ phủ) và độ đúng (nét vẽ nằm trên mực) trong 0,5 mm. Vùng chữ (và khung khi dùng khung mẫu) được loại ở cả hai phía. Chỉ số này đo sự trùng khớp hình ảnh, không chứng minh kích thước.

## Đánh giá trên ảnh "scan giả" (09/12/2026)
Ảnh lấy từ trang PDF render 200 dpi (≈ 7,8 px/mm), sau đó méo phối cảnh, xoay 1,2°, làm mờ, thêm nhiễu. So với **hình học vector thật** của trang đó (bộ phân tích W1), tính trên hệ tờ:

| Ảnh | Khổ suy ra | Nét W2 trong 0,5 mm của nét thật | Nét thật được W2 vẽ lại | Sai lệch trung vị |
|---|---|---|---|---|
| Mẫu tổng hợp | A4 (khung tên 1,000) | 100 % | 98,9 % | 0,15 mm |
| XCH37 tr.54 | A4 (1,000) | 95,8 % | 94,0 % | 0,08 mm |
| XCH37 tr.49 | A3 (0,469) | 91,5 % | 98,0 % | 0,075 mm |

Script đánh giá: `_Nghien_cuu/gd5/danh_gia_w2.py`.

**Ảnh chụp tờ giấy trên nền tối/xám (1.1.5).** Ngưỡng mực không vượt quá điểm 55 % từ màu giấy xuống màu nét đậm nhất, nên mặt bàn xám không thành mực; nếu trong tứ giác lớn nhất có tứ giác cùng dáng (tỉ lệ cạnh lệch ≤ 12 %), lùi vào ở cả bốn phía, chiếm ≥ 60 % (mép giấy bao khung trong) thì lấy khung trong. Trước đây ảnh trục bậc A3 chụp nghiêng trên bàn xám bị nhận là A0 (kịch bản nâng cao N02).

## Giới hạn đã biết
- Chữ không tự OCR (máy không có Tesseract). Agent phải đọc từng ảnh cắt. Chữ đứng có đường kích thước xuyên qua có thể bị cắt thành nhiều vùng hoặc lẫn nét.
- Chưa dựng DIMENSION, mũi tên, đường dẫn, ký hiệu nhám từ ảnh: chúng còn là nét rời trên layer Net manh.
- Lỗ nhỏ (r < 1,5 mm), vòng nét chấm gạch, đường cong tự do có thể ra thành các đoạn ngắn hoặc cung rời.
- Ảnh dưới khoảng 6 px/mm (150 dpi) thì khó tách nét đậm/mảnh và chữ nhỏ; báo cáo sẽ cảnh báo.
- Chưa thử trên ảnh scan hoặc ảnh chụp thật (chỉ có scan giả). Ảnh chụp nghiêng mạnh, lóa, gấp nếp chưa được xử lý.

## GĐ7: cửa kiểm ảnh và chế độ tự do
**Cửa kiểm** (`kiem_anh.py`, cũng chạy đầu `image_to_dwg.py`): `--profile`, `--don-vi`, `--neo`, `--canh-ngan-min`. `strict-dimensioned` thiếu đơn vị/mốc → `blocked`, không dựng. Xem `R2_nghiem-thu.md`.

**Chế độ tự do** (`--che-do tu-do`, `image/trace_tu_do.py`) cho ảnh **không phải tờ bản vẽ có khung**: ảnh chụp màn hình CAD (nét sáng nền tối), phác thảo, sơ đồ, ảnh chi tiết.
- Cực tính tự nhận (`--cuc-tinh auto|toi|sang`), ngưỡng Otsu hoặc `--nguong`. Nét 1 px không khử răng cưa (AutoCAD chụp màn hình) được giữ liền: pixel vượt ngưỡng trên ảnh gốc thuộc mảng liền ≥ 12 px được thêm lại sau bước làm mờ; chấm nhiễu nhỏ hơn bị bỏ.
- Cắt theo vùng có mực; đường tròn trước (**mặc định**, tắt bằng `--khong-duong-tron`; khớp lại tâm/bán kính bình phương nhỏ nhất) rồi xóa khỏi mặt nạ – ứng viên chỉ được nhận khi bán kính ≥ 3,5 lần bề rộng nét, ≥ 90 % chu vi có mực đúng trên vành, và không vừa dày mực bên trong vừa có mực quanh ngoài (loại nét chữ 0, 6, 8, o, Q, Đ; vòng đồng tâm và đường tâm cắt qua vẫn giữ), số bị loại ghi ở `vector_hoa.duong_tron_loai`; đoạn thẳng Hough (bước góc 0,25°, bắt ngang/đứng trong ±1,5°), **khớp lại theo tâm nét** trên pixel mực, gộp đoạn cùng phương khi pixel của cả hai khớp một đường thẳng (nét xiên mảnh bị cắt bậc thang thành 1 đoạn), đầu mút gần nét khác bắt vào giao điểm (góc khép kín); phần mực còn lại: mảnh dư dọc nét đã dò bị bỏ (không vẽ trùng), mảnh mảnh-thẳng (cả khúc ngắn giữa hai vòng tròn) thành đoạn thẳng và nối với đoạn cùng phương, còn lại → polyline theo đường viền (`--khong-contour` để tắt).
- Tọa độ theo tâm pixel (cột i ↔ i + 0,5 px). Ảnh thử mục 7 (chụp màn hình 1 px = 0,5 mm): 5 đoạn + 1 đường tròn, chữ nhật 270 × 160, R35, không polyline thừa.
- Tọa độ = px × `--mm-px` (đơn vị mm, evidence `scaled`) hoặc unitless (evidence `inferred`, hiệu chuẩn `visual-only`, có cảnh báo – bản 1.1.1 trở về trước báo `fail` nhầm ở trường hợp này).
- Chồng hình raster: độ phủ mực ảnh trong 5 px ≥ 90 %.
Không dựng chữ, kích thước ở chế độ này.
