# -*- coding: utf-8 -*-
"""Kết nối AutoCAD (references/R3_ket-noi-autocad.md).

Hai backend:
- "mcp": cầu nối nodal-acad (người dùng bật bằng lệnh NODALMCPSTART trong phiên AutoCAD). Gọi qua
  Nodal.AcadMcp.Server.exe call <tool> @args.json.
- "com": pywin32. Mặc định MỞ PHIÊN AUTOCAD RIÊNG theo ProgID của phiên bản trong config; chỉ gắn vào
  phiên đang mở khi được yêu cầu (attach=True), để không đụng bản vẽ người dùng đang làm.

Quy tắc: chỉ thử lại khi AutoCAD báo bận (RPC_E_CALL_REJECTED, RPC_E_SERVERCALL_RETRYLATER);
mọi lỗi khác báo ngay. Phép gán thuộc tính COM cũng được thử lại khi bận (install_setattr_retry)."""
import contextlib
import json
import os
import subprocess
import tempfile
import time
from pathlib import Path

from . import config

RPC_E_CALL_REJECTED = -2147418111        # 0x80010001
RPC_E_SERVERCALL_RETRYLATER = -2147417846  # 0x8001010A
BUSY_HRESULTS = {RPC_E_CALL_REJECTED, RPC_E_SERVERCALL_RETRYLATER}
AC2018_DWG = 64
AC2018_DXF = 65
AC2018_DWT = 66
SAVE_TYPES = {".dwg": AC2018_DWG, ".dxf": AC2018_DXF, ".dwt": AC2018_DWT}


class AcadError(RuntimeError):
    pass


# ---------------------------------------------------------------- COM

def _com():
    try:
        import pythoncom
        import pywintypes
        import win32com.client
    except ImportError as exc:
        raise AcadError("Thiếu pywin32: py -3.14 -m pip install --user pywin32") from exc
    return pythoncom, pywintypes, win32com.client


_setattr_patched = False


def _retrying_setattr(orig):
    """Bọc __setattr__ của đối tượng COM: thuộc tính công khai được gán qua com_retry (AutoCAD bận thì thử lại)."""
    def __setattr__(self, attr, value):
        if attr.startswith("_"):
            return orig(self, attr, value)
        return com_retry(lambda: orig(self, attr, value))
    return __setattr__


def _retrying_getattr(orig, cdispatch):
    """Bọc __getattr__ (đọc thuộc tính, lấy phương thức) của đối tượng COM: thử lại khi bận; phương thức trả về
    được bọc để lời gọi cũng thử lại (lời gọi bị từ chối khi bận chưa được AutoCAD thực hiện nên gọi lại an toàn)."""
    def __getattr__(self, attr):
        if attr.startswith("_"):
            return orig(self, attr)
        res = com_retry(lambda: orig(self, attr), attr_tries=10)
        if callable(res) and not isinstance(res, cdispatch):
            fn = res

            def call(*a, **k):
                return com_retry(lambda: fn(*a, **k), attr_tries=10)
            return call
        return res
    return __getattr__


def install_setattr_retry():
    """Phép gán, đọc thuộc tính và gọi phương thức COM trực tiếp (`obj.Layer = …`, `e.ObjectName`,
    `tb.GetAttributes()`) không đi qua com_retry, nên AutoCAD bận lúc đó là lỗi 'Call was rejected by callee' hoặc
    AttributeError (gặp khi thử kịch bản 10/12/2026). pywin32 không có IMessageFilter để COM tự thử lại, nên bọc
    __setattr__/__getattr__ của lớp CDispatch (đối tượng gắn muộn – mọi đối tượng AutoCAD ở đây) một lần cho cả
    tiến trình. Tên bắt đầu bằng '_' (nội bộ pywin32, giao thức Python) không bị bọc."""
    global _setattr_patched
    if _setattr_patched:
        return
    _com()
    from win32com.client import dynamic
    dynamic.CDispatch.__setattr__ = _retrying_setattr(dynamic.CDispatch.__setattr__)
    # đọc thuộc tính trực tiếp (e.ObjectName, tb.GetAttributes()…) cũng gặp bận – lần chạy kịch bản thứ ba
    dynamic.CDispatch.__getattr__ = _retrying_getattr(dynamic.CDispatch.__getattr__, dynamic.CDispatch)
    _setattr_patched = True


