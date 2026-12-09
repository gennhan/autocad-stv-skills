# R3 – Kết nối AutoCAD

Mã: `scripts/lib/acad_link.py`. Cấu hình: `config/site.local.json` (không có thì dùng `site.example.json`).

## Backend
| Backend | Khi nào | Ghi chú |
|---|---|---|
| `dxf` (ezdxf) | Mặc định của `draw_spec.py` và `tcvn_setup.py` khi ghi `.dxf` | Không cần AutoCAD, kết quả tất định. Muốn ra `.dwg` thì AutoCAD mở DXF rồi lưu DWG |
| `com` (pywin32) | Vẽ trực tiếp, chuyển DXF→DWG, tạo `.dwt`, kiểm DWG | **Phiên AutoCAD riêng** (`DispatchEx`), tự đóng khi xong |
| `mcp` (nodal-acad) | Khi cầu nối được bật | Chưa dùng để vẽ ở GĐ1. Danh sách tool chỉ lấy được khi cầu nối bật |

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
- Thử lại **chỉ** khi gặp `RPC_E_CALL_REJECTED` (0x80010001) hoặc `RPC_E_SERVERCALL_RETRYLATER` (0x8001010A). Lỗi khác báo ngay để không che lỗi thật.

## Lỗi đã gặp và cách xử lý
| Hiện tượng | Nguyên nhân | Xử lý |
|---|---|---|
| Phiên AutoCAD riêng còn sống sau khi script xong (trang Start) | `Quit` bị từ chối lúc AutoCAD đang đóng tài liệu, lỗi bị nuốt | `com_retry(Quit)`, chờ PID thoát, taskkill theo PID (đã sửa ở GĐ1) |
| `Object is not open for write` khi đọc `Measurement` | DWG chuyển từ DXF (ezdxf), mở chỉ đọc: AutoCAD cần quyền ghi để tính lại trị số đo | `inspect_dwg` ghi `measurement = null` |
| Biến kích thước hiện hành lệch style TCVN sau DXF→DWG | `$DIMSTYLE` trong header không kéo theo `$DIMTXT`… | `setup_dxf` ghi đủ các biến `$DIM*` vào header |
| `Documents.Open` trả proxy thay vì document (bản gốc ghi nhận) | Đặc điểm một số bản AutoCAD | `open()` tìm lại theo `FullName`, rồi dùng `ActiveDocument` |
| Trang Start làm `Documents` chưa đọc được | AutoCAD chưa sẵn sàng | `_wait_ready()` chờ `IsQuiescent`, tối đa 180 s |

## Kiểu lưu (AcSaveAsType)
`.dwg` → 64 (ac2018_dwg), `.dxf` → 65, `.dwt` → 66. Đã thử `.dwg` và `.dwt` trên AutoCAD 2027.

## nodal-acad
- Server `%LOCALAPPDATA%\Nodal.AcadMcp\server\Nodal.AcadMcp.Server.exe`. Lệnh: `ping`, `tools`, `guide`, `call <tool> @args.json`. Mã thoát: 0 chạy được, 1 tool báo lỗi, 2 không tới được AutoCAD.
- Người dùng phải gõ `NODALMCPSTART` trong phiên AutoCAD; cầu nối chạy được mã tùy ý nên không tự bật.
- Server khuyến cáo không điều khiển AutoCAD qua COM ngoài tiến trình trên **phiên đang làm việc**. Vì vậy COM ở đây chỉ chạy trên phiên riêng.
