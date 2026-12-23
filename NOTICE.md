# Nguồn tham khảo

## pengxiaoan/autocad-dwg-redraw-skill
https://github.com/pengxiaoan/autocad-dwg-redraw-skill (commit `ed182ec`). Repo này **không có file giấy phép**, nên AutoCAD STV Skills **không sao chép mã** từ đó. Mã được viết lại theo kiến trúc riêng. Chỉ tham khảo các ý tưởng sau:
- mô hình mức bằng chứng `known / scaled / inferred / unreadable` và trường `source_refs`, `confidence` (1.1.3: dùng `confidence` để liệt kê mục cần duyệt);
- (1.1.3) "không hạ profile mà không ghi lại" → `doi_profile` trong manifest; ghi chú phiên bản Python tối thiểu → `requirements.txt`, `kiem_moi_truong.py`;
- các profile nghiệm thu, trạng thái `pass … fail`, cấu trúc report JSON;
- cấu trúc spec image-redraw v2 (views, calibration, constraints sum/difference/equality);
- ghi chú ổn định AutoCAD COM (trang Start, `Documents.Open` trả proxy, lỗi "call was rejected by callee").
- (GĐ7, v1.1.0) luồng "Source DWG": hồ sơ bản vẽ dạng prompt (`dwg_prompt_builder.py`) → `scripts/dwg_profile.py`; bản sao bằng `CopyObjects` và kiểm số entity (`dwg_redraw.py`) → `scripts/dwg_copy.py` + `scripts/dwg_compare.py` (chép mọi layout, đối chứng thêm kích thước, layer, block, chữ, bao hình); trích dữ liệu để vẽ lại bằng mã (DXFOUT/DATAEXTRACTION) → `scripts/dwg_to_spec.py`.

Cố ý không kế thừa: `--restart-autocad` (chạy `taskkill /IM acad.exe /F`, tắt mọi AutoCAD đang mở kể cả bản vẽ chưa lưu) và việc tự gắn `GetActiveObject` vào phiên người dùng. Skill này luôn mở phiên AutoCAD riêng (`scripts/lib/acad_link.py`), chỉ gắn phiên đang mở khi có `--attach`.

Bản clone dùng để tham khảo: `D:\Claude\AutoCAD STV Skills\autocad-dwg-stv-skill` (chỉ đọc).

### Bảng kế thừa chức năng (GĐ7, v1.1.0)
Mọi chức năng của repo tham khảo đều có chức năng tương ứng (viết lại, không chép mã):

