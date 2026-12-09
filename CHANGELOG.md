# Nhật ký thay đổi

## 0.2.0 – 09/12/2026 (GĐ2: W1 PDF vector → DWG)
- `scripts/pdf/`: port pdfparse (XCH37) – `geom`, `classify`, `text`, `dims`, `views` nguyên văn; `analyze.py` viết lại từ `extract.py` không phụ thuộc thư mục dự án; `title_block.py` đọc khung tên tự động (nhãn ô + vị trí ô, `data/pdf_w1.json`); `to_spec.py` dựng spec; `verify.py` chồng hình vector hai chiều + kiểm DIMENSION trong DXF và trong AutoCAD.
- Sửa lõi pdfparse (đánh dấu `[STV]`):
  - `geom._merge_elements` gộp hai nét thẳng hàng chồng nhau bị nối tới-lui thành một đoạn ngắn, làm mất nét (tr.49 XCH37 mất 40 mm cạnh thấy);
  - `segment_polyline` nhận lục giác bo góc thành đường tròn vì chỉ kiểm đỉnh (kdk tr.1);
  - `read_paths` giữ thuộc tính `dashes` của nét PDF để phân loại nét đứt kiểu AutoCAD (`analyze.classify_dash_attr`).
  Bản pdfparse trong dự án XCH37 vẫn còn hai lỗi đầu.
- `scripts/pdf_to_dwg.py`: CLI W1 (DXF không cần AutoCAD; DWG qua phiên riêng rồi mở lại để kiểm).
- Spec: `angular_dimension`; trường kích thước `text_point`, `measure_factor` (DIMLFAC), `round_to` (DIMRND), `decimals`, `suppress`, `tolerance`, `fit`; `metadata.drawing_scale` (DIMSCALE, LTSCALE); calibration `vector-pdf` chỉ cần `value`.
- `draw_spec.py`: chữ kích thước giữ tiền tố/hậu tố quanh số chính (`M<>x1,5`, `(<>)`, `2×Ø<>`), so với trị số hiển thị sau DIMLFAC và làm tròn.
- `inspect_dwg.py`: gọi `Update()` trước khi đọc `Measurement` của kích thước nhập từ DXF.
- `pdf/common.decode_text`: U+00AD của font Unicode → '-'.
- 46 test offline (thêm `tests/test_pdf.py` trên PDF tổng hợp `samples/tao_pdf_mau.py`).

## 0.1.0 – 09/12/2026 (GĐ1)
- Khung skill Agent Skills `autocad-stv`; submodule `standards/` (STV Mechanical Standard v1.1.0).
- `lib/acad_link.py`: ProgID theo phiên bản, phiên AutoCAD riêng tự dọn (Quit có thử lại, chờ PID, taskkill đúng PID), retry chỉ khi AutoCAD bận, backend nodal-acad qua dòng lệnh.
- `lib/spec.py`: schema `stv.dwg/1.0`, 12 loại entity, ràng buộc số học và hình học (song song, vuông góc, đồng tâm, bằng bán kính).
- `lib/report.py`: report contract, 5 mức kiểm → 5 trạng thái.
- `lib/tcvn3.py`: giải mã TCVN3, nhận font SHX/TTF/Type3.
- `lib/tcvn_setup.py` + `scripts/tcvn_setup.py`: layer, linetype ISO, text style Arial, mũi tên 30°, dimstyle TCVN (DXF và COM).
- `scripts/draw_spec.py`: backend ezdxf (DXF, DXF→DWG) và COM; kích thước giữ trị số đo `<>`.
- `scripts/inspect_dwg.py`: kiểm DWG chỉ đọc, đối chiếu thiết lập TCVN.
- 34 test offline.
