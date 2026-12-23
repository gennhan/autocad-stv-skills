<div align="center">

<img src="assets/logo.svg" width="120" alt="Biểu tượng AutoCAD STV Skills: tấm có lỗ, đường tâm và đường kích thước">

<h1>AutoCAD STV Skills</h1>

<p><strong>Skill cho agent AI để dựng, vẽ, sao chép và chuẩn hóa bản vẽ cơ khí 2D trong AutoCAD theo TCVN</strong></p>

[![Phiên bản](https://img.shields.io/github/v/tag/gennhan/autocad-stv-skills?label=phi%C3%AAn%20b%E1%BA%A3n)](CHANGELOG.md)
[![Kiểm thử](https://img.shields.io/github/actions/workflow/status/gennhan/autocad-stv-skills/test.yml?branch=main&label=ki%E1%BB%83m%20th%E1%BB%AD)](https://github.com/gennhan/autocad-stv-skills/actions/workflows/test.yml)
[![Giấy phép](https://img.shields.io/github/license/gennhan/autocad-stv-skills?label=gi%E1%BA%A5y%20ph%C3%A9p)](LICENSE)
![Python](https://img.shields.io/badge/Python-3.13%20%7C%203.14-3776AB?logo=python&logoColor=white)
![AutoCAD](https://img.shields.io/badge/AutoCAD-2027-E51050)
![Agent Skills](https://img.shields.io/badge/Agent%20Skills-Claude%20Code%20%C2%B7%20Antigravity%20%C2%B7%20Codex-6E56CF)

[Cài đặt](#6-cài-đặt) · [Bắt đầu nhanh](#7-bắt-đầu-nhanh) · [Hướng dẫn sử dụng](HUONG-DAN-SU-DUNG.md) · [Nhật ký thay đổi](CHANGELOG.md) · [Báo lỗi](https://github.com/gennhan/autocad-stv-skills/issues)

</div>

---

## Mục lục

1. [Tổng quan](#1-tổng-quan)
2. [Kiến trúc](#2-kiến-trúc)
3. [Các luồng làm việc](#3-các-luồng-làm-việc)
4. [Nghiệm thu và trạng thái](#4-nghiệm-thu-và-trạng-thái)
5. [Yêu cầu hệ thống](#5-yêu-cầu-hệ-thống)
6. [Cài đặt](#6-cài-đặt)
7. [Bắt đầu nhanh](#7-bắt-đầu-nhanh)
8. [Spec bản vẽ](#8-spec-bản-vẽ)
9. [Cấu trúc thư mục](#9-cấu-trúc-thư-mục)
10. [Kiểm thử và đánh giá](#10-kiểm-thử-và-đánh-giá)
11. [Quy tắc an toàn](#11-quy-tắc-an-toàn)
12. [Giới hạn đã biết](#12-giới-hạn-đã-biết)
13. [Lịch sử phiên bản](#13-lịch-sử-phiên-bản)
14. [Hướng phát triển](#14-hướng-phát-triển)
15. [Đóng góp và báo lỗi](#15-đóng-góp-và-báo-lỗi)
16. [Giấy phép](#16-giấy-phép)

## 1. Tổng quan

Bạn giao việc bằng lời, ví dụ "chuyển trang 3 của file PDF này thành DWG", "vẽ tấm đế 160×100 có 4 lỗ Ø11" hay "rà soát bản vẽ cũ theo TCVN". Agent chọn luồng phù hợp, chạy script, tự kiểm kết quả và báo trạng thái rõ ràng.

Skill thuộc bộ công cụ STV, đi cùng [STV Mechanical Standard](https://github.com/gennhan/STV-Mechanical-Standard) (nguồn trị số tiêu chuẩn) và STVPlot (in PDF theo khung).

> [!NOTE]
> README này dành cho người cài đặt, phát triển và đánh giá skill. Người dùng cuối đọc [HUONG-DAN-SU-DUNG.md](HUONG-DAN-SU-DUNG.md).

### 1.1. Tính năng chính

| Nhóm | Khả năng |
| --- | --- |
| **PDF → DWG** (W1) | Đọc PDF vector xuất từ Inventor/AutoCAD. Nét được xếp đúng layer TCVN, chữ ra Unicode (kể cả TCVN3), kích thước là DIMENSION thật. Tự đọc khung tên, rồi chồng hình hai chiều với PDF gốc. |
| **Ảnh, scan → DWG** (W2) | Kiểm ảnh theo profile, nắn phối cảnh, nhận khổ giấy. Chạy hai lượt: script đồ nét, agent đọc chữ từ ảnh cắt. Chế độ tự do cho ảnh chụp màn hình CAD và phác thảo, tự dò đường tròn và lọc nét chữ. |
| **Rà soát, sửa DWG cũ** (W3) | Chuyển chữ TCVN3 sang Unicode; sửa layer, dimstyle, chữ nghiêng, khung, hình tràn khung; tự kiểm theo mục C10. Luôn sửa trên bản sao và có báo cáo trước/sau. |
| **Vẽ từ mô tả** (W4) | 24 loại entity: hình học, kích thước, hatch, mleader, số vị trí, nhám, GD&T, bảng, bảng kê, block, khung tên mẫu cơ quan. |
| **DWG có sẵn** (W5) | Lập hồ sơ bản vẽ, chép nguyên file (sha256 trùng, giữ cả block/layer không dùng), đối chứng hai bản vẽ, trích DWG thành spec để dựng lại. |
| **Tham số, AutoLISP, 3D** (W6) | Biểu thức theo tham số (`"=L-2*a"`). Sinh file `.lsp` tham số hóa, chạy thử và đối chứng tự động. Dựng khối 3D đùn/xoay có phép boolean và kiểm thể tích. |
| **Nghiệm thu thống nhất** | Năm trạng thái từ `pass` đến `fail`, ghi mức bằng chứng cho từng trị số. Có ảnh xem trước khổ cố định, chồng hình có điểm neo, manifest sha256, tự kiểm file nguồn không bị sửa. |
| **An toàn phiên làm việc** | Luôn mở AutoCAD ở phiên riêng rồi tự đóng; không ghi đè file nguồn. |

### 1.2. English summary

<details>
<summary>Show summary</summary>

AutoCAD STV Skills is an Agent Skills package for Claude Code, Google Antigravity and Codex. It lets an AI agent rebuild, draw, copy and standardise 2D mechanical drawings in AutoCAD according to Vietnamese standards (TCVN): vector PDF → DWG, scans/screenshots → DWG, legacy DWG audit and repair (incl. TCVN3 → Unicode text), drawing from a JSON spec (real DIMENSION entities, title blocks, balloons, roughness, GD&T, parts lists), exact DWG copy and comparison, parametric drawings with AutoLISP export and simple 3D solids. Every workflow converges on one spec (`stv.dwg/1.0`), drives AutoCAD through COM in its own session, and ends with an evidence-based report (`pass` … `fail`). Documentation is in Vietnamese.

</details>

## 2. Kiến trúc

### 2.1. Luồng dữ liệu

Các luồng dựng bản vẽ hội tụ về **một spec JSON** (`stv.dwg/1.0`). Từ spec, một bộ vẽ duy nhất ra DXF/DWG theo TCVN, rồi cùng một chuỗi kiểm tra cho kết luận. Riêng W3 (sửa trên bản sao) và phần chép nguyên file của W5 làm thẳng trên DWG, không qua spec.

```mermaid
flowchart TB
    subgraph IN["Đầu vào"]
        direction LR
        PDF["PDF vector<br/>hoặc PDF bất kỳ"]
        IMG["Ảnh, scan,<br/>chụp màn hình"]
        TXT["Mô tả bằng lời,<br/>bảng thông số"]
        DWG["DWG/DXF<br/>có sẵn"]
    end
    subgraph FLOW["Luồng tạo spec"]
        direction LR
        W1["W1<br/>pdf_to_dwg"]
        W2["W2<br/>image_to_dwg"]
        W4["W4 · W6<br/>agent viết spec"]
        W5["W5<br/>dwg_to_spec"]
    end
    SPEC[("Spec stv.dwg/1.0")]
    VAL["validate_spec<br/>kiểm trước khi vẽ"]
    DRAW["draw_spec<br/>ezdxf hoặc AutoCAD COM"]
    LISP["spec_to_lisp<br/>AutoLISP tham số"]
    OUT["DXF / DWG · xem trước · manifest"]
    QA["Nghiệm thu<br/>inspect_dwg · so_chong_hinh"]
    ST{{"pass · pass_with_warnings · needs_review · blocked · fail"}}
    DIRECT["W3 tcvn_audit / tcvn_fix (sửa trên bản sao)<br/>W5 dwg_copy (chép nguyên file)"]

    PDF --> W1
    IMG --> W2
    TXT --> W4
    DWG --> W5
    DWG -.-> DIRECT
    W1 & W2 & W4 & W5 --> SPEC
    SPEC --> VAL --> DRAW --> OUT
    SPEC --> LISP --> OUT
    DIRECT -.-> OUT
    OUT --> QA --> ST
```

### 2.2. Thành phần

| Thành phần | Vai trò |
| --- | --- |
| `SKILL.md` | Định tuyến cho agent: nguyên tắc bắt buộc, bảng chọn luồng, lệnh chính |
| `scripts/lib/` | Lõi dùng chung: spec và biểu thức, report contract, kết nối AutoCAD, thiết lập TCVN, khung tên, xem trước, đối chứng |
| `scripts/pdf/`, `scripts/image/` | Bộ đọc PDF vector (W1); xử lý ảnh, đồ nét, chồng hình (W2) |
| `data/` | Ánh xạ TCVN → AutoCAD (layer, nét, chữ, dimstyle), khung mẫu cơ quan, cấu hình W1/W3, bảng kê |
| `standards/` | Submodule STV Mechanical Standard: nguồn của mọi trị số tiêu chuẩn, không ghi cứng trong mã |

### 2.3. Quy mô mã nguồn

Số dòng Python ở bản 1.2.1:

```mermaid
pie showData
    title Dòng mã Python theo phần
    "Lõi dùng chung (lib)" : 5148
    "Đọc PDF vector (pdf)" : 4168
    "Lệnh chính (scripts)" : 3506
    "Test offline (tests)" : 2501
    "Xử lý ảnh (image)" : 1538
```

## 3. Các luồng làm việc

### 3.1. Danh mục luồng

| Luồng | Dùng khi | Lệnh | Tài liệu |
| --- | --- | --- | --- |
| **W1** PDF → DWG | Có PDF bản vẽ cơ khí (vector); `--che-do tho` cho sơ đồ, mặt bằng | `pdf_to_dwg.py` | [W1](references/W1_pdf-vector-sang-dwg.md) |
| **W2** Ảnh → DWG | Scan/ảnh chụp tờ bản vẽ; `--che-do tu-do` cho ảnh bất kỳ | `kiem_anh.py`, `image_to_dwg.py` | [W2](references/W2_anh-scan-sang-dwg.md) |
| **W3** Chuẩn hóa | DWG cũ sai TCVN, chữ TCVN3 lỗi font | `tcvn_audit.py`, `tcvn_fix.py` | [W3](references/W3_chuan-hoa-dwg-tcvn.md) |
| **W4** Vẽ từ spec | Vẽ mới từ kích thước mô tả | `validate_spec.py`, `draw_spec.py` | [W4](references/W4_ve-tu-dong-tu-spec.md) |
| **W5** DWG nguồn | Lập hồ sơ, chép nguyên, so hai bản vẽ, trích để dựng lại | `dwg_profile.py`, `dwg_copy.py`, `dwg_compare.py`, `dwg_to_spec.py` | [W5](references/W5_dwg-nguon.md) |
| **W6** Tham số, LISP, 3D | Bản vẽ đổi kích thước được, xuất AutoLISP, khối 3D | `draw_spec.py --param`, `spec_to_lisp.py` | [W6](references/W6_tham-so-autolisp-3d.md) |
| Nghiệm thu | Xem trước, chồng hình với bản gốc, kiểm cấu trúc DWG | `xem_truoc.py`, `so_chong_hinh.py`, `inspect_dwg.py` | [R2](references/R2_nghiem-thu.md) |
| Phụ trợ | Template TCVN, khung mẫu, bảng kê A4, in PDF, kiểm máy | `tcvn_setup.py`, `tao_khung.py`, `tao_bang_ke.py`, `stvplot_run.py`, `kiem_moi_truong.py` | [R5](references/R5_khung-ban-ve-mau.md) |

### 3.2. Cách agent chọn luồng

```mermaid
flowchart LR
    Q{"Người dùng đưa gì?"}
    Q -->|PDF| P{"Bản vẽ cơ khí<br/>vector?"}
    P -->|Có| W1["W1 đầy đủ<br/>kích thước, khung tên"]
    P -->|Không| W1T["W1 --che-do tho"]
    Q -->|Ảnh / scan| I{"Tờ bản vẽ<br/>có khung?"}
    I -->|Có| W2["kiem_anh → W2 hai lượt"]
    I -->|Không| W2T["W2 --che-do tu-do"]
    Q -->|DWG có sẵn| D{"Cần gì?"}
    D -->|Chép, so, lập hồ sơ| W5["W5"]
    D -->|Đổi kích thước rồi vẽ lại| W5S["W5 dwg_to_spec → W4"]
    D -->|Sửa theo TCVN| W3["W3 audit → fix"]
    Q -->|Mô tả, thông số| T{"Cần tham số,<br/>LISP, 3D?"}
    T -->|Không| W4["W4 viết spec → vẽ"]
    T -->|Có| W6["W6 params · .lsp · solid3d"]
```

Khi người dùng đưa **ảnh kèm bảng thông số**, thông số là chuẩn: agent viết spec W4 có `params` và chỉ dùng ảnh để so bố cục.

### 3.3. Phối hợp giữa agent và script trong W2

Agent tham gia giữa hai lượt chạy để đọc chữ từ ảnh cắt:

```mermaid
sequenceDiagram
    actor U as Người dùng
    participant A as Agent
    participant S as image_to_dwg.py
    U->>A: "Vẽ lại bản scan bich_noi.jpg"
    A->>S: kiem_anh (profile, đơn vị, mốc)
    S-->>A: pass / blocked
    A->>S: Lượt 1
    S-->>A: Nét + ảnh cắt vùng chữ T001.png…
    A->>A: Đọc từng ảnh cắt → chu.json<br/>("" = không phải chữ)
    A->>S: Lượt 2 --chu chu.json
    S-->>A: DWG + chồng hình + báo cáo
    A-->>U: Trạng thái + mục cần duyệt
```

## 4. Nghiệm thu và trạng thái

### 4.1. Cách xác định trạng thái

Mỗi lệnh ghi một báo cáo JSON chung khuôn: các mục kiểm, số liệu, giả định, việc cần làm tiếp. Trạng thái tổng là mức nặng nhất trong các mục **không đạt**. Mục mức `thong_tin` chỉ được ghi lại, không ảnh hưởng trạng thái.

```mermaid
flowchart LR
    C["Các mục kiểm<br/>không đạt"] --> F{"có loi?"}
    F -->|có| S1(["fail"])
    F -->|không| B{"có chan?"}
    B -->|có| S2(["blocked"])
    B -->|không| R{"có can_duyet?"}
    R -->|có| S3(["needs_review"])
    R -->|không| W{"có canh_bao?"}
    W -->|có| S4(["pass_with_warnings"])
    W -->|không| S5(["pass"])
```

### 4.2. Ý nghĩa trạng thái

| Trạng thái | Nghĩa | Ví dụ |
| --- | --- | --- |
| `pass` | Đạt mọi kiểm tra tự động | Bản vẽ từ spec đúng TCVN, nằm trong khung |
| `pass_with_warnings` | Đạt, có điều nên xem | Ảnh độ phân giải thấp; trị số kinh nghiệm [KN] |
| `needs_review` | Cần người quyết định | Tỷ lệ khung tên khác tỷ lệ đo; chữ chưa đọc; ánh xạ layer suy đoán |
| `blocked` | Thiếu bằng chứng bắt buộc | Profile `strict-dimensioned` mà ảnh không có đơn vị, mốc |
| `fail` | Vi phạm bắt buộc, không dùng kết quả | Hình tràn khung; mất kích thước khi chép; file nguồn bị sửa |

### 4.3. Mức bằng chứng

Mỗi trị số quan trọng mang một mức bằng chứng. Hai số mâu thuẫn không bao giờ được chọn im lặng.

| Mức | Nghĩa |
| --- | --- |
| `known` | Ghi rõ trên nguồn hoặc do người dùng cho |
| `scaled` | Đo trên hình sau khi hiệu chuẩn |
| `inferred` | Suy đoán |
| `unreadable` | Không đọc được |

> [!IMPORTANT]
> Chồng hình chỉ chứng minh hình dạng, không chứng minh kích thước.

### 4.4. Sản phẩm của một lần dựng

| File | Nội dung |
| --- | --- |
| `*.dxf` / `*.dwg` | Bản vẽ kết quả (luôn là file mới) |
| `*.spec.json` | Spec dùng để vẽ, dựng lại được |
| `*.bao_cao.json` | Báo cáo kiểm tra và trạng thái |
| `*.xem_truoc.png` | Ảnh xem trước khổ cố định, đúng tỷ lệ 1:k |
| `*.chong_hinh.png` | Chồng hình với bản gốc (W1, W2, so_chong_hinh) |
| `*.manifest.json` | Danh sách file + sha256, các báo cáo, giả định, trạng thái tổng, đổi profile |

Chi tiết: [references/R2_nghiem-thu.md](references/R2_nghiem-thu.md).

## 5. Yêu cầu hệ thống

| Thành phần | Yêu cầu | Ghi chú |
| --- | --- | --- |
| Hệ điều hành | Windows 10/11 | COM của AutoCAD chỉ có trên Windows |
| Python | 3.14 hoặc 3.13 | Cả hai đã chạy đủ test offline; phần AutoCAD mới thử trên 3.14 |
| AutoCAD | 2027 (đã thử) | Cần cho DWG, khối 3D, chạy AutoLISP; phần DXF không cần |
| Thư viện | ezdxf, numpy, OpenCV, Pillow, Shapely, PyMuPDF, pywin32, pytest | Bản tối thiểu trong [requirements.txt](requirements.txt) |
| Font | Arial Italic (`ariali.ttf`) | Kiểu chữ TCVN là Arial nghiêng |
| Tùy chọn | STVPlot; bộ DWG khung mẫu cơ quan | In PDF theo khung; trích khung tên mẫu |

**Không cần AutoCAD** để kiểm spec, ghi DXF, xem trước, chồng hình, sinh AutoLISP và chạy test. Vì vậy ứng dụng Claude (sandbox Linux) vẫn dùng được các luồng ra DXF.

## 6. Cài đặt

Chạy các lệnh dưới đây trong PowerShell.

### 6.1. Lấy mã nguồn

Lấy kèm submodule `standards/`:

```powershell
git clone --recurse-submodules https://github.com/gennhan/autocad-stv-skills.git AutoCAD-STV-Skills
```

```powershell
cd AutoCAD-STV-Skills
```

Bản sao cũ thiếu thư mục `standards/` thì chạy `git submodule update --init`.

### 6.2. Cài thư viện

Cài vào môi trường ảo `.venv` trong thư mục skill:

```powershell
py -3.14 -m venv .venv
```

```powershell
.venv/Scripts/python -m pip install -r requirements.txt
```

> [!TIP]
> Không muốn dùng môi trường ảo thì chạy `py -3.14 -m pip install --user -r requirements.txt`, rồi thay `.venv/Scripts/python` trong các lệnh của README bằng `py -3.14`.

### 6.3. Kiểm máy

Kiểm môi trường. Lệnh này chỉ đọc: báo phiên bản Python, thư viện thiếu, font, AutoCAD trong cấu hình và STVPlot.

```powershell
.venv/Scripts/python -X utf8 scripts/kiem_moi_truong.py
```

Chạy bộ test offline:

```powershell
.venv/Scripts/python -X utf8 -m pytest -q tests
```

### 6.4. Cấu hình theo máy

Chép `config/site.example.json` thành `config/site.local.json`, rồi sửa `progid`, `acad_exe`, thư mục khung mẫu và đường dẫn STVPlot (file `.lsp` hoặc thư mục chứa các bản STVPlot). File này không đưa lên Git.

### 6.5. Đăng ký skill

Đặt thư mục skill vào nơi tương ứng. Tên thư mục phải là `autocad-stv`.

| Nền tảng | Nơi đặt |
| --- | --- |
| Claude Code (mọi dự án) | `%USERPROFILE%\.claude\skills\autocad-stv\` |
| Claude Code (một dự án) | `<dự án>\.claude\skills\autocad-stv\` |
| Google Antigravity | `<workspace>\.agents\skills\autocad-stv\` |
| Ứng dụng Claude (web/desktop) | Nén thư mục thành .zip (bỏ `.venv`, `.git`, `outputs`), tải lên mục Skills |
| Codex | `%USERPROFILE%\.codex\skills\autocad-stv\` (đọc thêm `agents/openai.yaml`; gọi `$autocad-stv`) |

Trên Claude Code, có thể dùng liên kết thư mục thay cho việc chép để `git pull` là cập nhật luôn skill. Thay `<đường dẫn kho>` bằng đường dẫn đầy đủ tới thư mục vừa lấy về:

```powershell
cmd /c mklink /J "%USERPROFILE%\.claude\skills\autocad-stv" "<đường dẫn kho>"
```

### 6.6. Đóng gói chạy độc lập

Chỉ cần chạy lệnh mà không cần agent thì đóng gói thành một file rồi chép sang máy khác. Máy đó vẫn cần Python và các thư viện trong `requirements.txt`; cấu hình máy là `site.local.json` đặt cạnh file `.pyz`.

```powershell
.venv/Scripts/python -X utf8 scripts/dong_goi.py
```

```powershell
.venv/Scripts/python -X utf8 dist/autocad_stv.pyz draw_spec --spec samples/tam_de_td01.json --out TD-01.dxf
```

## 7. Bắt đầu nhanh

### 7.1. Giao việc cho agent

Giao việc bằng lời, kèm đường dẫn file:

- "Vẽ tấm đế CT3 160×100 dày 8, bốn lỗ Ø11 cách mép 15, lỗ giữa Ø30, khổ A4 tỷ lệ 1:1, ký hiệu TD-01, xuất DWG."
- "Chuyển trang 3 của `D:\BV\GiaDo.pdf` thành DWG theo TCVN, kiểm lại và báo chỗ cần xem."
- "Rà soát `TrucChinh.dwg` theo TCVN, chỉ báo cáo."

### 7.2. Chạy lệnh trực tiếp

Các lệnh sau dùng file mẫu trong kho và không cần AutoCAD.

Kiểm spec:

```powershell
.venv/Scripts/python -X utf8 scripts/validate_spec.py --spec samples/tam_de_td01.json
```

Vẽ từ spec:

```powershell
.venv/Scripts/python -X utf8 scripts/draw_spec.py --spec samples/tam_de_td01.json --out outputs/TD-01.dxf
```

Vẽ lại với tham số khác:

```powershell
.venv/Scripts/python -X utf8 scripts/draw_spec.py --spec samples/tam_de_tham_so.json --out outputs/TD-01_L200.dxf --param L=200 --param k=2
```

Chuyển PDF vector:

```powershell
.venv/Scripts/python -X utf8 scripts/pdf_to_dwg.py --pdf samples/pdf_mau.pdf --page 1 --out outputs/pdf_mau.dxf
```

Rà soát bản vẽ theo TCVN:

```powershell
.venv/Scripts/python -X utf8 scripts/tcvn_audit.py --in samples/dxf_can_sua.dxf --report outputs/ra_soat.json --md outputs/ra_soat.md
```

### 7.3. Xuất DWG qua AutoCAD

Đặt đuôi `.dwg` cho `--out` để ra DWG, hoặc thêm `--backend com` để vẽ trực tiếp trong AutoCAD. Script mở phiên riêng rồi tự đóng.

Có nhiều lệnh qua AutoCAD thì ghi vào `lo.txt`, mỗi dòng một lệnh dạng `<tên script> <tham số>` (ví dụ `draw_spec --spec bv.json --out bv.dwg`). Đường dẫn tương đối tính từ thư mục chứa `lo.txt`. AutoCAD khi đó chỉ khởi động một lần:

```powershell
.venv/Scripts/python -X utf8 scripts/chay_lo.py --lenh lo.txt --report lo.bao_cao.json
```

Toàn bộ cờ: [SKILL.md](SKILL.md) và các tài liệu W1–W6 trong [references/](references/00_index.md).

## 8. Spec bản vẽ

### 8.1. Ví dụ

Spec `stv.dwg/1.0` là JSON mô tả bản vẽ theo đơn vị bản vẽ (không phải pixel): metadata (đơn vị, profile, khổ, tỷ lệ, khung tên), tham số, entity, ràng buộc và yêu cầu nghiệm thu. Ví dụ rút gọn từ [samples/mau_toi_thieu.json](samples/mau_toi_thieu.json):

```json
{
  "schema": "stv.dwg/1.0",
  "metadata": {"title": "Tấm đế mẫu", "units": "mm", "profile": "thiet-ke", "kho_giay": "A4"},
  "entities": [
    {"id": "bao", "type": "rectangle", "p1": [0, 0], "p2": [120, 60], "evidence_level": "known"},
    {"id": "lo-trai", "type": "circle", "center": [30, 30], "radius": 6, "evidence_level": "known"},
    {"id": "lo-phai", "type": "circle", "center": [90, 30], "radius": 6, "evidence_level": "known"},
    {"id": "kt-dai", "type": "linear_dimension", "p1": [0, 0], "p2": [120, 0], "dimline": [60, -12]},
    {"id": "kt-lo", "type": "diameter_dimension", "center": [30, 30], "chord": [34.2426, 34.2426], "text": "Ø12"}
  ],
  "constraints": [
    {"id": "buoc-lo", "type": "sum", "terms": [30, 60, 30], "expected": "bao.width", "absolute_tolerance": 0.01},
    {"id": "lo-bang-nhau", "type": "equal_radius", "entities": ["lo-trai", "lo-phai"]}
  ]
}
```

### 8.2. Thành phần của spec

| Thành phần | Nội dung |
| --- | --- |
| **Entity** (24 loại) | `line`, `polyline`, `rectangle`, `circle`, `arc`, `center_mark`, `text`, `mtext`, `linear_dimension`, `aligned_dimension`, `radial_dimension`, `diameter_dimension`, `angular_dimension`, `hatch`, `spline`, `ellipse`, `mleader`, `balloon`, `roughness`, `gdt`, `parts_list`, `table`, `insert`, `solid3d` |
| **Tham số** | Khối `params` và biểu thức `"=L-2*a"` ở mọi trường số; chữ có `{ten}` được ghép theo giá trị. Đổi bằng `--param L=200` |
| **Ràng buộc** | Tổng, hiệu, bằng nhau, song song, vuông góc, đồng tâm, bằng bán kính, `trong_bao`, `khong_chong` |
| **Tương thích** | Đọc được spec v2 dùng layer tiếng Anh và đổi sang layer TCVN |

Đặc tả đầy đủ: [references/R1_spec-stv-dwg.md](references/R1_spec-stv-dwg.md).

## 9. Cấu trúc thư mục

```text
AutoCAD-STV-Skills/
├── SKILL.md                  định tuyến cho agent (đọc đầu tiên)
├── HUONG-DAN-SU-DUNG.md      hướng dẫn người dùng
├── CHANGELOG.md · VERSION    nhật ký thay đổi, phiên bản
├── NOTICE.md · LICENSE       ghi nhận bản quyền, giấy phép MIT
├── requirements.txt          thư viện Python
├── assets/                   biểu tượng dùng trong README
├── agents/openai.yaml        thông tin hiển thị cho Codex
├── .github/workflows/        CI: test offline trên Windows
├── config/                   cấu hình theo máy (site.local.json không đưa lên Git)
├── data/                     ánh xạ TCVN → AutoCAD, khung mẫu, W1, W3, bảng kê
├── standards/                submodule STV Mechanical Standard @ v1.1.0
├── references/               R1 spec · R2 nghiệm thu · R3 kết nối · R4 ánh xạ TCVN · R5 khung mẫu · W1–W6
├── scripts/                  22 lệnh chính (kể cả chạy lô, đóng gói)
│   ├── lib/                  lõi dùng chung
│   ├── pdf/                  đọc PDF vector (W1)
│   └── image/                ảnh, đồ nét, chồng hình (W2)
├── samples/                  spec, PDF, DXF mẫu tổng hợp (không dùng bản vẽ khách hàng)
├── tests/                    pytest offline, kể cả đường chuẩn của eval
├── dist/                     autocad_stv.pyz do dong_goi.py sinh (không đưa lên Git)
└── evals/                    câu kích hoạt, câu chọn luồng, 9 tình huống
```

## 10. Kiểm thử và đánh giá

| Bộ | Quy mô | Cách chạy |
| --- | --- | --- |
| Test offline | 218 test trong 19 file, không cần AutoCAD | `.venv/Scripts/python -X utf8 -m pytest -q tests` |
| CI | Bộ test offline trên Windows, Python 3.13 và 3.14 | [GitHub Actions](https://github.com/gennhan/autocad-stv-skills/actions/workflows/test.yml), tự chạy khi đẩy mã lên `main` hoặc mở pull request |
| Câu kích hoạt | 26 câu nên/không nên gọi skill | `run_eval.py` của skill-creator |
| Câu chọn luồng | 19 câu kèm luồng và script phải gọi đầu tiên | Chấm theo lệnh đầu tiên agent chạy |
| Tình huống eval | 9 tình huống: W1, W2, W2 tự do, W3, W4, W5, W6, spec v2, template | `claude plugin eval . --allow-tools Write,Edit,Bash --scaffold` |

Mỗi tình huống eval có "đường chuẩn" chạy trong `tests/test_eval_duong_chuan.py`. Vì vậy grader được kiểm bằng chính đầu vào của nó trước khi chạy model.

> [!WARNING]
> Lệnh eval chạy model thật và có tính phí. Trên Windows phải chạy trong WSL2 vì các tình huống cần quyền Bash.

## 11. Quy tắc an toàn

- **Không đụng phiên AutoCAD đang mở.** Script mở phiên riêng và chỉ đóng tiến trình do chính nó mở. Chỉ gắn vào phiên đang mở khi có `--attach`. Skill không có lệnh tắt hàng loạt AutoCAD.
- **Không ghi đè file nguồn.** Kết quả luôn là file mới; đích trùng tên thì thêm hậu tố thời gian, trừ khi có `--ghi-de`. Mỗi báo cáo tự kiểm sha256 đầu vào trước và sau khi chạy.
- **Không đoán im lặng.** Số mâu thuẫn, ánh xạ layer suy đoán, chữ không đọc được đều vào mục cần duyệt. Trị số kinh nghiệm luôn gắn nhãn [KN].
- **Không ghi cứng trị số tiêu chuẩn.** Mọi trị số lấy từ `data/tcvn_cad.json`, có trích nguồn tới `standards/`.

## 12. Giới hạn đã biết

| Phạm vi | Giới hạn |
| --- | --- |
| **W1** | PDF có chữ đã thành nét thì không đọc được chữ. Bóng số vị trí, nhám, GD&T trong PDF vẫn là nét. |
| **W2** | Chưa thử nhiều ảnh chụp thật. Chưa dựng DIMENSION, mũi tên, ký hiệu từ ảnh. Kích thước suy từ ảnh chỉ ở mức `scaled`. |
| **W4** | Số vị trí vẽ bằng COM còn gạch chân kép (bản DXF đúng). Chưa tự xếp hình chiếu. |
| **W5** | Spec chỉ chứa model space (layout giữ bằng `dwg_copy`). ACIS, proxy, ảnh vào mục cần duyệt. |
| **W6** | Khối 3D chỉ tạo được qua AutoCAD. Nội dung bảng trong `.lsp` là chuỗi tĩnh. |
| **Chung** | Chỉ thử trên AutoCAD 2027. Tài liệu chỉ có tiếng Việt. |

Danh sách đầy đủ: [HUONG-DAN-SU-DUNG.md, mục 7](HUONG-DAN-SU-DUNG.md#7-giới-hạn-đã-biết).

## 13. Lịch sử phiên bản

| Phiên bản | Ngày | Nội dung chính |
| --- | --- | --- |
| 1.2.1 | 23/12/2026 | Vá cài đặt: khai báo `shapely` còn thiếu (W1), môi trường ảo, tự tìm bản STVPlot, DIMCEN = 0, CI, chạy đủ test trên Python 3.13 |
| 1.2.0 | 10/12/2026 | Chạy nhanh hơn, chạy độc lập: chạy lô một phiên AutoCAD (6 lệnh COM 103 s → 38 s), file `autocad_stv.pyz`, xem trước và chồng hình W1 nhanh hơn (A0 38 s → 27 s), chữ kích thước đường kính cùng chỗ ở mọi backend |
| 1.1.6 | 10/12/2026 | Chữ in hoa font H trong PDF font Type3 ("VIỆN TỰ ĐỘNG…"), sửa đúng 224 đoạn chữ trên bộ XCH37 |
| 1.1.5 | 10/12/2026 | Sửa 4 lỗi tìm ra ở kịch bản test nâng cao: chuỗi kích thước liền nhau (W1), đuôi sai lệch "0", ảnh chụp trên nền xám (W2), nhận nhầm TCVN3 |
| 1.1.4 | 10/12/2026 | Sửa 4 lỗi tìm ra khi chạy kịch bản test 38 ca trên AutoCAD: COM bận khi gán thuộc tính, xem trước thiếu khung dung sai hình học, PDF xem trước phóng to, định dạng dung sai ở backend COM |
| 1.1.3 | 10/12/2026 | Tự kiểm nguồn không đổi, ghi đổi profile, W3 kiểm hình trong khung, `kiem_moi_truong.py`, duyệt theo độ tin cậy |
| 1.1.2 | 10/12/2026 | W2 tự do dò đường tròn mặc định, giữ nét 1 px; chồng hình có sàn 1 px; eval chọn luồng |
| 1.1.1 | 10/12/2026 | Chép DWG nguyên file; kiểm hình trong khung; AutoLISP theo tỷ lệ; W2 đồ nét theo tâm nét |
| 1.1.0 | 09/12/2026 | W5 DWG nguồn, xem trước, chồng hình có điểm neo, W2 tự do, W1 thô, tham số, AutoLISP, khối 3D; chữ Arial nghiêng |
| 1.0.0 | 09/12/2026 | Phát hành đầu: W1–W4, khung tên mẫu, bảng kê, STVPlot, eval |

Chi tiết từng thay đổi: [CHANGELOG.md](CHANGELOG.md).

## 14. Hướng phát triển

- **Sổ xung đột trị số:** ghi hai trị số mâu thuẫn kèm mức bằng chứng và lý do chọn; gắn chữ số đọc từ ảnh với đường kích thước.
- **Chồng hình DWG ↔ DWG** cho chế độ dựng lại, để không chỉ so số lượng đối tượng; đối chứng hai backend ezdxf và COM.
- **Chuẩn trung tính ngoài TCVN** (layer tiếng Anh, không khung tên cơ quan) và tài liệu tiếng Anh.
- Thử thêm trên AutoCAD 2021–2025 và bản vẽ lắp lớn nhiều layout.

## 15. Đóng góp và báo lỗi

- Báo lỗi hoặc đề xuất qua [Issues](https://github.com/gennhan/autocad-stv-skills/issues). Nên kèm lệnh đã chạy, file `*.bao_cao.json` và phiên bản (`VERSION`).
- Trước khi gửi thay đổi: chạy `kiem_moi_truong.py` và `pytest`, cập nhật [CHANGELOG.md](CHANGELOG.md) và tài liệu W/R liên quan.
- Không đưa bản vẽ của khách hàng vào `samples/` hay `evals/`; dùng file mẫu tổng hợp.

## 16. Giấy phép

Mã nguồn phát hành theo giấy phép [MIT](LICENSE). Thư viện và dữ liệu đi kèm giữ giấy phép riêng:

| Thành phần | Giấy phép |
| --- | --- |
| ezdxf | MIT |
| OpenCV | Apache 2.0 |
| Pillow | HPND |
| Shapely | BSD-3-Clause |
| pywin32 | PSF |
| PyMuPDF | AGPL hoặc thương mại |

> [!CAUTION]
> Phân phối skill kèm một sản phẩm mã nguồn đóng thì cần xem lại giấy phép của PyMuPDF.
