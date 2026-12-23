# Mục lục tài liệu AutoCAD STV Skills

| File | Nội dung | Khi nào đọc |
|---|---|---|
| `R1_spec-stv-dwg.md` | Cấu trúc spec `stv.dwg/1.0`: metadata, views, calibration, entity, ràng buộc, mức bằng chứng | Trước khi viết hoặc sinh spec |
| `R2_nghiem-thu.md` | Profile nghiệm thu, các mức kiểm, trạng thái, report contract | Khi đọc báo cáo hoặc kết luận đạt/không đạt |
| `R3_ket-noi-autocad.md` | Backend DXF/COM, phiên riêng, lỗi COM thường gặp, phiên bản AutoCAD trên máy | Khi chạy script cần AutoCAD hoặc gặp lỗi kết nối |
| `R4_anh-xa-tcvn-cad.md` | Layer, linetype, lineweight, text style, dimstyle TCVN và nguồn trong `standards/` | Khi tạo template, kiểm/sửa bản vẽ theo TCVN |
| `R5_khung-ban-ve-mau.md` | Khung A0–A4 và khung tên (TK 185×55, BK 185×40) theo mẫu cơ quan: block, thuộc tính, dùng trong spec/template/W1, trích lại khi đổi mẫu | Khi bản vẽ cần khung tên hoặc tạo template |
| `W4_ve-tu-dong-tu-spec.md` | Vẽ từ spec: entity mở rộng (hatch, spline, ellipse, mleader, số vị trí, nhám, GD&T, bảng kê), tờ bảng kê A4, in PDF bằng STVPlot | Khi vẽ bản vẽ mới hoặc cần in |
| `W2_anh-scan-sang-dwg.md` | Ảnh/scan → DWG: nắn khung, khổ giấy, vector hóa nét, vùng chữ cho agent đọc, chồng hình, giới hạn | Khi người dùng đưa ảnh chụp/scan bản vẽ |
| `W3_chuan-hoa-dwg-tcvn.md` | Rà soát DWG/DXF có sẵn (layer, chữ/TCVN3, dimstyle, khung, C10 tự kiểm) và sửa trên bản sao | Khi người dùng đưa DWG cũ cần chuẩn hóa |
| `W1_pdf-vector-sang-dwg.md` | Luồng PDF vector → DWG: lệnh, hệ tọa độ/tỷ lệ, nét → layer, kích thước, kiểm chồng hình, giới hạn | Khi người dùng đưa PDF bản vẽ cần ra DWG |
| `W6_tham-so-autolisp-3d.md` | Tham số và biểu thức trong spec, block, AutoLISP tham số hóa (`spec_to_lisp.py`), khối 3D `solid3d` | Khi cần bản vẽ đổi kích thước được, mã AutoLISP, hoặc khối 3D đơn giản |
| `W5_dwg-nguon.md` | DWG có sẵn: hồ sơ bản vẽ (prompt riêng), bản sao chính xác mọi layout, đối chứng hai bản vẽ, trích spec để dựng lại | Khi người dùng đưa DWG cần chép, dựng lại hoặc so sánh |


Tiêu chuẩn: `../standards/SKILL.md` (STV Mechanical Standard, khóa ở tag v1.1.0).