def is_busy(exc):
    _, pywintypes, _ = _com()
    if not isinstance(exc, pywintypes.com_error):
        return False
    hr = exc.args[0] if exc.args else None
    info = exc.args[2] if len(exc.args) > 2 else None
    scode = info[5] if isinstance(info, tuple) and len(info) > 5 else None
    return hr in BUSY_HRESULTS or scode in BUSY_HRESULTS


def com_retry(action, timeout=30.0, delay=0.3, attr_tries=20):
    """Gọi action(); thử lại trong `timeout` giây khi AutoCAD bận. AutoCAD bận còn làm GetIDsOfNames thất bại và
    win32com đổi thành AttributeError ('Add.AddAttribute', "Property '….TextAlignmentPoint' can not be set" – gặp
    khi thử kịch bản 10/12/2026 lúc tạo block khung tên) → thử lại AttributeError tối đa `attr_tries` lần; tên sai
    thật vẫn lỗi, chỉ chậm hơn (~attr_tries × delay)."""
    deadline = time.monotonic() + timeout
    attr_left = attr_tries
    while True:
        try:
            return action()
        except AttributeError:
            attr_left -= 1
            if attr_left <= 0:
                raise
            time.sleep(delay)
        except Exception as exc:
            if not is_busy(exc) or time.monotonic() > deadline:
                raise
            time.sleep(delay)


def com_attr(obj, name, tries=20, delay=0.3):
    """Đọc thuộc tính COM. AutoCAD bận (vừa khởi động, vừa Update hàng loạt) thì GetIDsOfNames thất bại và
    win32com báo AttributeError thay vì lỗi bận → thử lại; tên sai thật thì vẫn lỗi sau `tries` lần."""
    for i in range(tries):
        try:
            return com_retry(lambda: getattr(obj, name), attr_tries=1)   # tries đếm ở vòng ngoài
        except AttributeError:
            if i == tries - 1:
                raise
            time.sleep(delay)


def point(p):
    pythoncom, _, client = _com()
    v = [float(c) for c in p] + [0.0] * (3 - len(p))
    return client.VARIANT(pythoncom.VT_ARRAY | pythoncom.VT_R8, tuple(v[:3]))


def set_var(doc, name, value):
    """SetVariable; biến số nguyên gửi kiểu VT_I2 (một số biến như PDFIMPORTMODE từ chối VT_I4 mặc định)."""
    pythoncom, _, client = _com()
    if isinstance(value, bool) or not isinstance(value, int):
        return com_retry(lambda: doc.SetVariable(name, value))
    try:
        return com_retry(lambda: doc.SetVariable(name, client.VARIANT(pythoncom.VT_I2, value)))
    except Exception:
        return com_retry(lambda: doc.SetVariable(name, value))


def doubles(values):
    pythoncom, _, client = _com()
    return client.VARIANT(pythoncom.VT_ARRAY | pythoncom.VT_R8, tuple(float(v) for v in values))


def object_array(objs):
    """Mảng đối tượng AutoCAD (vd vòng biên cho Hatch.AppendOuterLoop)."""
    pythoncom, _, client = _com()
    return client.VARIANT(pythoncom.VT_ARRAY | pythoncom.VT_DISPATCH, tuple(objs))


_SHARED = None                  # phiên AutoCAD dùng chung của tiến trình (dung_chung()); None = mỗi phiên tự mở
_SHARE_ON = False               # trong khối dung_chung(): phiên dùng chung mở muộn, khi có lệnh đầu tiên cần AutoCAD


@contextlib.contextmanager
def dung_chung():
    """Trong khối `with`, mọi ComSession (không --attach) của tiến trình dùng chung MỘT phiên AutoCAD riêng thay vì mỗi
    lệnh khởi động AutoCAD mới (~10 s khởi động + ~3 s đóng). Phiên mở muộn – lô toàn lệnh DXF không mở AutoCAD –
    và đóng khi hết khối; phiên mượn chỉ đóng bản vẽ mình mở. Dùng cho chạy lô (scripts/chay_lo.py)."""
    global _SHARED, _SHARE_ON
    if _SHARE_ON:                              # lồng nhau: dùng lại khối ngoài
        yield
        return
    _SHARE_ON = True
    try:
        yield
    finally:
        _SHARE_ON = False
        owner, _SHARED = _SHARED, None
        if owner is not None:
            owner.close()


