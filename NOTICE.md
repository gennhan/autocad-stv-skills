# Nguồn tham khảo

## pengxiaoan/autocad-dwg-redraw-skill
https://github.com/pengxiaoan/autocad-dwg-redraw-skill (commit `ed182ec`). Repo này **không có file giấy phép**, nên AutoCAD STV Skills **không sao chép mã** từ đó. Mã được viết lại theo kiến trúc riêng. Chỉ tham khảo các ý tưởng sau:
- mô hình mức bằng chứng `known / scaled / inferred / unreadable` và trường `source_refs`, `confidence`;
- các profile nghiệm thu, trạng thái `pass … fail`, cấu trúc report JSON;
- cấu trúc spec image-redraw v2 (views, calibration, constraints sum/difference/equality);
- ghi chú ổn định AutoCAD COM (trang Start, `Documents.Open` trả proxy, lỗi "call was rejected by callee").

Bản clone dùng để tham khảo: `D:\Claude\AutoCAD STV Skills\autocad-dwg-stv-skill` (chỉ đọc).

## pdfparse và tcvn3 (dự án XCH37 của người dùng)
`D:\Claude\BV XCH37\0.3D\_Quan ly\scripts\`. `scripts/lib/tcvn3.py` chuyển từ `tcvn3.py` của dự án này và sửa lỗi nhận tên font subset dạng `ABCDEF+.VnArial`. GĐ2 sẽ đưa pdfparse vào skill.

## STV Mechanical Standard
https://github.com/gennhan/STV-Mechanical-Standard, nhúng dưới dạng submodule `standards/` (tag v1.1.0). Đây là nguồn của mọi trị số tiêu chuẩn.

## Thư viện
ezdxf (MIT), PyMuPDF (AGPL/thương mại), pywin32 (PSF), OpenCV (Apache 2.0), Pillow (HPND).