| Repo tham khảo | AutoCAD STV Skills | Hơn ở đâu |
|---|---|---|
| `dwg_prompt_builder.py` – prompt Markdown của một DWG | `dwg_profile.py` | Mọi không gian/layout, kích thước kèm trị số, block có thuộc tính/xref, kiểu chữ đang dùng/SHX/TCVN3, khung tên mẫu, phân loại theo bảng kê/số vị trí, rủi ro |
| `dwg_redraw.py` – CopyObjects + đếm entity | `dwg_copy.py` + `dwg_compare.py` | Chép **mọi** layout kèm thiết lập in; đối chứng thêm trị số kích thước, layer, block, chữ, bao hình |
| Trích dữ liệu (DXFOUT/DATAEXTRACTION) để viết mã vẽ lại; `prompt-template.md` | `dwg_to_spec.py` → `draw_spec.py` / `spec_to_lisp.py` | Tự động; giữ block, khung, nhám, dung sai; mục không ánh xạ được vào danh sách cần duyệt |
| Chế độ ảnh + thông số → AutoLISP, khối 3D, khối tham số | `params` + biểu thức, `spec_to_lisp.py`, `solid3d` | AutoLISP chạy thử và đối chứng tự động; thể tích khối kiểm theo tính tay |
| `preflight_image_redraw.py` | `kiem_anh.py` (`image/preflight.gate`) | Cùng chặn theo profile; thêm dò khung, khổ giấy, nắn phối cảnh (W2) |
| `validate_image_redraw_spec.py` | `validate_spec.py` (`lib/spec.py`) | Thêm ràng buộc song song, vuông góc, đồng tâm, bằng bán kính, `trong_bao`, `khong_chong`; kiểm block, tham số |
| `draw_image_spec.py` (`--geometry-only`, `--omit`, `--space`, `--template`, `--text-font`, chống ghi đè, `--dry-run`) | `draw_spec.py` (`--chi-hinh-hoc`, `--bo`, `--khong-gian`, `--template`, `--font`, `--ghi-de`, `--dry-run`) | Hai backend (ezdxf không cần AutoCAD, COM); kích thước giữ `<>`; MLEADER thật; spec v2 đọc được (leader, table, layer tiếng Anh) |
| `inspect_dwg_output.py` | `inspect_dwg.py` | Thêm kiểm thiết lập TCVN, chữ nghiêng, đối tượng lạc, khối 3D; lấy yêu cầu từ spec |
| `render_dxf_preview.py` | `xem_truoc.py` (`lib/preview.py`) | Khổ theo khung trong bản vẽ, đúng tỷ lệ 1:k, PNG + PDF, trả phép đổi tọa độ cho chồng hình |
| `compare_redraw.py` | `so_chong_hinh.py` (`image/compare.py`) | Điểm neo theo tọa độ bản vẽ, tự dò khung khi không có neo, đổi khoảng cách ra mm giấy |
| `image_to_dxf_open_source.py` | `image_to_dwg.py --che-do tu-do` | Cực tính tự nhận, gộp đoạn trùng, layer TCVN, chồng hình, báo cáo |
| `pdf_vector_to_dxf.py` | `pdf_to_dwg.py --che-do tho` (và W1 đầy đủ) | mm thay point, trang xoay, `re`/`qu` kín, nhận đường tròn, nét đậm/mảnh/đứt, chữ TCVN3 |
| Manifest cuối (hash, profile, trạng thái) | `report.manifest()` → `*.manifest.json` | Do mọi luồng chính tự ghi |
| `agents/openai.yaml` (Codex) | `agents/openai.yaml` | |
| Ghi chú ổn định COM | `references/R3_ket-noi-autocad.md`, `lib/acad_link.py` | Chỉ thử lại khi COM bận; phiên riêng tự dọn |

## pdfparse và tcvn3 (dự án XCH37 của người dùng)
`D:\Claude\BV XCH37\0.3D\_Quan ly\scripts\`. `scripts/lib/tcvn3.py` chuyển từ `tcvn3.py` của dự án này và sửa lỗi nhận tên font subset dạng `ABCDEF+.VnArial`.

`scripts/pdf/` (GĐ2): `geom.py`, `classify.py`, `text.py`, `dims.py`, `views.py` là bản port nguyên văn từ `pdfparse/` (bản 09/12/2026). Chỗ sửa đánh dấu `[STV]` và ghi trong CHANGELOG. `analyze.py` viết lại từ `pdfparse/extract.py`, bỏ phụ thuộc thư mục dự án. `common.py`, `title_block.py`, `to_spec.py`, `verify.py` là mã mới.

## Khung bản vẽ mẫu cơ quan (người dùng cung cấp)
`D:\Claude\AutoCAD STV Skills\Template\Mau A0.dwg` … `Mau A4.dwg` (09/12/2026). `scripts/tao_khung.py` trích nét và nhãn của block `Khung ten 1`, `Khung ten BK` cùng kích thước khung vào `data/khung_mau.json` (kèm sha256). Không chép file DWG vào repo. Họ tên người ký trong mẫu chỉ ghi vào `config/site.local.json`.

## STVPlot
`D:\Claude\LispCAD\STVPlot …` (của người dùng). `scripts/stvplot_run.py` chỉ nạp và gọi lệnh `STVPLOT-AUTO`, không chép mã Lisp.

## STV Mechanical Standard
https://github.com/gennhan/STV-Mechanical-Standard, nhúng dưới dạng submodule `standards/` (tag v1.1.0). Đây là nguồn của mọi trị số tiêu chuẩn.

## skill-creator (Anthropic)
Thư mục `evals/` theo định dạng tình huống của skill-creator / `claude plugin eval` (schema 1.1) và dạng bộ câu kích hoạt `[{query, should_trigger}]`. Không chép mã.

## Thư viện
ezdxf (MIT), PyMuPDF (AGPL/thương mại), pywin32 (PSF), OpenCV (Apache 2.0), Pillow (HPND), Shapely (BSD-3-Clause).