class ComSession:
    """Phiên COM. Dùng `with ComSession() as s:`; phiên tự mở thì tự đóng khi thoát (trừ keep_open=True).
    Trong khối acad_link.dung_chung(): mượn phiên dùng chung (borrowed) – đóng bản vẽ đã mở, không thoát AutoCAD."""

    def __init__(self, version=None, attach=None, visible=None, keep_open=False, start_timeout=180.0):
        cfg = config.site()["autocad"]
        self.version, info = config.acad_version(version)
        self.progid = info["progid"]
        self.attach = cfg.get("gan_phien_dang_mo", False) if attach is None else attach
        self.visible = cfg.get("hien_cua_so", True) if visible is None else visible
        self.keep_open = keep_open
        self.start_timeout = start_timeout
        self.acad = None
        self.created = False
        self.pid = None
        self._opened = []
        self._foreign = set()      # PID AutoCAD có trước khi mở phiên: không bao giờ taskkill
        self.borrowed = False
        self._owner = False        # phiên chủ của dung_chung(): connect() không được tự mượn chính khối dùng chung

    def __enter__(self):
        return self.connect()

    def __exit__(self, *exc):
        self.close(quit_app=not self.keep_open)

    def connect(self):
        pythoncom, _, client = _com()
        pythoncom.CoInitialize()
        install_setattr_retry()
        global _SHARED
        if _SHARE_ON and not self.attach and not self._owner:
            if _SHARED is None or _SHARED.acad is None:
                _SHARED = None
                owner = ComSession(version=self.version, attach=False, visible=self.visible)
                owner._owner = True
                owner.connect()
                _SHARED = owner
            if _SHARED is not self and _SHARED.version == self.version:
                self.acad, self.pid, self.borrowed = _SHARED.acad, _SHARED.pid, True
                return self
        if self.attach:
            try:
                self.acad = client.GetActiveObject(self.progid)
            except Exception as exc:
                raise AcadError(f"Không có phiên AutoCAD {self.version} ({self.progid}) đang chạy để gắn vào") from exc
        else:
            before = _acad_pids()
            self._foreign = set(before)
            try:
                self.acad = client.DispatchEx(self.progid)
            except Exception as exc:
                raise AcadError(f"Không khởi động được AutoCAD {self.version} ({self.progid}): {exc}. "
                                "Kiểm bản cài và ProgID trong config/site.local.json") from exc
            self.created = True
        self.pid = self._pid()
        if self.created and self.pid in before:
            # DispatchEx trả về một AutoCAD đã chạy từ trước (có thể là phiên người dùng): không được coi là phiên
            # riêng – không Quit, không taskkill
            self.created = False
            self.acad = None
            raise AcadError(f"DispatchEx trả về AutoCAD có sẵn (PID {self.pid}), không phải phiên mới: dừng để "
                            "không đụng phiên người dùng")
        try:
            self._wait_ready()
        except Exception:
            self.close(exit_timeout=10)  # __exit__ không chạy khi __enter__ lỗi: tự dọn phiên vừa mở
            raise
        self.pid = self.pid or self._pid()
        try:
            self.acad.Visible = self.visible
        except Exception:
            pass
        return self

    def _wait_ready(self):
        """Chờ AutoCAD sẵn sàng (khởi động lâu, trang Start làm Documents chưa đọc được)."""
        deadline = time.monotonic() + self.start_timeout
        last = None
        while time.monotonic() < deadline:
            try:
                self.acad.Documents.Count
                if self.acad.GetAcadState().IsQuiescent:
                    return
            except Exception as exc:
                last = exc
            time.sleep(1.0)
        raise AcadError(f"AutoCAD {self.version} không sẵn sàng sau {self.start_timeout:.0f} s: {last}")

    def new_document(self, template="", use_default=True):
        """Bản vẽ mới. use_default=False: không dùng template_dwt trong config (bản sao chính xác cần tờ trống)."""
        tpl = template or (config.expand(config.site()["autocad"].get("template_dwt", "")) if use_default else "")
        # Khi vừa đóng hết bản vẽ (AutoCAD về trang Start), Documents có lúc trả đối tượng "<unknown>" không có
        # Add, hoặc Add trả proxy phương thức "<COMObject Add>" thay vì document → chờ, lấy lại, dùng ActiveDocument.
        deadline = time.monotonic() + 30
        while True:
            try:
                docs = com_retry(lambda: self.acad.Documents)
                res = com_retry(lambda: docs.Add(tpl) if tpl else docs.Add())
                break
            except AttributeError:
                if time.monotonic() > deadline:
                    raise
                time.sleep(1.0)
        doc = res
        try:
            doc.ModelSpace
        except Exception:
            doc = com_retry(lambda: self.acad.ActiveDocument)
            doc.ModelSpace
        self._opened.append(doc)
        self.wait_quiescent()
        return doc

    def open(self, path, read_only=False):
        """Mở bản vẽ; một số bản AutoCAD trả proxy thay vì document → tìm lại theo FullName."""
        full = str(Path(path).resolve())
        same = lambda d: os.path.normcase(com_attr(d, "FullName")) == os.path.normcase(full)  # noqa: E731
        for d in self._documents():
            if same(d):
                return d
        res = com_retry(lambda: self.acad.Documents.Open(full, read_only))
        doc = res
        try:
            com_attr(res, "ModelSpace", tries=3)
        except Exception:
            doc = None
        if doc is None or not same(doc):
            doc = com_retry(lambda: self.acad.ActiveDocument)
        if not same(doc):
            raise AcadError(f"Mở {full} nhưng tài liệu hiện hành là {com_attr(doc, 'FullName')}")
        self._opened.append(doc)
        self.wait_quiescent()
        return doc

    def wait_quiescent(self, timeout=30.0):
        """Chờ AutoCAD rảnh (nạp xong tài liệu, acaddoc.lsp) trước khi thao tác – giảm lỗi bận. Quá hạn thì
        thôi chờ (các lời gọi vẫn tự thử lại)."""
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            try:
                if self.acad.GetAcadState().IsQuiescent:
                    return True
            except Exception:
                pass
            time.sleep(0.2)
        return False

    def _documents(self, timeout=30.0):
        """Các tài liệu đang mở. Ngay sau khi khởi động (trang Start) Documents có lúc là '<unknown>' không có
        Item/Count → chờ và lấy lại."""
        deadline = time.monotonic() + timeout
        while True:
            try:
                docs = com_retry(lambda: self.acad.Documents)
                return [com_retry(lambda i=i: docs.Item(i)) for i in range(com_attr(docs, "Count"))]
            except AttributeError:
                if time.monotonic() > deadline:
                    raise
                time.sleep(1.0)

    def save_as(self, doc, path, fmt=None):
        """Lưu DWG/DXF/DWT bản 2018 theo đuôi file."""
        out = Path(path).resolve()
        out.parent.mkdir(parents=True, exist_ok=True)
        if fmt is None:
            fmt = SAVE_TYPES.get(out.suffix.lower(), AC2018_DWG)
        com_retry(lambda: doc.SaveAs(str(out), fmt))
        return out

    def convert(self, src, dst):
        """Mở src (DXF/DWG), lưu thành dst, đóng lại."""
        doc = self.open(src, read_only=True)
        try:
            return self.save_as(doc, dst)
        finally:
            self.close_doc(doc)

    def close_doc(self, doc, save=False):
        try:
            com_retry(lambda: doc.Close(save))
        except Exception:
            pass
        if doc in self._opened:
            self._opened.remove(doc)

    def _pid(self):
        try:
            import win32process
            return win32process.GetWindowThreadProcessId(self.acad.HWND)[1]
        except Exception:
            return None

    def close(self, quit_app=True, exit_timeout=60.0):
        """Đóng tài liệu đã mở; phiên tự mở thì Quit và chờ tiến trình thoát hẳn.
        Quit hay bị từ chối khi AutoCAD còn bận đóng tài liệu → thử lại; vẫn còn sống thì taskkill theo PID
        của chính phiên này (không bao giờ đụng phiên người dùng)."""
        if self.acad is None:
            return
        if self.borrowed:                      # phiên dùng chung: trả lại sạch, không thoát AutoCAD
            for doc in list(self._opened):
                self.close_doc(doc)
            self.acad = None
            return
        if self.created:
            for doc in list(self._opened):
                self.close_doc(doc)
            if quit_app:
                try:
                    com_retry(self.acad.Quit, timeout=20)
                except Exception:
                    pass
                self.acad = None
                if self.pid and self.pid not in self._foreign and not _wait_exit(self.pid, exit_timeout):
                    subprocess.run(["taskkill", "/PID", str(self.pid)], capture_output=True)
                    if not _wait_exit(self.pid, 15):
                        subprocess.run(["taskkill", "/F", "/PID", str(self.pid)], capture_output=True)
        self.acad = None


