# R3 – Kết nối AutoCAD

Mã: `scripts/lib/acad_link.py`. Cấu hình: `config/site.local.json` (không có thì dùng `site.example.json`).

## Backend
| Backend | Khi nào | Ghi chú |
|---|---|---|
| `dxf` (ezdxf) | Mặc định của `draw_spec.py` và `tcvn_setup.py` khi ghi `.dxf` | Không cần AutoCAD, kết quả tất định. Muốn ra `.dwg` thì AutoCAD mở DXF rồi lưu DWG |
| `com` (pywin32) | Vẽ trực tiếp, chuyển DXF→DWG, tạo `.dwt`, kiểm DWG | **Phiên AutoCAD riêng** (`DispatchEx`), tự đóng khi xong |
| `mcp` (nodal-acad) | Khi cầu nối được bật | Bản 1.0 chưa dùng để vẽ (cầu nối chưa chạy được trên máy phát triển); mọi script dùng COM. Danh sách tool chỉ lấy được khi cầu nối bật |

`choose_backend()` thử lần lượt theo `autocad.backend_uu_tien`.

## Phiên bản trên máy GENNHAN01 (09/12/2026)
| ProgID | Trỏ tới | Dùng được |
|---|---|---|
| `AutoCAD.Application` | CurVer → `.26` | – (script luôn gọi ProgID có số phiên bản) |
| `AutoCAD.Application.26` | AutoCAD 2027 | Có |
| `AutoCAD.Application.24` | DWG TrueView 2023 (`dwgviewr.exe`) | Không (chỉ xem) |
| `AutoCAD.Application.23` | AutoCAD 2020, nhưng acad.exe đã gỡ | Không: báo "Class not registered" |

## Quy tắc phiên
- Mặc định **không gắn vào phiên người dùng**. Chỉ dùng `--attach` (`GetActiveObject(progid)`) khi người dùng yêu cầu rõ. Khi gắn vào phiên người dùng, script không đóng tài liệu của họ.
- Phiên riêng: lấy PID qua `HWND`. Khi đóng: đóng tài liệu đã mở, gọi `Quit` (có thử lại khi AutoCAD bận), chờ tiến trình thoát. Quá 60 s thì `taskkill` **đúng PID đó** (lần đầu bình thường, lần sau `/F`).
- Nếu khởi động lỗi giữa chừng (`__enter__` lỗi thì `__exit__` không chạy), `connect()` tự dọn phiên vừa mở.
- **Chạy lô** (1.2.0): `scripts/chay_lo.py --lenh lo.txt` chạy các lệnh trong một tiến trình, bọc trong `acad_link.dung_chung()`. Phiên riêng đầu tiên cần đến được mở một lần (phiên chủ); mọi `ComSession` sau đó trong khối **mượn** phiên chủ (`borrowed = True`): đóng chỉ đóng bản vẽ chính nó mở, không `Quit`. Hết khối thì đóng phiên chủ theo quy tắc trên. `--attach` không bao giờ mượn. Đo 10/12/2026: khởi động AutoCAD 9,6 s + đóng 2,6 s mỗi lệnh; lô 6 lệnh COM 103 s → 38 s. Một lệnh lỗi vẫn chạy tiếp lệnh sau (`--dung-khi-loi` để dừng); `--khong-dung-chung` để mỗi lệnh tự mở AutoCAD như chạy riêng.
- Thử lại **chỉ** khi gặp `RPC_E_CALL_REJECTED` (0x80010001) hoặc `RPC_E_SERVERCALL_RETRYLATER` (0x8001010A). Lỗi khác báo ngay để không che lỗi thật.

