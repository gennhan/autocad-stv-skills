# Nhật ký thay đổi

## 1.2.1 – 23/12/2026 (lô M: vá cài đặt)
- **`requirements.txt` thiếu `shapely`**: W1 (`scripts/pdf/views.py`, `verify.py`) import thư viện này từ đầu nhưng chưa khai báo, nên máy cài mới gặp `ModuleNotFoundError` khi chuyển PDF. Đã thêm `shapely>=2.2` vào `requirements.txt` và `kiem_moi_truong.py`; test mới so mọi thư viện mà mã import với hai danh sách này. **Bản cài cũ cần chạy lại lệnh cài thư viện.**
- **Hướng dẫn cài bằng môi trường ảo** `.venv` trong thư mục skill (cài `--user` vẫn dùng được). `kiem_moi_truong` gợi ý lệnh cài theo đúng Python đang chạy.
- **Tìm STVPlot theo phiên bản** (`lib/stvplot.py`): `stvplot.lsp` nhận file, thư mục của một bản, hoặc thư mục chứa các thư mục `STVPlot …`. File khai báo không còn (STVPlot đổi tên file theo bản) thì lấy bản mới nhất bên cạnh và ghi cảnh báo `stvplot_lsp`. `--lsp` chỉ sai file thì vẫn báo lỗi.
- **DIMCEN = 0** trong dimstyle TCVN ở cả ba backend (DXF, COM, AutoLISP): kích thước bán kính/đường kính không tự vẽ dấu tâm, hết cảnh các dấu "+" chồng nhau khi nhiều kích thước chung tâm. Tâm thể hiện bằng `center_mark` [KN].
- **Bỏ mã chết**: phần gọi cầu nối nodal-acad và `choose_backend` trong `acad_link` (không lệnh nào dùng), cùng hai khóa config `backend_uu_tien`, `nodal_server_exe`. `site.local.json` cũ còn hai khóa này vẫn chạy.
- **CI GitHub Actions** (`.github/workflows/test.yml`): test offline trên Windows, Python 3.14 và 3.13, từ bản clone mới.
- **Python 3.13**: chạy đủ test offline. Sửa hai test chỉ đạt trên máy phát triển (cần có `site.local.json`; đòi đúng Python 3.14).
- Tài liệu eval: trên Windows gốc, `claude plugin eval` từ chối ca cần Bash; phải chạy trong WSL2.
- 218 test offline (thêm `tests/test_lo_m.py`).

## 1.2.0 – 10/12/2026 (lô L: chạy nhanh hơn, chạy độc lập)
Nghiên cứu tối ưu (`Test_Skill\toi_uu\BAO_CAO_TOI_UU.md`): đo từng lệnh, profile điểm nóng, chỉ giữ thay đổi cho kết quả giống hệt.
- **Chạy lô một phiên AutoCAD** – `scripts/chay_lo.py --lenh lo.txt`: nhiều lệnh trong một tiến trình, AutoCAD mở một lần (khi lệnh đầu tiên cần) và đóng khi hết lô. Mỗi lệnh COM chạy riêng mất ~13 s chỉ để khởi động/đóng AutoCAD; lô 6 lệnh COM: 103 s → 38 s. Một lệnh lỗi không làm mất kết quả lệnh sau; báo cáo `stv.chay_lo` ghi mã thoát, thời gian từng lệnh. `acad_link.dung_chung()`: `ComSession` trong khối mượn phiên chủ, đóng chỉ đóng bản vẽ của mình; `--attach` không bao giờ mượn.
- **Một file chạy độc lập** – `scripts/dong_goi.py` → `dist/autocad_stv.pyz` (~260 KB, 70 file): `py -3.14 autocad_stv.pyz <lệnh> [tham số]` chạy ở thư mục bất kỳ, không cần clone repo (vẫn cần Python và `requirements.txt`). Cấu hình máy: `site.local.json` cạnh file .pyz hoặc biến `AUTOCAD_STV_CONFIG` (`config.site_local_path()`).
- **Ảnh xem trước nhanh hơn** – `lib/preview_nhanh.py` thay hàm dựng đường của backend PyMuPDF (ezdxf) bằng bản ghi thẳng toán tử PDF, biến đổi float32 và định dạng số như MuPDF: nội dung PDF giống hệt từng byte. W1 trang A0 XCH37: 38,0 s → 27,0 s; trang A3: 6,9 s → 2,9 s.
- **W1 chồng hình nhanh hơn** – cây STRtree dựng trên từng đoạn 2 điểm thay polyline dài (viền chữ): khoảng cách giống hệt. Trên 100 000 điểm mẫu: tỷ lệ trong dung sai và max tính đủ, trung vị/p95 ước lượng trên mẫu con 20 000 điểm (`uoc_luong` trong metrics).
- **Kích thước đường kính thống nhất giữa backend**: AutoCAD `AddDimDiametric` đặt chữ phía điểm thứ nhất, ezdxf đặt chữ phía đối diện `chord`. Backend COM và AutoLISP nay truyền điểm đối diện trước – chữ ở cùng chỗ với DXF (quy ước spec: chữ phía đối diện `chord`). Trước đây bản vẽ COM có chữ đường kính lệch sang phía kia, có thể ra ngoài khung.
- `kiem_moi_truong`: thiếu thư mục `standards/` hạ xuống cảnh báo (giá trị tra nằm trong `data/tcvn_cad.json`); hiện đường dẫn config thực dùng.
- Bỏ mã chết: `image/trace._seg_dist`, `dwg_profile.counts_by_kind`.
- Đã thử và bỏ (kết quả không giống hệt hoặc không nhanh hơn): giải `fit_circle` bằng phương trình chuẩn, `max_distance` cho `query_nearest`.
- 212 test offline (thêm `tests/test_lo_l.py`).