def _acad_pids():
    """PID các acad.exe đang chạy."""
    r = subprocess.run(["tasklist", "/FI", "IMAGENAME eq acad.exe", "/FO", "CSV", "/NH"], capture_output=True,
                       text=True, encoding="utf-8", errors="replace")
    out = set()
    for line in r.stdout.splitlines():
        parts = [x.strip('"') for x in line.split('","')]
        if len(parts) > 1 and parts[1].isdigit():
            out.add(int(parts[1]))
    return out


def _alive(pid):
    r = subprocess.run(["tasklist", "/FI", f"PID eq {pid}", "/NH"], capture_output=True, text=True,
                       encoding="utf-8", errors="replace")
    return str(pid) in r.stdout


def _wait_exit(pid, timeout):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if not _alive(pid):
            return True
        time.sleep(1.0)
    return False


# ---------------------------------------------------------------- MCP (nodal-acad)

def nodal_exe():
    return Path(config.expand(config.site()["autocad"].get("nodal_server_exe", "")))


def mcp_available(timeout=15):
    exe = nodal_exe()
    if not exe.is_file():
        return False
    try:
        r = subprocess.run([str(exe), "ping"], capture_output=True, text=True, encoding="utf-8",
                           errors="replace", timeout=timeout)
    except (OSError, subprocess.TimeoutExpired):
        return False
    return r.returncode == 0