## Lỗi đã gặp và cách xử lý
| Hiện tượng | Nguyên nhân | Xử lý |
|---|---|---|
| Phiên AutoCAD riêng còn sống sau khi script xong (trang Start) | `Quit` bị từ chối lúc AutoCAD đang đóng tài liệu, lỗi bị nuốt | `com_retry(Quit)`, chờ PID thoát, taskkill theo PID (đã sửa ở GĐ1) |
| `Object is not open for write` khi đọc `Measurement` | Kích thước nhập từ DXF (ezdxf) chưa được AutoCAD tính lại | Mở ghi được, gọi `dim.Update()` rồi đọc (`inspect_dwg`, `pdf/verify.check_dwg`). Mở chỉ đọc thì vẫn lỗi → `measurement = null` |
| Biến kích thước hiện hành lệch style TCVN sau DXF→DWG | `$DIMSTYLE` trong header không kéo theo `$DIMTXT`… | `setup_dxf` ghi đủ các biến `$DIM*` vào header |
| `Documents.Open` trả proxy thay vì document (bản gốc ghi nhận) | Đặc điểm một số bản AutoCAD | `open()` tìm lại theo `FullName`, rồi dùng `ActiveDocument` |
| Trang Start làm `Documents` chưa đọc được | AutoCAD chưa sẵn sàng | `_wait_ready()` chờ `IsQuiescent`, tối đa 180 s |
| `Documents.Add` báo `<unknown>.Add` hoặc trả proxy `Add` | Vừa đóng hết bản vẽ, AutoCAD về trang Start | `new_document()` chờ, lấy lại collection, rồi dùng `ActiveDocument` |
| Kiểm chữ số kích thước ra gấp đôi/gấp k lần | `Dimension.Measurement` (COM) **đã nhân DIMLFAC**; `ezdxf get_measurement()` thì chưa | Chữ hiển thị = làm tròn `Measurement` theo `RoundDistance`, `PrimaryUnitsPrecision`; không nhân thêm `LinearScaleFactor` |
| `AttributeError: Item.ObjectName` / `Item.FullName` khi AutoCAD vừa khởi động hoặc vừa `Update()` hàng loạt | AutoCAD bận, `GetIDsOfNames` thất bại, win32com đổi thành AttributeError (không phải lỗi bận) | `acad_link.com_attr()` thử lại tối đa 20 lần × 0,3 s |
| `Call was rejected by callee` khi **gán thuộc tính** (`att.ScaleFactor = …`, `obj.Layer = …`) | Phép gán không đi qua `com_retry`; gặp ở kịch bản test 10/12/2026 (khung tên, bản vẽ bạc lót) | Từ 1.1.4 `ComSession` gọi `install_setattr_retry()`: mọi phép gán thuộc tính của đối tượng COM gắn muộn (`CDispatch`) tự thử lại khi bận. pywin32 không có `IMessageFilter` nên không dùng message filter |
| `AttributeError: Add.AddAttribute`, `Property '….TextAlignmentPoint' can not be set` lúc tạo block nhiều thuộc tính | Cũng là AutoCAD bận (GetIDsOfNames thất bại) nhưng win32com đổi thành AttributeError | Từ 1.1.4 `com_retry` thử lại AttributeError tối đa 20 lần × 0,3 s (cả trong phép gán); tên sai thật vẫn lỗi sau ~6 s |
| Bận khi đọc thuộc tính / gọi phương thức trực tiếp (`e.ObjectName`, `tb.GetAttributes()`) | Không đi qua `com_retry` | `install_setattr_retry()` bọc cả `CDispatch.__getattr__`: đọc thuộc tính thử lại (10 lần với AttributeError), phương thức trả về được bọc để lời gọi thử lại khi bị từ chối (lời gọi bị từ chối chưa được thực hiện nên gọi lại an toàn). Tên bắt đầu bằng `_` không bọc. Sau khi mở/tạo bản vẽ, `ComSession.wait_quiescent()` chờ `GetAcadState().IsQuiescent` (tối đa 30 s) |
| `SetVariable` báo "Error setting system variable" với số nguyên | Một số biến (ví dụ PDFIMPORTMODE) không nhận VT_I4 | `set_var()` gửi số nguyên kiểu VT_I2 |
| `SendCommand` treo | Gửi lệnh nhiều bước thành nhiều lần gọi | Gửi cả chuỗi lệnh kèm các câu trả lời trong **một** lần `SendCommand`, rồi chờ `CMDACTIVE = 0` |
| Hộp thoại chặn COM (ví dụ "Import PDF File – No Objects Imported") | Lệnh mở hộp thoại cảnh báo | Thiết lập đúng biến trước khi gọi lệnh; đặt timeout cho script. Nếu treo thì taskkill đúng PID của phiên riêng |

