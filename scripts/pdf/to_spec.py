# -*- coding: utf-8 -*-
"""Dựng spec stv.dwg/1.0 từ kết quả analyze_page.

Hệ tọa độ: model space = tọa độ tờ (mm giấy) × k0, trục y lên, gốc ở góc dưới-trái tờ. k0 là tỷ lệ chính của bản
vẽ (khung tên, hoặc tỷ lệ hình chiếu chiếm đa số). In model space ở tỷ lệ 1:k0 sẽ ra đúng tờ gốc. Hình chiếu có tỷ
lệ riêng k_v ≠ k0 (hình trích, mặt cắt 2:1…) vẫn vẽ theo bố cục tờ; kích thước của nó mang measure_factor
= k_v / k0 (DIMLFAC) để chữ số ghi đúng kích thước thật.

Không làm mất nét: mọi nét của trang ra thành entity, trừ nét đã được thay bằng DIMENSION (đường kích thước,
mũi tên, đường gióng, giá chữ của kích thước ghép được). Chữ cũng vậy."""
import math
import re
from collections import Counter, defaultdict

import numpy as np

from lib import chu, config
from . import classify as C
from . import views as V
from .common import parse_scale, scale_str


# đuôi sai lệch dính vào chữ chính: "+0,02", "-0,1", "±0,05" – và số 0 không dấu của sai lệch trên/dưới bằng 0
# (AutoCAD in "35" và "0" xếp chồng thành một dòng chữ "35 0" – gặp ở kịch bản nâng cao N01)
RE_DEV_TAIL = re.compile(r"(\s*[+\-±]\s*\d+(?:[.,]\d+)?|\s+0(?:[.,]0+)?)+\s*$")


def _cfg():
    return config.load_data("pdf_w1.json")


def _decimals(chu, pd):
    """(số chữ số thập phân in, số chữ số có nghĩa) của số chính trong chữ kích thước: '8,50' → (2, 1),
    '110' → (0, 0); None nếu không thấy."""
    for m in re.finditer(r"\d+(?:[.,](\d+))?", chu or ""):
        if abs(float(m.group().replace(",", ".")) - float(pd["gia_tri"])) < 1e-9:
            frac = m.group(1) or ""
            return len(frac), len(frac.rstrip("0"))
    return None


def choose_k0(S):
    """(k0, nguồn). Tỷ lệ khung tên; nhưng nếu ≥ 60 % kích thước ghép được (≥ 3 cái) nằm ở hình chiếu có tỷ lệ
    đo thống nhất khác khung tên (trang in thu nhỏ/phóng to) thì theo tỷ lệ đo. Không có khung tên: tỷ lệ hình
    chiếu chiếm đa số; cuối cùng 1:1."""
    k_tb = parse_scale(S.title.get("ty_le"))
    votes, n = Counter(), 0
    for v in S.views:
        nd = len([r for r in S.recs if r.get("view") is v and r.get("match")])
        n += nd
        if v.get("nguon_ty_le_dung", "").startswith("suy_tu_kich_thuoc") or not k_tb:
            votes[round(v["k"], 6)] += nd
        else:
            votes[round(k_tb, 6)] += nd
    top = votes.most_common(1)[0] if votes else None
    if k_tb:
        if top and n >= 3 and abs(top[0] / k_tb - 1) > 0.015 and top[1] >= 0.6 * n:
            return top[0], "do_tu_kich_thuoc(khung_ten_%s)" % scale_str(k_tb)
        return k_tb, "khung_ten"
    if top and top[1] > 0:
        return top[0], "ty_le_hinh_chieu_da_so"
    return 1.0, "mac_dinh_1:1"


