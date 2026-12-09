# Nguồn tham khảo

## pengxiaoan/autocad-dwg-redraw-skill
https://github.com/pengxiaoan/autocad-dwg-redraw-skill (commit `ed182ec`). Repo này **không có file giấy phép**, nên AutoCAD STV Skills **không sao chép mã** từ đó. Mã được viết lại theo kiến trúc riêng. Chỉ tham khảo các ý tưởng sau:
- mô hình mức bằng chứng `known / scaled / inferred / unreadable` và trường `source_refs`, `confidence`;
- các profile nghiệm thu, trạng thái `pass … fail`, cấu trúc report JSON;
- cấu trúc spec image-redraw v2 (views, calibration, constraints sum/difference/equality);
- ghi chú ổn định AutoCAD COM (trang Start, `Documents.Open` trả proxy, lỗi "call was rejected by callee").
- (GĐ7, v1.1.0) luồng "Source DWG": hồ sơ bản vẽ dạng prompt (`dwg_prompt_builder.py`) → `scripts/dwg_profile.py`; bản sao bằng `CopyObjects` và kiểm số entity (`dwg_redraw.py`) → `scripts/dwg_copy.py` + `scripts/dwg_compare.py` (chép mọi layout, đối chứng thêm kích thước, layer, block, chữ, bao hình); trích dữ liệu để vẽ lại bằng mã (DXFOUT/DATAEXTRACTION) → `scripts/dwg_to_spec.py`.

Cố ý không kế thừa: `--restart-autocad` (chạy `taskkill /IM acad.exe /F`, tắt mọi AutoCAD đang mở kể cả bản vẽ chưa lưu) và việc tự gắn `GetActiveObject` vào phiên người dùng. Skill này luôn mở phiên AutoCAD riêng (`scripts/lib/acad_link.py`), chỉ gắn phiên đang mở khi có `--attach`.

Bản clone dùng để tham khảo: `D:\Claude\AutoCAD STV Skills\autocad-dwg-stv-skill` (chỉ đọc).

## pdfparse và tcvn3 (dự án XCH37 của người dùng)
`D:\Claude\BV XCH37\0.3D\_Quan ly\scripts\`. `scripts/lib/tcvn3.py` chuyển từ `tcvn3.py` của dự án này và sửa lỗi nhận tên font subset dạng `ABCDEF+.VnArial`.

`scripts/pdf/` (GĐ2): `geom.py`, `classify.py`, `text.py`, `dims.py`, `views.py` là bản port nguyên văn từ `pdfparse/` (bản 09/12/2026). Chỗ sửa đánh dấu `[STV]` và ghi trong CHANGELOG. `analyze.py` viết lại từ `pdfparse/extract.py`, bỏ phụ thuộc thư mục dự án. `common.py`, `title_block.py`, `to_spec.py`, `verify.py` là mã mới.

## Khung bản vẽ mẫu cơ quan (người dùng cung cấp)
`D:\Claude\AutoCAD STV Skills\Template\Mau A0.dwg` … `Mau A4.dwg` (09/12/2026). `scripts/tao_khung.py` trích nét và nhãn của block `Khung ten 1`, `Khung ten BK` cùng kích thước khung vào `data/khung_mau.json` (kèm sha256). Không chép file DWG vào repo. Họ tên người ký trong mẫu chỉ ghi vào `config/site.local.json`.

## STVPlot
`D:\Claude\LispCAD\STVPlot V2.4.0` (của người dùng). `scripts/stvplot_run.py` chỉ nạp và gọi lệnh `STVPLOT-AUTO`, không chép mã Lisp.

## STV Mechanical Standard
https://github.com/gennhan/STV-Mechanical-Standard, nhúng dưới dạng submodule `standards/` (tag v1.1.0). Đây là nguồn của mọi trị số tiêu chuẩn.

## skill-creator (Anthropic)
Thư mục `evals/` theo định dạng tình huống của skill-creator / `claude plugin eval` (schema 1.1) và dạng bộ câu kích hoạt `[{query, should_trigger}]`. Không chép mã.

## Thư viện
ezdxf (MIT), PyMuPDF (AGPL/thương mại), pywin32 (PSF), OpenCV (Apache 2.0), Pillow (HPND).