## PDFIMPORT (đã thử trên AutoCAD 2027)
Cú pháp dùng được: `-PDFIMPORT⏎F⏎<đường dẫn pdf>⏎<số trang>⏎0,0⏎25.4⏎0⏎`. Tỷ lệ 25,4 vì PDFIMPORT luôn nhập theo inch.
- `PDFIMPORTFILTER` là bit **loại trừ**: 1 hình học, 2 chữ TrueType, 4 solid fill, 8 ảnh raster. Giá trị 8 nghĩa là nhập tất cả trừ ảnh.
- `PDFIMPORTLAYERS = 1`: tạo layer theo loại đối tượng (`PDF_Geometry`, `PDF_Solid Fills`, `PDF_Text`).
- `PDFIMPORTMODE = 30`: tránh bit 1 (gom cả trang thành 1 đối tượng).
- Chữ TCVN3 nhập vào vẫn ở mã cũ: cần `lib/tcvn3.py` (byte 0xB5 bị đọc thành `μ`).
- Benchmark chi tiết: `D:\Claude\AutoCAD STV Skills\_Nghien_cuu\Bao_cao_nghien_cuu.md` §3.1.

## Kiểu lưu (AcSaveAsType)
`.dwg` → 64 (ac2018_dwg), `.dxf` → 65, `.dwt` → 66. Đã thử `.dwg` và `.dwt` trên AutoCAD 2027.

## nodal-acad
- Server `%LOCALAPPDATA%\Nodal.AcadMcp\server\Nodal.AcadMcp.Server.exe`. Lệnh: `ping`, `tools`, `guide`, `call <tool> @args.json`. Mã thoát: 0 chạy được, 1 tool báo lỗi, 2 không tới được AutoCAD.
- Người dùng phải gõ `NODALMCPSTART` trong phiên AutoCAD; cầu nối chạy được mã tùy ý nên không tự bật.
- Server khuyến cáo không điều khiển AutoCAD qua COM ngoài tiến trình trên **phiên đang làm việc**. Vì vậy COM ở đây chỉ chạy trên phiên riêng.

## GĐ7 (v1.1.0)
- **Cố ý không kế thừa** từ repo tham khảo: `--restart-autocad` (chạy `taskkill /IM acad.exe /F`, tắt mọi AutoCAD, mất bản vẽ chưa lưu) và việc mặc định gắn `GetActiveObject` vào phiên người dùng. Thay bằng phiên riêng của `ComSession`.
- `ComSession.open` chờ khi `Documents` còn là `<unknown>` ngay sau khởi động (lỗi `<unknown>.Item` lúc chuyển DXF → DWG).
- `ComSession.new_document(use_default=False)`: tờ trống không dùng `template_dwt` (bản sao chính xác).
- **Chạy AutoLISP qua COM** (`spec_to_lisp.py --chay`): thêm tạm thư mục `.lsp` vào `TRUSTEDPATHS` (tránh hộp thoại bảo mật chặn COM), gửi **một** `SendCommand` gồm `(load …)` và `(vl-catch-all-apply 'C:STV_VE)`, ghi lỗi vào `USERS1` để đọc lại bằng `GetVariable`, chờ `CMDACTIVE = 0`, rồi trả `TRUSTEDPATHS` như cũ.
- `vlax-invoke … 'AddLeader` không nhận `nil` cho tham số chú thích ("Parameter not optional"): truyền đối tượng chú thích (khung dung sai).
- Khối 3D: `AddRegion` (mảng đối tượng) → `AddExtrudedSolid` / `AddRevolvedSolid` → `Boolean(acUnion 0 | acIntersection 1 | acSubtraction 2)`; xóa biên dạng và region tạm.