def mcp_call(tool, args=None, timeout=120):
    """Gọi một tool nodal-acad. Mã thoát: 0 chạy được, 1 tool báo lỗi, 2 không tới được AutoCAD."""
    exe = nodal_exe()
    if not exe.is_file():
        raise AcadError(f"Không thấy Nodal.AcadMcp.Server.exe tại {exe}")
    with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False, encoding="utf-8") as f:
        json.dump(args or {}, f, ensure_ascii=False)
        arg_file = f.name
    try:
        r = subprocess.run([str(exe), "call", tool, "@" + arg_file, "--timeout", str(timeout)],
                           capture_output=True, text=True, encoding="utf-8", errors="replace",
                           timeout=timeout + 30)
    finally:
        os.unlink(arg_file)
    if r.returncode == 2:
        raise AcadError("Cầu nối nodal-acad chưa bật: gõ NODALMCPSTART trong AutoCAD. " + r.stdout.strip())
    try:
        reply = json.loads(r.stdout)
    except json.JSONDecodeError:
        reply = {"raw": r.stdout.strip()}
    if r.returncode != 0:
        raise AcadError(f"nodal-acad {tool} báo lỗi: {reply}")
    return reply


# ---------------------------------------------------------------- chọn backend

def com_available():
    try:
        _com()
        return True
    except AcadError:
        return False


def choose_backend(prefer=None):
    """'mcp' | 'com' theo thứ tự ưu tiên trong config (hoặc prefer). Không có backend nào → AcadError."""
    order = [prefer] if prefer else config.site()["autocad"].get("backend_uu_tien", ["mcp", "com"])
    for b in order:
        if b == "mcp" and mcp_available():
            return "mcp"
        if b == "com" and com_available():
            return "com"
    raise AcadError(f"Không có backend AutoCAD khả dụng trong {order}")
