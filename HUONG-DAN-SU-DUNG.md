# Hướng dẫn sử dụng AutoCAD STV Skills

Dành cho kỹ sư làm bản vẽ cơ khí 2D bằng AutoCAD cùng Claude Code hoặc Google Antigravity. Người phát triển skill đọc thêm `README.md` và `references/`.

## 1. Skill làm được gì
Mọi luồng đều tạo một **spec** (bản đặc tả JSON `stv.dwg/1.0`). Từ spec, skill vẽ ra DXF/DWG theo TCVN, tự kiểm, rồi ghi báo cáo `*.bao_cao.json`.

| Việc | Lệnh chính | Ghi chú |
|---|---|---|
| **W1** – PDF vector → DWG | `pdf_to_dwg.py` | Nét theo layer TCVN, chữ Unicode, kích thước DIMENSION thật, đọc khung tên, tự chồng hình |
| **W2** – ảnh chụp/scan → DWG | `image_to_dwg.py` | Nét tự động; chữ do agent đọc từ ảnh cắt; kích thước chỉ là `scaled` |
| **W3** – rà soát, sửa DWG cũ theo TCVN | `tcvn_audit.py`, `tcvn_fix.py` | Chữ TCVN3 → Unicode, layer, dimstyle, dọn dẹp; luôn ghi ra file mới |
| **W4** – vẽ từ mô tả/spec | `draw_spec.py` | Hình học, kích thước, hatch, mleader, số vị trí, nhám, GD&T, bảng, block, khung tên mẫu |
| **W5** – DWG có sẵn | `dwg_profile.py`, `dwg_copy.py`, `dwg_compare.py`, `dwg_to_spec.py` | Hồ sơ bản vẽ, bản sao chính xác mọi layout, so hai bản vẽ, trích thành spec để dựng lại |
| **W6** – tham số, AutoLISP, 3D | `draw_spec.py --param`, `spec_to_lisp.py` | Đổi kích thước rồi vẽ lại; file .lsp tham số; khối 3D đùn/xoay có lỗ |
| Xem trước, chồng hình | `xem_truoc.py`, `so_chong_hinh.py` | PNG/PDF khổ cố định; so bản vẽ với ảnh/PDF gốc bằng điểm neo |
| Kiểm ảnh đầu vào | `kiem_anh.py` | Độ phân giải, độ nét, khung; chặn khi profile cần đơn vị/mốc mà thiếu |
| Tờ bảng kê A4 | `tao_bang_ke.py` | Từ CSV/JSON |
| Template `.dwt` TCVN | `tcvn_setup.py` | Layer, nét, kiểu chữ Arial nghiêng, dimstyle (mũi tên 30°, dấu phẩy), có thể kèm khung |
| In PDF theo khung | `stvplot_run.py` | Gọi STVPlot (`STVPLOT-AUTO`), bookmark theo ký hiệu |
| Kiểm cấu trúc DWG | `inspect_dwg.py` | Chỉ đọc |

Trị số tiêu chuẩn (nét, chữ, kích thước, khung tên) lấy từ **STV Mechanical Standard**, nhúng trong thư mục `standards/`.

## 2. Cài đặt (một lần)
**Yêu cầu:** Windows, Python 3.14 (hoặc 3.13), AutoCAD 2027 (đã thử; 2020 dùng được phần COM nếu còn cài). Các phần kiểm spec, ghi DXF, chạy test không cần AutoCAD.

1. Lấy mã nguồn, **kèm submodule** tiêu chuẩn (thay `<repo>` bằng địa chỉ kho Git của anh):
   ```bash
   git clone --recurse-submodules <repo> AutoCAD-STV-Skills
   ```
   Đã có sẵn bản sao mà thiếu `standards/` thì chạy `git submodule update --init`.
2. Cài thư viện Python vào môi trường ảo `.venv`, chạy từ thư mục skill:
   ```bash
   py -3.14 -m venv .venv
   ```
   ```bash
   .venv/Scripts/python -m pip install -r requirements.txt
   ```
   Khi có `.venv`, thay `py -3.14` trong mọi lệnh bằng `.venv/Scripts/python`. Không dùng môi trường ảo thì chạy `py -3.14 -m pip install --user -r requirements.txt`. Mỗi lần cập nhật skill nên chạy lại lệnh cài, vì danh sách thư viện có thể đổi.

   Kiểm máy (chỉ đọc, không mở AutoCAD): `.venv/Scripts/python -X utf8 scripts/kiem_moi_truong.py` – báo phiên bản Python, thư viện thiếu hoặc cũ, submodule `standards/`, font `ariali.ttf`, AutoCAD trong config (ProgID, acad.exe), STVPlot. Lỗi là phần lõi không chạy được; cảnh báo là một luồng không chạy được (thiếu AutoCAD thì vẫn dùng được phần DXF).