## 1.1.6 – 10/12/2026 (lô K: chữ in hoa font H trong PDF font Type3)
Lỗi tìm ra khi so bản 1.1.5 với skill gốc (`Test_Skill\so_sanh\SO_SANH_V115.md`).
- **TCVN3 – chữ in hoa khi không biết font H**: PDF xuất từ Inventor đổi tên font thành Type3 `TT312t00`, nên chỉ đoán được chữ hoa theo từng từ (≥ 2 chữ ASCII hoa) – từ "Tù" chỉ có một chữ ASCII ra "Tự": "VIỆN Tự ĐỘNG HÓA KTQS", "Hệ THỐNG THỦY LỰC", "DẦM Và". Nay xét cả dòng: mọi chữ ASCII của dòng đều hoa (≥ 2 chữ) thì in hoa mọi từ. Từ đứng một mình vẫn cần ≥ 2 chữ ASCII ("Vỏ bọc" giữ nguyên). Trên 12 384 đoạn chữ TCVN3 của 394 trang XCH37: 224 đoạn sửa đúng, không đoạn nào đổi sai.
- 205 test offline (thêm vào `tests/test_lo_j.py`).

## 1.1.5 – 10/12/2026 (lô J: sửa lỗi tìm ra ở kịch bản test nâng cao)
Kịch bản 22 ca độ khó cao (`Test_Skill\kich_ban_nang_cao\`): bản vẽ thật XCH37 (A4…A0, chữ thành nét, sơ đồ), vòng kín DWG → PDF → W1 và ảnh méo → W2, khứ hồi DWG ↔ spec, A1 600 entity, nhiều tờ, tỷ lệ 1:5/2:1, tham số độc hại, TCVN3, ký tự đặc biệt, 10 lần COM liên tiếp.
- **W1 – chuỗi kích thước liền nhau**: nét mang được tìm cả trong vùng thân mũi tên (đường kích thước AutoCAD dừng ở đáy mũi tên – khoảng cho phép có sẵn nhưng vùng tìm ±0,5 quanh đỉnh không bao giờ chạm tới); hai mũi tên chung đỉnh chĩa ngược chiều thì chỉ nhận nét phía thân. Trước đây "50" lấy hình của "30" (vòng kín N01). Hồi quy trên 4 trang XCH37: số kích thước ghép được và số mục lệch không đổi (11, 35, 3, 240; lệch 0, 0, 0, 28).
- **W1 – đuôi sai lệch "0"**: "35 0", "Ø30 0" (số 0 của sai lệch in liền chữ) → chữ "35", "Ø30", sai lệch giữ trong `tolerance`.
- **W2 – ảnh chụp trên nền xám**: ngưỡng mực không vượt điểm 55 % từ màu giấy xuống nét đậm nhất (Otsu coi mặt bàn là mực); chọn khung trong khi mép giấy bao nó (cùng dáng, lùi vào bốn phía, ≥ 60 %). Ảnh trục bậc A3 chụp nghiêng trên bàn xám trước đây ra A0.
- **TCVN3 – nhận nhầm câu Unicode**: câu ≥ 3 từ mà mọi chữ có dấu là chữ Việt Latin-1 ("Ke góc tam giác vuông") không còn bị coi là TCVN3; trên 1 091 dòng TCVN3 thật chỉ mất 1.
- 198 test offline (thêm `tests/test_lo_j.py`).

## 1.1.4 – 10/12/2026 (lô I: sửa lỗi tìm ra khi chạy kịch bản test trên AutoCAD)
Kịch bản 38 ca, 8 cấp từ đơn giản đến phức tạp (`Test_Skill\kich_ban\`), chạy trên AutoCAD 2027, tìm ra 4 lỗi:
- **AutoCAD bận khi gán thuộc tính COM** (`Call was rejected by callee` lúc gán `ScaleFactor` thuộc tính khung tên): phép gán không đi qua `com_retry`. `acad_link.install_setattr_retry()` (gọi khi mở `ComSession`) bọc `CDispatch.__setattr__` để mọi phép gán thử lại khi bận. Chạy lại kịch bản còn gặp kiểu bận thứ hai: GetIDsOfNames thất bại nên win32com báo `AttributeError` (`Add.AddAttribute`, "Property '….TextAlignmentPoint' can not be set") → `com_retry` thử lại cả `AttributeError` (tối đa 20 × 0,3 s; tên sai thật vẫn báo lỗi). Lần chạy thứ ba còn gặp bận ở chỗ đọc thuộc tính/gọi phương thức trực tiếp (`e.ObjectName`, `tb.GetAttributes()`) → bọc cả `CDispatch.__getattr__` (đọc thuộc tính, phương thức trả về cũng thử lại); `ComSession.wait_quiescent()` chờ AutoCAD rảnh sau khi mở/tạo bản vẽ. Hai lượt chạy kịch bản sau đó: 38/38 cả hai.
- **Ảnh xem trước thiếu khung dung sai hình học**: ezdxf không vẽ TOLERANCE. `lib/preview_gdt.py` vẽ thay bằng nét/chữ ảo (ô ký hiệu bằng nét, không cần font gdt), điểm chèn giữa cạnh trái, cao 2h – đối chiếu AutoCAD: 27,9 × 7 so với 28,9 × 7. Có trong ảnh xem trước và chồng hình.
- **PDF xem trước bị phóng to** (chỉ còn một góc tờ) khi xuất cùng PNG: `render` gọi replay hai lần trên một backend, lần hai cộng dồn phép biến đổi. Nay một lần replay cho cả hai.
- **Dung sai kích thước ở backend COM/AutoLISP** hiện `0,0000 / −0,0210`: thêm `TolerancePrecision = 3`, `ToleranceSuppressTrailingZeros` như backend dxf (`0 / −0,021`).
- Ghi nhận chưa sửa: ảnh xem trước của DWG vẽ qua AutoCAD hiện chữ MLEADER đứng (DWG đúng: kiểu chữ TCVN nghiêng, bản in AutoCAD đúng); `validate_spec` `required_layers` không tính entity trong block.
- 190 test offline (thêm `tests/test_lo_i.py`).

## 1.1.3 – 10/12/2026 (lô H: áp dụng ý tưởng của skill gốc và mở rộng ý tưởng có sẵn)
- **Nguồn không đổi tự động**: `Report` tính lại sha256 đầu vào khi ghi báo cáo/in tóm tắt, thêm mục `nguon_khong_doi` (lỗi khi đầu vào bị sửa hoặc mất). Trước đây chỉ kiểm tay bằng sha256 trước/sau mỗi đợt thử.
- **Ghi đổi profile** (ý tưởng skill gốc): manifest so với manifest lần dựng trước cùng đích (kể cả tên có hậu tố thời gian); ghi `doi_profile`, hạ profile thì trạng thái tổng ít nhất `pass_with_warnings`.
- **W3 kiểm hình trong khung** với mọi loại khung (block STV, block thường, polyline, 4 LINE rời): `tcvn_audit.frame_fit(all_frames=True)` loại nét khung và block chứa khung; mức cảnh báo; `metrics.ngoai_khung`. `tcvn_fix` kiểm lại sau sửa.
- **`requirements.txt`** (bản tối thiểu = bản đã chạy đủ test) và **`scripts/kiem_moi_truong.py`** (chỉ đọc): Python, thư viện, `standards/`, file data, config máy, font `ariali.ttf`, AutoCAD trong config (ProgID trong registry, acad.exe), STVPlot. Cài đặt trong SKILL.md/README/hướng dẫn đổi sang `pip install -r requirements.txt`.
- **Duyệt theo độ tin cậy**: `validate_spec` liệt kê entity `confidence` < 0,6 (`tin_cay_thap`, cảnh báo) và evidence `inferred`/`unreadable` (`can_xem_suy_doan`, thông tin) trong `metrics.can_xem`; `draw_spec --danh-dau-suy-doan` vẽ bản sao của chúng lên layer `Gia dinh` (đỏ, không in).
- **Sửa lỗi**: `validate` gán đè `metrics` ở cuối nên mất `chuyen_doi_v2`, `params` (tồn tại ghi ở lô F).
- 183 test offline (thêm `tests/test_lo_h.py`).

## 1.1.2 – 10/12/2026 (lô G: sửa điểm yếu tìm ra khi so với skill gốc)
- **W2 tự do dò đường tròn mặc định** (`--khong-duong-tron` để tắt; `--duong-tron` cũ vẫn nhận). Ứng viên HoughCircles chỉ được nhận khi bán kính ≥ 3,5 lần bề rộng nét, ≥ 90 % chu vi có mực trên vành, và không vừa dày mực bên trong vừa có mực quanh ngoài – loại nét chữ 0, 6, 8, o, Q, Đ; vòng đồng tâm, đường tâm cắt qua vẫn giữ. Số bị loại: `vector_hoa.duong_tron_loai`. Ảnh toàn chữ: 0 đường tròn giả (trước 25); scan mẫu: còn đúng lỗ Ø20.
- **Nét 1 px không khử răng cưa** (AutoCAD chụp màn hình): `ink_mask` lấy lại pixel vượt ngưỡng trên ảnh gốc thuộc mảng liền ≥ 12 px (đoạn chéo không còn bị làm mờ mất); khúc mảnh ngắn giữa hai vòng tròn thành đoạn thẳng và nối với đoạn cùng phương. Ảnh 5 vòng tròn nét 1 px: đúng 5 đường tròn + 7 đoạn.
- **Chồng hình: sàn 1 px nguồn** cho ngưỡng mm (`image/compare.limit_mm`, `nguong_nang`, mục thông tin `nguong_duoi_1px`), áp cho `so_chong_hinh` và `pdf_to_dwg --che-do tho`. Ảnh màn hình 1 px = 0,69 mm giấy: hết `needs_review` oan; lệch thật vẫn bị bắt.
- **Sửa lỗi**: đồ nét tự do unitless (không `--mm-px`) báo `fail` vì kiểm spec đòi cặp điểm cho hiệu chuẩn `visual-only`; nay `visual-only` chỉ cần hệ số như `sheet-scale`.
- `evals/chon_luong.json`: 19 câu giao việc kèm luồng và script phải gọi đầu tiên.
- Mã nguồn biên dịch được bằng Python 3.13 (chưa chạy test trên 3.13).
- 177 test offline (thêm `tests/test_lo_g.py`).

## 1.1.1 – 10/12/2026 (lô F: sửa 9 điểm yếu tìm ra khi thử mục 7)
- **`dwg_copy` chép nguyên file** (mặc định): DWG → DWG sao nguyên byte (sha256 trùng), DXF → DWG qua AutoCAD SaveAs từ bản sao tạm. Giữ cả định nghĩa không dùng – bản 1.1.0 chép `Template\Mau A3.dwg` mất 660/662 block (có `Khung ten BK`, `Khung A4 Dung`), 41 layer, 38 kiểu chữ, 14 dimstyle mà vẫn `pass`. Cách cũ (CopyObjects, như PURGE) thành `--chi-dang-dung`.
- **`dwg_compare` chế độ `chep`** so đủ bảng định nghĩa (block, layer, kiểu chữ, dimstyle, linetype – hồ sơ thêm `linetype`): thiếu cái nào là lỗi. Chế độ mới `chep_dang_dung`: thiếu định nghĩa không dùng chỉ ghi thông tin. Báo cáo có `metrics.dinh_nghia`, tỉ lệ kích thước file.
- **Hình trong khung**: `inspect_dwg` (COM) và `draw_spec` (sau khi vẽ, cả hai backend; `tcvn_audit.frame_fit`) kiểm mọi đối tượng nằm trong khung trong của block STV_KHUNG_A* (`trong_khung`, lỗi) và không chồng khung tên (`de_khung_ten`, cảnh báo). Kiểm này bắt được luôn lỗi của mẫu `tam_de_td01`/`tam_de_tham_so` (chữ "100" đè nét khung trái): gốc khung dời 5 mm.
- **AutoLISP tham số theo tỷ lệ**: `drawing_scale` là biểu thức (`"=k"`) thì khung/khung tên chèn tỷ lệ `p:k`, DIMSCALE/LTSCALE, cỡ nhám, mũi tên và chữ leader nhân `p:k`. Chữ có `{tham số}` (text, mtext, leader, thuộc tính khung tên và block, chữ kích thước ghi đè) ghép khi chạy bằng `stv:fmt` – vd ô tỷ lệ `"1:{k}"`, `"Chiều dày tấm s = {s}"`. Mẫu `tam_de_tham_so.json` có tham số `k` (k = 1 giống bản cũ; `--param L=200 --param k=2` vẽ 1:2 vừa A4).
- **W2 tự do** (`trace_tu_do`): đường tròn dò trước và khớp lại tâm/bán kính, xóa khỏi mặt nạ trước Hough (hết dây cung giả); đoạn thẳng khớp lại theo tâm nét; gộp đoạn khi pixel khớp một đường (nét xiên mảnh bậc thang → 1 đoạn); đầu mút bắt vào giao điểm; bỏ mảnh mực dư dọc nét đã dò (hết polyline trùng đường tròn); tọa độ theo tâm pixel (+0,5 px). Ảnh thử: từ 8 đoạn + 12 polyline (lệch 0,5–1,2 mm) còn 5 đoạn + 1 đường tròn, đúng 270 × 160, R35.
- **W2 vùng chữ**: vùng ghi `""` được đồ lại thành nét (trước đây mực bị bỏ luôn); `{"bo": true}` để bỏ hẳn. Hai nửa dòng chữ bị nét dài cắt ngang được gộp. Đoạn xiên thẳng hàng bị nét khác cắt qua được gộp; khúc thẳng hàng không còn bị nhận là gạch mặt cắt (đo pháp tuyến, không đo khoảng cách tới đoạn).
- **Ảnh xem trước** (không có khung): nới hộp 1,5 mm giấy mỗi phía – nét nằm đúng mép bao hình không còn bị cắt (chồng hình báo "thiếu" cạnh phải).
- **`kiem_anh`/cửa kiểm W2 kiểm mốc**: mốc phải đo được (2 điểm ảnh + độ dài), các mốc nhất quán (`--dung-sai-moc`, 2 %), ảnh có dpi + `--ty-le` thì tỷ lệ suy ra phải khớp; sai ở strict-dimensioned là `blocked`. Trước đây chỉ đếm số mốc.
- **TCVN3**: chữ Unicode tiếng Việt (é, ê, á, × trùng vùng mã TCVN3) không còn bị báo là TCVN3; nhận TCVN3 khi có ký tự 0xA1–0xBE, chữ hoa Latin-1 giữa chữ thường (`tiÕt`) hoặc ≥ 2 ký tự đặc trưng.
- Nhỏ: manifest `dwg_to_spec`/`dwg_copy` ghi đơn vị; ghi chú chuyển đổi spec v2 (đổi layer, bỏ `text_style`) vào giả định của báo cáo.
- 171 test offline (thêm `tests/test_lo_f.py`; sửa test cửa kiểm và test tấm L = 200 theo hành vi mới).

## 1.1.0 – 09/12/2026 (GĐ7: kế thừa toàn bộ chức năng repo tham khảo)
Gộp các lô A–D dưới đây, cộng phần phát hành:
- Mọi chức năng của pengxiaoan/autocad-dwg-redraw-skill có chức năng tương ứng, bảng đối chiếu ở `NOTICE.md`. Cố ý không kế thừa `--restart-autocad` (tắt mọi AutoCAD) và việc mặc định gắn vào phiên người dùng.
- Chữ trong bản vẽ: Arial nghiêng (yêu cầu người dùng).
- SKILL.md: mô tả mới (bỏ loại trừ "mô hình 3D", giữ loại trừ Inventor/SolidWorks/Revit và 3D phức tạp; thêm sao chép DWG, AutoLISP, khối 3D, chồng hình), bảng luồng W1–W6 và nghiệm thu.
- `references/W6_tham-so-autolisp-3d.md` mới; R1, R2, R3, W1, W2, W4 cập nhật.
- `agents/openai.yaml` (Codex) và mục cài đặt Codex trong hướng dẫn.
- W1 chế độ thô: hệ số rộng chữ theo chiều dài dòng PDF (không tràn ô).
- Eval: thêm 4 tình huống (`w5-ho-so-dung-lai`, `w2-anh-tu-do`, `spec-v2-tuong-thich`, `w6-tham-so-lisp-3d`) và 6 câu kích hoạt (26 câu); đường chuẩn trong `tests/test_eval_duong_chuan.py`. 154 test offline.

## 1.1.0-loD – 09/12/2026 (GĐ7 lô D: tham số, block, AutoLISP, khối 3D)
- `lib/bieu_thuc.py`: khối `params` và biểu thức `"=L-2*a"` ở mọi trường số (duyệt cây ast, không eval; + − × ÷ ** %, min max abs round sqrt, sin cos tan theo độ, asin acos atan atan2, pi); tham số tham chiếu nhau; chữ có `{ten}` (vd `"4 lỗ Ø{d}"`). `draw_spec --param L=200` vẽ lại khi đổi kích thước.
- Ràng buộc mới `trong_bao` (entity nằm trong hộp hoặc trong một rectangle) và `khong_chong` (hình kín không chồng nhau).
- `spec.blocks` + entity `insert` (tỷ lệ, góc, thuộc tính) cho cả hai backend; `dwg_to_spec` giữ block thành `blocks` + `insert` (mặc định; `--phan-ra-block` để phân rã như trước).
- Entity `solid3d`: đùn (`chieu_cao`, `goc_vat`) hoặc xoay (`truc`, `goc`) biên dạng kín (`points` / `center`+`radius` / `ref`), cao độ `z`, phép `boolean` cộng/trừ/giao; backend COM và AutoLISP (backend dxf bỏ qua, cảnh báo). `the_tich_mong_doi` → kiểm thể tích. Mẫu `samples/tam_de_3d.json`: 119 304,0715 mm³ đúng như tính tay.
- `lib/lisp.py` + `scripts/spec_to_lisp.py`: spec → AutoLISP tham số hóa (khối setq tham số, `stv:setup` TCVN với Arial nghiêng, block tĩnh bằng entmake, block của spec và hình học theo biểu thức, lệnh `STV_VE`); chữ ngoài ASCII ghi dạng mã U+XXXX của AutoCAD. `--chay` chạy .lsp trong phiên AutoCAD riêng (bắt lỗi LISP qua USERS1, TRUSTEDPATHS trả lại như cũ), vẽ cùng spec bằng `draw_spec --backend com` và đối chứng (cả thể tích khối 3D). `--param` đổi giá trị mặc định.
- Mẫu `samples/tam_de_tham_so.json`. 146 test offline (thêm `tests/test_lo_d.py`, test block khứ hồi).

## 1.1.0-loC – 09/12/2026 (GĐ7 lô C: ảnh/PDF tổng quát, spec v2, cờ draw_spec)
- `image/preflight.gate` + `scripts/kiem_anh.py`: cửa kiểm đầu vào theo profile (strict-dimensioned thiếu đơn vị hoặc mốc → `blocked`; hybrid thiếu → cần duyệt), cạnh ngắn tối thiểu, tương phản (độ lệch chuẩn), độ nét, giống tờ giấy, xoay EXIF, khung. W2 gọi trước khi dựng (`--profile`, `--don-vi`, `--neo`, `--canh-ngan-min`).
- W2 `--che-do tu-do` (`image/trace_tu_do.py`): ảnh bất kỳ không cần khung – cực tính tự nhận (nét sáng nền tối của ảnh chụp màn hình CAD), Hough bắt ngang/đứng và gộp đoạn, đường tròn, đường viền tự do → polyline; `--mm-px` hoặc unitless; chồng hình raster.
- W1 `--che-do tho` (`pdf/raw.py`): mọi path PDF → mm tờ giấy (trang xoay, `re`/`qu` kín, Bezier, nhận lại đường tròn, nét đậm/mảnh/đứt theo bề rộng và dashes, vùng tô → hatch SOLID với `--vung-to`, chữ đọc được + TCVN3); chồng hình raster trang PDF (bỏ vùng chữ).
- Spec v2 (repo tham khảo): `leader` → `mleader`; entity mới `table`; layer OBJECT/HIDDEN/CENTER/DIM/TEXT/BORDER… → layer TCVN, layer lạ tự khai báo, linetype không có bị bỏ; `required_layers` đổi theo; kiểm `required_view_ids`.
- `draw_spec`: `--chi-hinh-hoc`, `--bo`, `--khong-gian paper`, `--template` (.dxf với dxf, .dwt/.dwg với com), `--font` (chữ không phải Latin), không ghi đè file có sẵn (tên mới + hậu tố thời gian) trừ `--ghi-de`.
- 131 test offline (thêm `tests/test_lo_c.py`).

## 1.1.0-loB – 09/12/2026 (GĐ7 lô B: nghiệm thu chung)
- `lib/preview.py` + `scripts/xem_truoc.py`: ảnh xem trước PNG/PDF khổ cố định (khổ theo khung A0–A4 trong bản vẽ, đúng tỷ lệ 1:k; không có khung thì khổ chỉ định, vừa lề 10 mm), in đen hoặc giữ màu, audit DXF; trả phép đổi model → pixel. `draw_spec` (CLI), W1, W2 tự ghi `<out>.xem_truoc.png`.
- `image/compare.py` + `scripts/so_chong_hinh.py`: chồng hình nguồn (ảnh/PDF) ↔ CAD (DXF/DWG/PNG) đăng ký bằng ≥ 4 điểm neo (homography RANSAC từng view, `source_roi`), điểm neo theo tọa độ bản vẽ hoặc pixel, tự dò 4 góc khung khi không có neo; ảnh cạnh nhau, chồng hình, sai khác, mặt nạ thiếu/thừa; khoảng cách nét CAD → mực nguồn (trung vị, p95, px và mm giấy), tỷ lệ trong ngưỡng 0,25/0,5/1 mm, độ phủ nguồn. `image/verify` thêm p95.
- `inspect_dwg.py`: `--spec`, `--don-vi`, `--layer-bat-buoc`, `--chi-hinh-hoc`; kiểm số entity mỗi layout, đối tượng nằm xa vùng chính, chữ có ký tự thay thế, khối 3D (thể tích).
- `report.manifest()`: manifest cuối (file + sha256 + vai trò, các báo cáo, giả định, trạng thái nặng nhất). `draw_spec`, `pdf_to_dwg`, `image_to_dwg`, `dwg_copy`, `dwg_to_spec` ghi `*.manifest.json`.
- 123 test offline (thêm `tests/test_nghiem_thu.py`).

## Chữ Arial nghiêng – 09/12/2026 (yêu cầu người dùng, gộp vào 1.1.0)
- Kiểu chữ TCVN đổi sang **Arial nghiêng** (`ariali.ttf`, `data/tcvn_cad.json` → `text_style.nghieng`); không dùng chữ đứng. ezdxf: file font + dữ liệu font mở rộng (họ Arial, cờ nghiêng); COM: `SetFont(…, Italic=True)`. Đã kiểm trên AutoCAD 2027 cả hai backend: `GetFont` trả Arial, nghiêng.
- `inspect_dwg` và `tcvn_audit` thêm mục `chu_nghieng` (cảnh báo khi kiểu chữ đứng); `tcvn_fix` đặt lại kiểu TCVN thành nghiêng. Đo bề rộng chữ (co chữ vừa ô khung tên) theo metric `ariali.ttf`.
- `acad_link.ComSession.open`: chờ khi `Documents` còn là `<unknown>` ngay sau khởi động (lỗi `<unknown>.Item` lúc chuyển DXF → DWG).

## 1.1.0-loA – 09/12/2026 (GĐ7 lô A: W5 DWG nguồn)
Kế thừa luồng "Source DWG" của repo tham khảo (NOTICE.md), viết lại trên lõi chung.
- `lib/dwg_profile.py` + `scripts/dwg_profile.py`: hồ sơ bản vẽ (JSON + Markdown làm prompt riêng): định danh, entity theo từng không gian và loại (kích thước tách theo kiểu), layer, block, kiểu chữ/dimstyle (đang dùng hay không, tính theo block thực sự được chèn), kích thước, chữ, bao hình (toàn bộ và phần hình học), khung + khung tên, phân loại, rủi ro.
- `lib/dwg_compare.py` + `scripts/dwg_compare.py`: đối chứng hai bản vẽ, chế độ `chep` (giống hệt) và `dung_lai` (dựng lại/TCVN). Mất kích thước luôn là `fail`.
- `scripts/dwg_copy.py`: bản sao chính xác bằng `CopyObjects` – model và **mọi layout** (thiết lập in qua `CopyFrom`, thứ tự tab, xóa layout thừa), tờ mới không dùng template, đích trùng tên thêm hậu tố thời gian; tự đối chứng.
- `lib/dwg_spec.py` + `scripts/dwg_to_spec.py`: DWG/DXF → spec (line, polyline/bulge, spline, ellipse, text/TCVN3, mtext, 5 kiểu kích thước, hatch, mleader, gdt + leader, khung STV, nhám STV, block phân rã). Entity chưa ánh xạ vào mục cần duyệt. `--dung-lai` vẽ lại và đối chứng.
- `lib/ky_hieu.parse_gdt`: đọc ngược nội dung TOLERANCE thành `frames`.
- `lib/tcvn_audit.find_title_blocks`: nhận khung tên khi khung là block STV (góc khung trong theo lề chuẩn) – W3 cũng được lợi.
- `draw_spec`: kích thước song song (ezdxf) ghi đúng dimtype 1 như AutoCAD; `run(session=...)` dùng lại phiên AutoCAD; backend COM đóng tài liệu sau khi lưu. `acad_link.new_document(use_default=False)`.
- `references/W5_dwg-nguon.md`; SKILL.md thêm W5. 115 test offline (thêm `tests/test_w5.py`).

## 1.0.1 – 09/12/2026 (sửa ký hiệu nhám)
- `roughness`: trị số (thuộc tính RA) căn phải sát nhánh dài. Trước đây căn trái nên trị số 4 ký tự trở lên (`12,5`, `Rz40`) đè lên nhánh dài.
- `roughness` + `chung: true`: "(√)" thành block `STV_NHAM_NGOAC` (ngoặc là cung cao 3,5h, √ cùng cỡ ký hiệu chính), chèn cùng điểm, tỷ lệ, góc xoay với ký hiệu chính. Trước đây ngoặc là chữ cao 3,6·k (12,6 mm) nên cả cụm to và tràn sát nét khung.
- Hai backend (ezdxf, COM) đổi giống nhau; thêm 2 test.

## 1.0.0 – 09/12/2026 (GĐ6: eval, hướng dẫn, phát hành)
- `HUONG-DAN-SU-DUNG.md`: cài đặt, đăng ký skill trên Claude Code/Antigravity/ứng dụng Claude, cách giao việc từng luồng, đọc trạng thái, an toàn, đổi mẫu khung, sự cố, giới hạn.
- `evals/kich_hoat.json` (20 câu nên/không nên gọi skill) và 5 tình huống `evals/<case>/` (W1, W2, W3, W4, template) theo định dạng `claude plugin eval`.
- `tests/test_eval_duong_chuan.py`: chạy đường chuẩn của từng tình huống trên đúng file đầu vào và kiểm các điều grader đòi hỏi; kiểm định dạng case.
- `samples/tam_de_td01.json`: spec đường chuẩn W4.
- Mô tả skill viết lại: thêm bảng kê, số vị trí/nhám/GD&T, in PDF STVPlot, scan; nêu rõ khi không dùng (3D, Inventor/SolidWorks/Revit, chỉ tra tiêu chuẩn, PDF → Excel).
- Sửa `draw_spec.dim_text`: kích thước đường kính/bán kính có chữ dạng `4 lỗ Ø11`, `2×Ø10`, `4×R5` không còn lặp ký hiệu (AutoCAD tự thêm Ø/R vào `<>`); đã kiểm trong AutoCAD 2027.
- README viết lại theo trạng thái 1.0.

## 0.5.0 – 09/12/2026 (GĐ5: W2 ảnh/scan → DWG)
- `scripts/image/preflight.py`: đọc ảnh/trang PDF, chất lượng, khung trong (tứ giác lớn nhất), khổ giấy theo tỉ lệ khung tên/khung, nắn phối cảnh về hệ tờ 10 px/mm.
- `scripts/image/trace.py`: đường tròn (HOUGH_GRADIENT_ALT + kiểm mực chu vi), vùng chữ (bỏ thành phần mảnh-dài, chuỗi gạch; gộp cùng dòng), nét ngang/đứng (dải + bề dày, nét đứt khuất/tâm), cung/xiên/gạch mặt cắt trên xương, đậm/mảnh, khung.
- `scripts/image/to_spec.py`, `verify.py`, `scripts/image_to_dwg.py`: spec visual-trace, ảnh cắt vùng chữ + `chu.json` do agent đọc (xoay, evidence), `--khung mau`, chồng hình raster hai chiều (loại vùng chữ/khung ở cả hai phía).
- 82 test offline (thêm `tests/test_w2.py` – ảnh scan giả sinh trong test).

## 0.4.0 – 09/12/2026 (GĐ4: W3 rà soát – sửa DWG theo TCVN)
- `lib/dwg_doc.py`: đọc/ghi DWG qua AutoCAD (bản sao → DXF tạm, tên tạm riêng mỗi lần) + ezdxf.
- `lib/tcvn_audit.py` + `scripts/tcvn_audit.py`: rà soát đơn vị, layer (gợi ý ánh xạ theo tên/nội dung/kiểu nét/bề rộng – `data/w3_tcvn.json`), ByLayer, chữ (font SHX, TCVN3, rỗng, cỡ nhỏ), dimstyle (dấu phẩy, mũi tên 30°, DIMTAD, ghi đè), nét dài 0/trùng, khung (block, polyline, 4 LINE rời, khung trong 20/5; chọn khổ khớp nhất), mục dọn được, C10 A1/A2/A3/A5/A6/C5/C6/D7; hồ sơ Markdown.
- `lib/tcvn_fix.py` + `scripts/tcvn_fix.py`: sửa trên bản sao theo bước (don_vi, thiet_lap, layer, bylayer, chu, kich_thuoc, don_dep; don_block tùy chọn); gợi ý suy đoán chỉ áp khi `--ap-dung-suy-doan`; đọc lại file kết quả và rà soát sau; ezdxf audit sau sửa.
- `tcvn_setup.setup_dxf(force=True)`: đặt lại kiểu chữ/dimstyle "TCVN" có sẵn.
- `samples/tao_dxf_can_sua.py` (bản vẽ lỗi tổng hợp); 77 test offline (thêm `tests/test_w3.py`).

## 0.3.0 – 09/12/2026 (GĐ3 lô 2: ký hiệu, bảng kê, STVPlot)
- Font kiểu chữ TCVN: **Arial** (theo người dùng), bỏ ưu tiên TCVN 7284.
- Spec + `draw_spec` (ezdxf và COM): `hatch`, `spline`, `ellipse`, `mleader`, `balloon`, `roughness` (block `STV_NHAM`, `STV_NHAM_CAT`, `STV_NHAM_KHONG` có thuộc tính RA, B03), `gdt` (TOLERANCE + LEADER, B01), `parts_list` (bảng kê trên khung tên, C09 §6.2); text `align`; `metadata.khung` dạng danh sách.
- `lib/ky_hieu.py`, `lib/bang_ke.py`, `data/bang_ke.json`.
- `scripts/tao_bang_ke.py`: tờ bảng kê A4 nhiều trang (C09 §6.1), tiêu đề phần theo TCVN 3824.
- `scripts/stvplot_run.py`: in DWG ra PDF bằng STVPLOT-AUTO trong phiên AutoCAD riêng.
- MLeader: gạch chân toàn bộ chữ (mã 8) để số vị trí nằm trên giá – mã 5 không tác dụng với chữ một dòng; COM AddLeader dùng mã 2 (đường thẳng có mũi tên).
- `acad_link.object_array()`.
- 69 test offline (thêm `tests/test_lo2.py`); mẫu `samples/mau_ban_ve_lap.json`, `samples/bang_ke_mau.csv`.

## 0.3.0-lo1 – 09/12/2026 (GĐ3 lô 1: khung bản vẽ mẫu cơ quan)
- `scripts/tao_khung.py --trich`: đọc DWG mẫu A0–A4 (bản sao, phiên AutoCAD riêng) → `data/khung_mau.json` (khổ, lề đo được, sha256, nét + nhãn khung tên TK 185×55 và BK 185×40); họ tên/ngày → `config/site.local.json`.
- `scripts/lib/khung.py`: block khung `STV_KHUNG_A0..A4` và khung tên `STV_KHUNG_TEN`, `STV_KHUNG_TEN_BK` có thuộc tính (ezdxf và COM); điền từ khung tên đọc được (giữ đúng hàng người ký), co chữ vừa ô theo metric font (`lib/chu.py`); `mac_dinh: false` cho tài liệu dựng lại.
- Spec: `metadata.khung`, `metadata.title_block`; text `width_factor`. `draw_spec` chèn khung theo `drawing_scale`.
- `tcvn_setup.py --khung [--mau BK] [--ty-le]`: template DXF/DWT có khung + khung tên.
- W1 `--khung mau`: thay khung/khung tên PDF bằng block mẫu; chữ W1 giữ chiều dài dòng như PDF.
- Kiểu chữ TCVN ưu tiên font **TCVN 7284** (có trên máy), dự phòng Arial.
- `acad_link`: `com_attr()` thử lại khi AutoCAD bận; từ chối dùng phiên trùng PID một AutoCAD có sẵn (không bao giờ Quit/kill phiên người dùng).
- 55 test offline (thêm `tests/test_khung.py`); `samples/mau_co_khung.json`.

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
