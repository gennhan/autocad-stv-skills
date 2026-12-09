# R5 – Khung bản vẽ và khung tên mẫu cơ quan

Mã: `scripts/lib/khung.py`, `scripts/tao_khung.py`. Dữ liệu: `data/khung_mau.json`. Nguồn: các DWG mẫu của người dùng (`Mau A0.dwg` … `Mau A4.dwg`).

Theo standards C01, bản vẽ của cơ quan dùng mẫu của cơ quan; mẫu cơ quan khác TCVN thì theo mẫu cơ quan. Mẫu hiện tại đúng TCVN 3821-83 về khổ, lề (trái 20 mm, các lề còn lại 5 mm) và chiều ngang khung tên (7|10|23|15|10 | 60 | 60). Có hai điểm riêng của cơ quan:
- ô ký hiệu cao 10 mm (TCVN quy định 15 mm);
- khung tên bảng kê 185×40.

## Thành phần
| Block | Nội dung | Gốc block |
|---|---|---|
| `STV_KHUNG_A0` … `STV_KHUNG_A4` | Nét xén tờ (layer `Phu tro`, không in) và nét khung (layer `Khung ten`). A0–A3 nằm ngang, A4 đứng | góc dưới-phải tờ giấy |
| `STV_KHUNG_TEN` (TK) | Khung tên bản vẽ 185×55: nét và nhãn lấy từ block `Khung ten 1` của mẫu, có 30 thuộc tính | góc dưới-phải khung tên |
| `STV_KHUNG_TEN_BK` (BK) | Khung tên bảng kê / tài liệu chữ 185×40, lấy từ block `Khung ten BK`, có 20 thuộc tính | góc dưới-phải khung tên |

Khung và khung tên là **hai block riêng**, cùng chèn theo tỷ lệ k của bản vẽ (model = tờ × k). Thiết kế này để dùng được với STVPlot:
- STVPlot nhận khung theo tên block và tự chọn khổ giấy theo tỷ lệ chèn;
- STVPlot đặt tên file hoặc bookmark theo thuộc tính của block khung tên.

## Thuộc tính khung tên TK
| Tag | Ô (TCVN 3821) | Vị trí trong khung tên (mm, gốc dưới-trái) |
|---|---|---|
| `SAN_PHAM` | 20 – tên sản phẩm / đơn vị lắp | 65–185 × 45–55 |
| `KY_HIEU` | 2 – ký hiệu tài liệu | 125–185 × 35–45 |
| `TEN` | 1 – tên gọi | 65–125 × 15–45 |
| `VAT_LIEU` | 3 – vật liệu | 65–125 × 0–15 |
| `LITERA_1..3` | 4 – dấu | 125–145 × 15–30 |
| `KHOI_LUONG`, `TY_LE` | 5, 6 | 145–165, 165–185 × 15–30 |
| `TO`, `SO_TO` | 7, 8 | sau nhãn "Tờ:", "Số tờ:" |
| `CO_QUAN` | 9 – cơ quan | 125–185 × 0–10 |
| `CHUC_DANH_i`, `HO_TEN_i`, `NGAY_i` (i = 1..6, từ trên xuống) | 10, 11, 13 | hàng 5 mm, 0–30 |

Khung BK có `KY_HIEU`, `TEN`, `TO`, `SO_TO`, `CO_QUAN` và 5 hàng ký. Bảng ô đầy đủ ở `data/khung_mau.json`.

**Giá trị mặc định** (khi vẽ mới):
- Chức danh và tên cơ quan lấy từ mẫu.
- Họ tên và ngày lấy từ `config/site.local.json` → `khung_ten_mac_dinh`, file này không đưa lên git.
- `co_quan.ten_hien_thi_khung_ten` trong config, nếu có, sẽ thay tên cơ quan.

Khi **dựng lại tài liệu có sẵn** (W1), spec mang `"mac_dinh": false`. Lúc đó chỉ điền đúng những gì đọc được, ô thiếu để trống. Người ký được đặt đúng hàng như bản gốc, căn theo cao độ dòng chữ.

**Co chữ cho vừa ô.** Hệ số rộng chữ của từng thuộc tính được tính theo metric của font thật (`lib/chu.py`), chừa 1 mm mỗi bên, không vượt `rong_chu` của ô. Họ tên dùng 0,85, cơ quan và ngày dùng 0,75.

## Dùng ở đâu
| Nơi | Cách dùng |
|---|---|
| Spec (W4) | `metadata.khung`: `true` (theo `kho_giay`) hoặc `{"kho": "A3", "mau": "TK", "goc": [x, y], "thuoc_tinh": {...}, "mac_dinh": true}`. `goc` là góc dưới-trái tờ trong model. Giá trị lấy từ `metadata.title_block` (`ten`, `ky_hieu`, `vat_lieu`, `ty_le`, `chu_ky`…), rồi `thuoc_tinh` ghi đè. Tỷ lệ chèn = `drawing_scale`. Mẫu: `samples/mau_co_khung.json` |
| Template | `tcvn_setup.py --out STV_A3.dwt --kho-giay A3 --khung [--mau BK] [--ty-le 1:5] --com` (DXF thì bỏ `--com`) |
| W1 | `pdf_to_dwg.py … --khung mau`: thay nét khung và khung tên của PDF bằng block mẫu, điền từ khung tên đọc được. Chỉ thay khi tờ là khổ chuẩn, lề lệch mẫu ≤ 1,5 mm, và khung tên PDF là 185×55 hoặc 185×40 (sai số 2 mm). Không thỏa thì giữ nét PDF và cảnh báo. Trang in thu nhỏ thì ô Tỷ lệ ghi theo tỷ lệ đo |

## Cập nhật khi cơ quan đổi mẫu
```
py -3.14 -X utf8 scripts/tao_khung.py --trich "D:\Claude\AutoCAD STV Skills\Template"
```
Lệnh làm các việc sau:
- Đọc **bản sao** các file mẫu trong một phiên AutoCAD riêng.
- Ghi phần `nguon` của `data/khung_mau.json`: kích thước và lề đo được, sha256 từng file, nét và nhãn của hai khung tên.
- Ghi họ tên và ngày vào `config/site.local.json`.

Bảng ô thuộc tính là phần viết tay, cũng nằm trong `data/khung_mau.json`. Nếu mẫu mới đổi vị trí ô thì phải sửa bảng ô này.

## Khác biệt của file mẫu so với chuẩn (đã xử lý khi dựng block)
Khi dựng block, các điểm dưới đây được làm sạch hoặc bỏ qua:
- Đơn vị bản vẽ là inch / hệ Anh (`INSUNITS 1`, `MEASUREMENT 0`), dấu thập phân là chấm, dimstyle `Standard`. Template mới dùng mm, hệ mét, dấu phẩy, dimstyle TCVN.
- 46 layer, gồm cả layer mạch in (TopLayer, Mechanical…); 42 kiểu chữ; 16 dimstyle; khoảng 660 block; 531 MTEXT rỗng rải trong model. Template mới chỉ có bộ layer và kiểu TCVN (R4).
- Khổ A0 trong `Mau A0.dwg` rộng 1188 mm, chuẩn là 1189. Block `STV_KHUNG_A0` dùng 1189 theo C01.
- A0 và A1 vẽ khung bằng polyline rời; A2–A4 dùng block khung. Họ tên và năm ghi cứng trong block khung tên. Block mới chuyển những ô này thành thuộc tính.