class Builder:
    def __init__(self, S, res, k0=None, khung_mau=False):
        self.S, self.res = S, res
        cfg = _cfg()
        self.layer_net = cfg["layer_theo_loai_net"]
        self.layer_chu = cfg["layer_theo_loai_chu"]
        self.cap = cfg["chu"]["ty_le_chieu_cao_hoa"]
        self.cap_note = cfg["chu"]["_kn"]
        if k0:
            self.k0, self.k0_src = float(k0), "chi_dinh"
        else:
            self.k0, self.k0_src = choose_k0(S)
        self.entities = []
        self.consumed_prims = set()
        self.consumed_texts = set()
        self.notes = []          # (mức, tên, nội dung) cho báo cáo
        self.n = Counter()
        self.khung = self._khung_mau() if khung_mau else None

    def _khung_mau(self):
        """Thay khung + khung tên vẽ rời của PDF bằng block khung mẫu (lib/khung.py) khi tờ là khổ chuẩn, khung
        đúng lề mẫu và khung tên 185×55 (TK) hoặc 185×40 (BK). Không thỏa thì giữ nét PDF và báo."""
        from lib import khung
        S = self.S
        kho = _paper_name(S.W, S.H, strict=True)
        why = []
        if kho is None:
            why.append("khổ %.0f×%.0f không phải A0–A4" % (S.W, S.H))
        if not (S.frame_found and S.tb_found):
            why.append("không thấy khung bản vẽ/khung tên")
        mau = None
        if not why:
            W, H, le = khung.paper(kho)
            if abs(S.W - W) > 2 or abs(S.H - H) > 2:
                why.append("khổ %s nhưng hướng giấy khác mẫu (%.0f×%.0f)" % (kho, S.W, S.H))
            x0, y0, x1, y1 = S.frame
            dev = max(abs(x0 - le["trai"]), abs(y0 - le["tren"]), abs(S.W - x1 - le["phai"]), abs(S.H - y1 - le["duoi"]))
            if dev > 1.5:
                why.append("lề khung PDF lệch mẫu %.1f mm" % dev)
            tw, th = S.tb[2] - S.tb[0], S.tb[3] - S.tb[1]
            for m in ("TK", "BK"):
                w, h = khung.title_spec(m)[:2]
                if abs(tw - w) <= 2 and abs(th - h) <= 2:
                    mau = m
            if mau is None:
                why.append("khung tên PDF %.0f×%.0f khác mẫu 185×55 / 185×40" % (tw, th))
        if why:
            self.notes.append(("canh_bao", "khung_mau", "giữ khung của PDF: " + "; ".join(why)))
            return None
        vals = khung.values_from_title({k: v for k, v in S.title.items() if not k.startswith("_")}, mau)
        if "TY_LE" in vals and self.k0_src.startswith("do_tu_kich_thuoc"):
            vals["TY_LE"] = scale_str(self.k0)        # khung tên PDF ghi sai tỷ lệ (trang in thu nhỏ)
        return {"kho": kho, "mau": mau, "goc": [0.0, 0.0], "thuoc_tinh": vals, "mac_dinh": False}

    # ------------------------------------------------------------------ tọa độ
    def M(self, p):
        return [round(float(p[0]) * self.k0, 4), round((self.S.H - float(p[1])) * self.k0, 4)]

    def _dir_deg(self, u):
        """Góc (độ) của vector hướng u (hệ tờ, y xuống) trong model (y lên)."""
        return math.degrees(math.atan2(-float(u[1]), float(u[0])))

    def add(self, e):
        self.entities.append(e)
        self.n[e["type"]] += 1

    # ------------------------------------------------------------------ kích thước
    def _ext_far_end(self, tip, w, beyond=3.0):
        """(đầu xa, [nét]) của đường gióng đi qua đầu mũi tên tip (vuông góc w); None nếu không có.
        [nét]: mọi đoạn gióng thẳng hàng nằm gọn trong [đầu xa, tip + beyond] – DIMENSION sẽ vẽ lại phần này
        (nhiều kích thước dùng chung một cạnh thường có vài đoạn gióng chồng nhau)."""
        cands = []
        for p in self.S.pgrid.query(tip[0] - 0.5, tip[1] - 0.5, tip[0] + 0.5, tip[1] + 0.5):
            if p.ptype != "s" or not p.straight or p.cls not in (C.GIONG, C.MANH, C.TAM) or p.length < 0.8:
                continue
            if abs(float(np.dot(p.u, w))) > 0.07:
                continue
            v = tip - p.p0
            if abs(v[0] * p.u[1] - v[1] * p.u[0]) > 0.25:
                continue
            t = float(np.dot(v, p.u))
            if not -0.4 <= t <= p.length + 0.4:
                continue
            cands.append(p)
        if not cands:
            return None
        # đoạn gióng của chính kích thước này vượt qua tip một chút (DIMEXE) ở một phía, phía kia chạy tới hình;
        # đoạn của kích thước khác có thể dài cả hai phía → lấy đoạn vượt ít nhất, đầu xa ở phía dài
        d0 = cands[0].u
        def span(p):
            ta, tb = sorted(float(np.dot(q - tip, d0)) for q in (p.p0, p.p1))
            return ta, tb
        own = min(cands, key=lambda p: min(-span(p)[0], span(p)[1]))
        ta, tb = span(own)
        far = tip + d0 * (ta if -ta > tb else tb)
        L = float(np.linalg.norm(far - tip))
        if L < 1e-6:
            return None
        u = (tip - far) / L                      # từ đầu xa về phía đường kích thước
        keep = [p for p in cands if p.cls == C.GIONG or len(cands) == 1]
        keep = [p for p in keep if all(-0.3 <= float(np.dot(q - far, u)) <= L + beyond for q in (p.p0, p.p1))]
        return far, keep

    def _tol_texts(self):
        """Gắn chữ sai lệch (cls 'dung_sai') với chữ kích thước gần nhất – để tiêu thụ cùng DIMENSION."""
        out = defaultdict(list)
        dims = [r["t"] for r in self.S.recs]
        for dt in self.S.texts:
            if dt.cls != "dung_sai":
                continue
            best, bd = None, 1e9
            for t in dims:
                if abs(float(np.dot(t.d, dt.d))) < 0.98:
                    continue
                tt, ss = t.local(dt.p0)
                if -0.6 * t.size <= ss <= 1.6 * t.size and 0.2 * t.length - 1 <= tt <= t.length + 1.5 * t.size:
                    dd = abs(tt - t.length) + abs(ss)
                    if dd < bd:
                        best, bd = t, dd
            if best is not None:
                out[best.id].append(dt)
        return out

    def dimensions(self):
        S = self.S
        tol_of = self._tol_texts()
        for rec in S.recs:
            m, t, pd, d = rec.get("match"), rec["t"], rec["pd"], rec.get("out", {})
            if not m:
                continue
            v = rec.get("view")
            kv = v["k"] if v else (S.k_tb or self.k0)
            e = self._dim_entity(rec, m, t, pd)
            if e is None:
                continue
            e["id"] = d.get("id")
            if v is not None:
                e["view_id"] = "V%s" % v["id"]
            if abs(kv / self.k0 - 1) > 1e-9 and e["type"] != "angular_dimension":
                e["measure_factor"] = round(kv / self.k0, 9)
            e["text_point"] = self.M(t.center)
            tol = pd.get("dung_sai") or {}
            if "tren" in tol or "duoi" in tol:
                # pdfparse coi chữ sai lệch rời là sai lệch dưới khi chữ chính đã có '+0' ("50 +0" + "+0,02" ghi
                # phía trên → trên 0, dưới 0,02): sai lệch trên luôn ≥ dưới nên sắp lại
                up, lo = float(tol.get("tren", 0.0)), float(tol.get("duoi", 0.0))
                e["tolerance"] = {"upper": max(up, lo), "lower": min(up, lo)}
                e["text"] = RE_DEV_TAIL.sub("", e["text"]).strip()
            if tol.get("cap_chinh_xac"):
                e["fit"] = tol["cap_chinh_xac"]
            ok = d.get("khop", True) if d.get("don_vi_sai_so") == "mm" else abs(d.get("sai_so", 0)) <= 0.5
            # tọa độ PDF lượng tử hóa: hình đo lệch số ghi vài phần trăm mm. Kích thước khớp (pdfparse) thì làm
            # tròn theo độ chính xác của số ghi (DIMRND/DIMDEC) để AutoCAD tự ghi đúng số mà vẫn giữ '<>'
            dec = _decimals(rec["chu"], pd)
            if ok and dec is not None and d.get("do_duoc") is not None:
                shown, sig = dec
                step = 10.0 ** -sig
                if e["type"] == "angular_dimension":
                    e["decimals"] = shown
                elif abs(float(d["do_duoc"]) - float(pd["gia_tri"])) < 0.5 * step:
                    e["round_to"], e["decimals"] = step, shown
            e["evidence_level"] = "known"
            e["source_refs"] = ["pdf:%s" % d.get("id")]
            if not ok:
                e["notes"] = "số ghi %s, đo trên hình %s (sai %s)" % (rec["chu"], d.get("do_duoc"), d.get("sai_so"))
                self.notes.append(("can_duyet", "kich_thuoc_lech:%s" % d.get("id"), e["notes"]))
            self.add(e)
            # tiêu thụ nét/chữ đã thay bằng DIMENSION
            dl = m["dl"]
            self.consumed_prims.update(id(c) for c in dl["carriers"])
            self.consumed_prims.update(id(a["prim"]) for a in dl["arrows"])
            for p in rec.get("_ext", []):
                self.consumed_prims.add(id(p))
            sh = t.info.get("shelf")
            if sh is not None and m["kieu"].startswith("duong_dan"):
                self.consumed_prims.add(id(sh))
            self.consumed_texts.add(t.id)
            for dt in tol_of.get(t.id, []):
                self.consumed_texts.add(dt.id)

    def _dim_entity(self, rec, m, t, pd):
        M = self.M
        kieu = m["kieu"]
        text = rec["chu"]
        rec["_ext"] = []
        if kieu in ("thang", "nua"):
            dl = m["dl"]
            w = dl["w"]
            p1, p2 = np.asarray(m["p1"], float), np.asarray(m["p2"], float)
            d1 = self._ext_far_end(p1, w)
            q1 = d1[0] if d1 else p1
            if d1:
                rec["_ext"].extend(d1[1])
            if kieu == "thang":
                d2 = self._ext_far_end(p2, w)
                q2 = d2[0] if d2 else p2
                if d2:
                    rec["_ext"].extend(d2[1])
            else:
                q2 = q1 + (p2 - p1)
            e = {"type": "linear_dimension", "p1": M(q1), "p2": M(q2), "dimline": M(p1),
                 "angle": round(self._dir_deg(w), 6), "text": text}
            if kieu == "nua":
                e["suppress"] = ["ext2", "dim2"]
            return e
        if kieu == "goc":
            c, a, b, loc = M(m["tam"]), M(m["p1"]), M(m["p2"]), M(t.center)
            # spec: góc đo ngược chiều kim đồng hồ từ p1 tới p2, cung đi qua dimline → đổi p1/p2 nếu cần
            ang = lambda q: math.degrees(math.atan2(q[1] - c[1], q[0] - c[0]))  # noqa: E731
            if (ang(loc) - ang(a)) % 360 > (ang(b) - ang(a)) % 360:
                a, b = b, a
            return {"type": "angular_dimension", "center": c, "p1": a, "p2": b, "dimline": loc, "text": text}
        if kieu == "duong_dan_cung":
            (c, r) = m["cung"]
            c = np.asarray(c, float)
            tip = np.asarray(m["p2"] if pd["loai"] == "ban_kinh" else m["p1"], float)
            typ = "radial_dimension" if pd["loai"] == "ban_kinh" else "diameter_dimension"
            return {"type": typ, "center": M(c), "chord": M(tip), "text": text}
        if kieu == "duong_dan_thang":
            p1, p2 = np.asarray(m["p1"], float), np.asarray(m["p2"], float)
            return {"type": "diameter_dimension", "center": M((p1 + p2) / 2), "chord": M(p1), "text": text}
        if kieu == "duong_dan_tam":
            return {"type": "radial_dimension", "center": M(m["p1"]), "chord": M(m["p2"]), "text": text}
        self.notes.append(("canh_bao", "kieu_ghep_chua_ho_tro:%s" % rec.get("out", {}).get("id"), kieu))
        return None

    # ------------------------------------------------------------------ nét
    def geometry(self):
        S = self.S
        bycls = defaultdict(list)
        if self.khung:
            # nét khung/khung tên của PDF thay bằng block mẫu: coi như đã tiêu thụ (verify bỏ qua)
            self.consumed_prims.update(id(p) for p in S.prims if p.cls in (C.KHUNG, C.KHUNG_TEN))
        for p in S.prims:
            if id(p) in self.consumed_prims:
                continue
            bycls[p.cls].append(p)
        pseudo_k = self.k0
        for cls, prims in bycls.items():
            layer = self.layer_net.get(cls, self.layer_net[""])
            if layer == self.layer_net[""]:
                self.notes.append(("canh_bao", "net_chua_phan_loai:%s" % cls, "%d nét" % len(prims)))
            g = V.view_geometry(S, {"prims": prims, "k": pseudo_k, "goc": (0.0, S.H)})
            for cls2, gg in g.items():
                lay = self.layer_net.get(cls2, layer)
                base = {"layer": lay, "evidence_level": "scaled", "source_refs": ["pdf:net:%s" % cls2]}
                for x1, y1, x2, y2 in gg["duong_thang"]:
                    if math.hypot(x2 - x1, y2 - y1) < 1e-6:
                        continue
                    self.add(dict(base, type="line", start=[x1, y1], end=[x2, y2]))
                for a in gg["cung"]:
                    self.add(dict(base, type="arc", center=a["tam"], radius=a["r"], start_angle=a["goc_dau"],
                                  end_angle=a["goc_cuoi"]))
                for ci in gg["duong_tron"]:
                    self.add(dict(base, type="circle", center=ci["tam"], radius=ci["r"]))
                for pl in gg["polyline"]:
                    if len(pl) < 2:
                        continue
                    closed = len(pl) > 2 and math.dist(pl[0], pl[-1]) < 1e-6
                    self.add(dict(base, type="polyline", points=pl[:-1] if closed else pl, closed=closed))

    # ------------------------------------------------------------------ chữ
    def texts(self):
        for t in self.S.texts:
            if self.khung and t.cls == "khung_ten":
                self.consumed_texts.add(t.id)
            if t.id in self.consumed_texts or not t.text.strip():
                continue
            layer = self.layer_chu.get(t.cls, self.layer_chu["_mac_dinh"])
            h = t.size * self.cap * self.k0
            e = {"type": "text", "text": t.text, "point": self.M(t.p0), "height": round(h, 4),
                 "rotation": round(self._dir_deg(t.d), 4), "layer": layer, "evidence_level": "known",
                 "source_refs": ["pdf:chu:%s" % (t.cls or "khac")]}
            # font CAD khác font PDF: co/giãn chữ để dòng chữ dài đúng như bản gốc (không tràn khung, không đè nét)
            w = chu.width(t.text, h)
            if w > 0 and t.length > 0:
                f = t.length * self.k0 / w
                if abs(f - 1) > 0.03:
                    e["width_factor"] = round(max(0.4, min(1.6, f)), 3)
            self.add(e)

    # ------------------------------------------------------------------ spec
    def build(self):
        self.dimensions()
        self.geometry()
        self.texts()
        S, res = self.S, self.res
        W, H = S.W, S.H
        paper = _paper_name(W, H)
        tb = {k: v for k, v in S.title.items() if not k.startswith("_")}
        views = []
        for v in S.views:
            b = v["bbox"]
            views.append({"id": "V%s" % v["id"], "name": v["nhan"] or v["loai"],
                          "source_roi": [round(b[0], 2), round(b[1], 2), round(b[2], 2), round(b[3], 2)],
                          "scale_group": scale_str(v["k"]), "ty_le": scale_str(v["k"]),
                          "nguon_ty_le": v["nguon_ty_le_dung"],
                          "measure_factor": round(v["k"] / self.k0, 9)})
        calib = [{"id": "k0", "method": "vector-pdf", "value": self.k0, "units": "mm/mm giấy",
                  "evidence_level": "known" if self.k0_src == "khung_ten" else "scaled",
                  "source_refs": [self.k0_src], "ty_le": scale_str(self.k0)}]
        spec = {
            "schema": "stv.dwg/1.0",
            "metadata": {"title": tb.get("ten") or "PDF %s tr.%d" % (S.pdf_path, S.page_no), "units": "mm",
                         "profile": "hybrid", "kho_giay": paper, "drawing_scale": self.k0,
                         "ty_le": scale_str(self.k0), "nguon": "%s | trang %d" % (S.pdf_path, S.page_no),
                         "title_block": tb, "luong": "W1 pdf_to_spec"} | ({"khung": self.khung} if self.khung else {}),
            "source": {"pdf": S.pdf_path, "page": S.page_no, "kho_giay_mm": [round(W, 2), round(H, 2)],
                       "rotation": S.rot, "frame_mm": [round(x, 2) for x in S.frame],
                       "title_block_mm": [round(x, 2) for x in S.tb],
                       "transform": "model = (x_to·k0, (H − y_to)·k0); k0 = metadata.drawing_scale"},
            "views": views, "calibration": calib, "constraints": [], "layers": [],
            "entities": self.entities,
            "validation": {"required_layers": [], "forbidden_entity_types": []},
        }
        return spec


def _paper_name(W, H, strict=False):
    a, b = sorted((W, H))
    for name, (x, y) in {"A4": (210, 297), "A3": (297, 420), "A2": (420, 594), "A1": (594, 841),
                         "A0": (841, 1189)}.items():
        if abs(a - x) < 6 and abs(b - y) < 6:
            return name
    if strict:
        return None
    return "A3" if b <= 450 else "A1"


def build_spec(S, res, k0=None, khung_mau=False):
    """(spec, builder) – builder.notes và builder.consumed_* dùng cho báo cáo. khung_mau: thay khung/khung tên
    của PDF bằng block khung mẫu có thuộc tính."""
    b = Builder(S, res, k0, khung_mau)
    spec = b.build()
    S._consumed_prims = b.consumed_prims      # verify.py bỏ các nét này khi chồng hình
    return spec, b
