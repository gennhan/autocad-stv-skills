# Nhật ký thay đổi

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