3. Chép `config/site.example.json` thành `config/site.local.json` và sửa cho đúng máy:
   - `autocad.phien_ban_mac_dinh`, `progid`, `acad_exe`;
   - `khung.thu_muc_mau`: thư mục các file `Mau A0.dwg` … `Mau A4.dwg`;
   - `stvplot.lsp`: file Lisp STVPlot, hoặc thư mục chứa các thư mục `STVPlot …` (tự lấy bản mới nhất).

   File này không đưa lên Git. Họ tên người ký mặc định chỉ nằm ở đây.
4. Kiểm offline:
   ```bash
   py -3.14 -X utf8 -m pytest -q tests
   ```
5. Đăng ký skill. Tên skill là `autocad-stv`, nên đặt tên thư mục đúng như vậy:

| Nền tảng | Nơi đặt thư mục skill |
|---|---|
| Claude Code (mọi dự án) | `%USERPROFILE%\.claude\skills\autocad-stv\` |
| Claude Code (một dự án) | `<dự án>\.claude\skills\autocad-stv\` |
| Antigravity (khuyến nghị: theo dự án) | `<workspace>\.agents\skills\autocad-stv\` |
| Ứng dụng Claude (web/desktop) | Nén thư mục thành .zip rồi tải lên mục Skills |
| Codex | `%USERPROFILE%\.codex\skills\autocad-stv\` (Codex đọc `SKILL.md` và `agents/openai.yaml`; gọi bằng `$autocad-stv`) |

   Trên Windows, thay vì chép, có thể tạo liên kết thư mục để `git pull` cập nhật luôn skill:
   ```bash
   cmd /c mklink /J "%USERPROFILE%\.claude\skills\autocad-stv" "D:\Claude\AutoCAD STV Skills\AutoCAD-STV-Skills"
   ```
6. **Tùy chọn – một file chạy độc lập:** `py -3.14 -X utf8 scripts/dong_goi.py` tạo `dist/autocad_stv.pyz`. Chép file này sang máy khác (đã cài Python 3.14 và thư viện) rồi gọi `py -3.14 -X utf8 autocad_stv.pyz <lệnh> [tham số]`, ví dụ `autocad_stv.pyz draw_spec --spec bv.json --out bv.dxf`; gọi không tham số để liệt kê lệnh. Cấu hình máy là `site.local.json` đặt cạnh file .pyz (hoặc biến môi trường `AUTOCAD_STV_CONFIG`). Lần chạy đầu giải nén vào `%LOCALAPPDATA%\autocad_stv\`.

   Ứng dụng Claude chạy trong sandbox Linux, không có AutoCAD. Ở đó chỉ dùng được các phần ra DXF (W1, W2, W3, W4 với `--out *.dxf`).

## 3. Giao việc cho agent
Cứ nói tự nhiên, kèm đường dẫn file. Ví dụ:

- **W1:** "Chuyển trang 3 của `D:\BV\GiaDo.pdf` thành DWG theo TCVN, kiểm lại và báo chỗ cần xem."
- **W2:** "Vẽ lại bản scan `bich_noi.jpg` thành DWG, có cả chữ và số."
- **W3:** "Rà soát `TrucChinh.dwg` theo TCVN, chỉ báo cáo." Hoặc: "Chuẩn hóa file này, giữ nguyên bản gốc."
- **W4:** "Vẽ tấm đế CT3 160×100 dày 8, bốn lỗ Ø11 cách mép 15, lỗ giữa Ø30, khổ A4 tỷ lệ 1:1, ký hiệu TD-01, xuất DWG."
- **Template:** "Tạo template A3 có khung tên cơ quan, lưu `STV_A3.dwt`."
- **In:** "In `CumKhoa.dwg` ra PDF theo khung, bookmark theo ký hiệu bản vẽ."
- **W5:** "Lập hồ sơ `GiaDo.dwg`." · "Chép nguyên `GiaDo.dwg` sang file mới, giữ các layout in, kiểm có thiếu kích thước không." · "Trích `GiaDo.dwg` thành spec rồi vẽ lại theo TCVN."
- **W6:** "Làm bản vẽ tấm đế tham số L × B, xuất thêm file AutoLISP và khối 3D." · "Vẽ lại bản đó với L = 200."
- **Ảnh bất kỳ:** "Đồ lại ảnh chụp màn hình AutoCAD nền đen này thành DXF, 1 px = 0,5 mm."
- **PDF không phải bản vẽ cơ khí:** "Chuyển sơ đồ khối trong `SoDo.pdf` trang 1 thành DXF."
- **So với bản gốc:** "Chồng hình `ra.dwg` lên `scan.jpg`, dùng 4 góc tấm làm điểm neo."

**Kết quả thường gồm:** file DXF/DWG mới; `*.spec.json`; `*.bao_cao.json` (trạng thái); `*.xem_truoc.png` (ảnh xem trước); `*.manifest.json` (danh sách file + hash + trạng thái tổng); `*.chong_hinh.png` (ảnh chồng hình với bản gốc, ở W1 và W2); W3 và W5 có thêm hồ sơ `.md`; W6 có file `.lsp`.

**Chữ trong bản vẽ:** kiểu chữ TCVN là **Arial nghiêng**, không dùng chữ đứng. `inspect_dwg.py` và `tcvn_audit.py` báo khi gặp kiểu chữ đứng; `tcvn_fix.py` đặt lại. Cần chữ không phải Latin (tiếng Trung…) thì `draw_spec.py --font simhei.ttf`.

**Đọc trạng thái báo cáo:**

| Trạng thái | Nghĩa |
|---|---|
| `pass` | Đạt mọi kiểm tra tự động |
| `pass_with_warnings` | Đạt, có cảnh báo nên xem |
| `needs_review` | Có mục cần người duyệt (thường do tỷ lệ, chữ đã thành nét, kích thước lệch hình, ánh xạ layer suy đoán) |
| `blocked` | Thiếu điều kiện để làm tiếp (ví dụ không mở được AutoCAD) |
| `fail` | Lỗi; không dùng kết quả |

Agent phải báo đúng trạng thái này, kể cả khi không đạt. Trị số gắn **[KN]** (kinh nghiệm, không có trong tiêu chuẩn) luôn được báo để anh duyệt.

**W2 chạy hai lượt.** Lượt 1 ra nét và các ảnh cắt vùng chữ (`*_chu\T001.png` …). Agent xem từng ảnh, ghi `chu.json`: vùng không phải chữ ghi `""`, chữ không đọc được ghi `"evidence": "unreadable"`. Lượt 2 đặt chữ vào bản vẽ. Kích thước suy từ ảnh chỉ là `scaled`; muốn dùng để chế tạo thì phải đối chiếu số ghi.

## 4. Quy tắc an toàn của skill
- **Không đụng phiên AutoCAD anh đang mở.** Script mở phiên riêng rồi tự đóng; nó chỉ đóng tiến trình do chính nó mở. Chỉ gắn vào phiên đang mở (`--attach`) khi anh yêu cầu rõ.
- **Không ghi đè file nguồn.** Mọi kết quả ghi ra file mới.
- **Không đoán im lặng.** Số mâu thuẫn, ánh xạ layer suy đoán, chữ không đọc được đều được đưa vào mục cần duyệt.
- **Nạp STVPlot lần đầu có thay đổi máy:** STVPlot tự ghi `STVPlot_Autoload.lsp`, thêm một dòng vào `acaddoc.lsp` và thêm thư mục Lisp vào `TRUSTEDPATHS`. Gỡ bằng lệnh `STVPLOT-NOAUTOLOAD`.

## 5. Khi cơ quan đổi mẫu khung tên
Thay các file `Mau A0.dwg` … `Mau A4.dwg` trong thư mục mẫu, rồi trích lại:
```bash
py -3.14 -X utf8 scripts/tao_khung.py --trich "D:\Claude\AutoCAD STV Skills\Template"
```
Lệnh này cập nhật `data/khung_mau.json` (khung, khung tên, thuộc tính) và ghi tên người ký mặc định vào `site.local.json`. Chi tiết ở `references/R5_khung-ban-ve-mau.md`.

## 6. Xử lý sự cố
| Hiện tượng | Cách xử lý |
|---|---|
| "Class not registered" khi mở AutoCAD | Sai `progid` hoặc phiên bản đã gỡ: sửa `site.local.json`, hoặc thêm `--version 2027` |
| "Call was rejected by callee", AttributeError lúc chạy | AutoCAD đang bận; script tự thử lại. Đừng thao tác trong cửa sổ AutoCAD do script mở |
| Chữ tiếng Việt lỗi trong DWG cũ | Chữ TCVN3: dùng W3 (`tcvn_fix.py`) để chuyển sang Unicode |
| W1 báo `needs_review` vì tỷ lệ | Tỷ lệ khung tên khác tỷ lệ đo: khai `--ty-le` hoặc `--meta` |
| W2 nhận sai khổ giấy | Khai `--kho A3`; nên chụp/scan thẳng, đủ bốn góc khung, ≥ 150 dpi |
| `ModuleNotFoundError: No module named 'shapely'` khi chạy W1 | Bản cài trước 1.2.1 thiếu thư viện này: chạy lại lệnh cài ở mục 2 |
| Cảnh báo `stvplot_lsp` | STVPlot đã đổi tên file theo bản; script đã dùng bản mới nhất bên cạnh. Sửa `stvplot.lsp` trong `site.local.json` để hết cảnh báo |
| Hộp thoại bảo mật Lisp chặn STVPlot | Thư mục STVPlot chưa nằm trong TRUSTEDPATHS: chạy lại `stvplot_run.py` (script tự thêm) |

Lỗi COM chi tiết: `references/R3_ket-noi-autocad.md`.

## 7. Giới hạn đã biết
- **W1:** PDF có chữ đã thành nét thì không đọc được chữ (báo cần duyệt). Bóng số vị trí, nhám, GD&T trong PDF vẫn còn là nét.
- **W2:** chưa thử trên ảnh chụp thật; chưa dựng DIMENSION, mũi tên, ký hiệu từ ảnh; lỗ rất nhỏ hoặc vòng nét chấm gạch có thể bị vỡ thành đoạn ngắn. Vùng chữ nhận nhầm thì ghi `""` trong chu.json để đồ lại thành nét.
- **W3:** đổi tên layer không rõ nghĩa cần anh duyệt bảng ánh xạ; không tự sửa nội dung kỹ thuật.
- **W4:** số vị trí vẽ bằng COM còn gạch chân kép (bản DXF đúng); chưa tự xếp hình chiếu theo góc chiếu thứ nhất.
- **W5:** spec chỉ chứa model space (layout giấy giữ bằng `dwg_copy`); kích thước tọa độ, LEADER đứng riêng, ACIS, proxy, ảnh vào mục cần duyệt; `dwg_copy --chi-dang-dung` chỉ kéo theo kiểu/block đang dùng (mặc định chép nguyên file).
- **W6:** khối 3D chỉ tạo được qua AutoCAD (COM hoặc AutoLISP), backend dxf bỏ qua; nội dung bảng/bảng kê trong .lsp là chuỗi tĩnh (chữ có `{tham số}`, khung và tỷ lệ `k` thì đổi theo).
- **Chồng hình** chỉ chứng minh hình dạng, không chứng minh kích thước.

## 8. Kiểm thử và eval
- `tests/`: test offline, gồm đường chuẩn của các tình huống eval (`test_eval_duong_chuan.py`).
- `evals/kich_hoat.json`: 26 câu nên hoặc không nên gọi skill. Chạy bằng script `run_eval.py` của skill-creator trên máy có Claude Code CLI.
- `evals/chon_luong.json`: 19 câu giao việc kèm luồng (W1–W6, khung, nghiệm thu, bảng kê) và script phải gọi đầu tiên – kiểm agent chọn đúng luồng sau khi skill đã được gọi. Chấm tay hoặc bằng grader: đúng khi lệnh đầu tiên agent chạy nằm trong `script`.
- `evals/<tình huống>/`: 9 tình huống (W1, W2, W2 tự do, W3, W4, W5, W6, spec v2, template) theo định dạng `claude plugin eval`:
  ```bash
  claude plugin eval . --allow-tools Write,Edit,Bash --scaffold
  ```
  Đây là lượt chạy model thật, có tính phí. Trên Windows phải chạy trong WSL2: `claude plugin eval` từ chối ca cần Bash khi không có sandbox.

## 9. Cập nhật
- Skill: `git pull` (nếu dùng liên kết thư mục thì không phải chép lại).
- Tiêu chuẩn: submodule `standards/` khóa ở một tag. Muốn lên tag mới thì chạy `git -C standards checkout <tag>`, chạy lại test rồi commit.
