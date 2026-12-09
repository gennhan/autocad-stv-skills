# -*- coding: utf-8 -*-
"""Vector hóa ảnh bản vẽ đã nắn (hệ tờ, s px/mm, y xuống).

1. Chữ: thành phần liên thông nhỏ, gom thành dòng (ngang, rồi đứng) → vùng chữ để agent đọc; bị loại khỏi bước vẽ nét.
2. Nét ngang/đứng: mở hình thái học bằng thanh dài ≥ 1,5 mm → dải; mỗi dải → đoạn thẳng tâm + bề dày. Gộp đoạn thẳng
   hàng hở < 0,6 mm (nét đứt quãng do scan); chuỗi gạch đều → nét đứt (khuất) hoặc gạch dài (tâm).
3. Phần còn lại: đường tròn/cung (Hough + kiểm mực dọc chu vi), đoạn xiên (Hough trên xương), gạch mặt cắt (đoạn
   xiên mảnh song song dày đặc).
4. Đậm/mảnh: tách hai nhóm bề dày; nét nằm trên khung trong hoặc trong khung tên → Khung ten.
Tọa độ trả về theo mm tờ (x phải, y xuống)."""
import math
from collections import defaultdict

import cv2
import numpy as np


def _cc(mask):
    n, lab, st, cen = cv2.connectedComponentsWithStats(mask, connectivity=8)
    return n, lab, st, cen


def _skeleton(mask):
    """Xương hình thái học (chỉ OpenCV): hợp các (erode^k − open(erode^k))."""
    skel = np.zeros_like(mask)
    el = cv2.getStructuringElement(cv2.MORPH_CROSS, (3, 3))
    img = mask.copy()
    for _ in range(40):
        er = cv2.erode(img, el)
        op = cv2.dilate(er, el)
        skel |= cv2.subtract(img, op)
        img = er
        if not img.any():
            break
    return skel


# ---------------------------------------------------------------- chữ

def _line_like(ys, xs, s, min_len_mm=4.0):
    """Thành phần mảnh-dài (gạch mặt cắt, đường dẫn, nét xiên) – không phải chữ."""
    if len(xs) < 5:
        return False
    pts = np.column_stack([xs, ys]).astype(np.float64)
    pts -= pts.mean(0)
    ev = np.linalg.eigvalsh(np.cov(pts.T))
    major, minor = math.sqrt(max(ev[1], 0)) * math.sqrt(12), math.sqrt(max(ev[0], 0))
    return major > min_len_mm * s and minor < 0.25 * s


def _dash_components(st, n, s):
    """Chỉ số thành phần là gạch của nét đứt: mảnh, dài 1,5–15 mm, nằm ngang/đứng, ≥ 3 cái thẳng hàng cách
    0,4–5 mm – không phải chữ."""
    hz, vt = defaultdict(list), defaultdict(list)
    for i in range(1, n):
        x, y, w, h, a = st[i]
        if 1.5 * s <= w <= 15 * s and h <= 0.9 * s:
            hz[int(round((y + h / 2) / (0.4 * s)))].append((x, x + w, i))
        elif 1.5 * s <= h <= 15 * s and w <= 0.9 * s:
            vt[int(round((x + w / 2) / (0.4 * s)))].append((y, y + h, i))
    out = set()
    for groups in (hz, vt):
        for key in list(groups):
            segs = sorted(groups[key] + groups.get(key + 1, []))
            chain = [segs[0]] if segs else []
            for sg in segs[1:]:
                if 0.4 * s <= sg[0] - chain[-1][1] <= 5 * s:
                    chain.append(sg)
                else:
                    if len(chain) >= 3:
                        out.update(c[2] for c in chain)
                    chain = [sg]
            if len(chain) >= 3:
                out.update(c[2] for c in chain)
    return out


def text_regions(ink, s, line_mask):
    """Vùng chữ [(x0, y0, x1, y1, xoay_độ)] (mm) + mặt nạ mực chữ. line_mask: nét rất dài (≥ 6 mm)."""
    rest = cv2.bitwise_and(ink, cv2.bitwise_not(cv2.dilate(line_mask, np.ones((3, 3), np.uint8))))
    n, lab, st, _ = _cc(rest)
    keep = np.zeros_like(ink)
    dashes = _dash_components(st, n, s)
    for i in range(1, n):
        x, y, w, h, a = st[i]
        if a < 0.15 * s * s or w > 9 * s or h > 9 * s or i in dashes:
            continue
        ys, xs = np.nonzero(lab[y:y + h, x:x + w] == i)
        if _line_like(ys, xs, s):
            continue
        keep[y:y + h, x:x + w][lab[y:y + h, x:x + w] == i] = 255
    regions = []
    used = np.zeros_like(keep)
    for rot, kern in ((0, (int(1.4 * s) | 1, int(0.5 * s) | 1)), (90, (int(0.5 * s) | 1, int(1.4 * s) | 1))):
        src = cv2.bitwise_and(keep, cv2.bitwise_not(used))
        grp = cv2.dilate(src, cv2.getStructuringElement(cv2.MORPH_RECT, kern))
        m, glab, gst, _ = _cc(grp)
        for j in range(1, m):
            x, y, w, h, a = gst[j]
            long_, short = (w, h) if rot == 0 else (h, w)
            if not (1.5 * s <= short <= 8.5 * s) or long_ < short * (1.4 if rot == 90 else 0.6):
                continue
            ink_in = src[y:y + h, x:x + w]
            if int(ink_in.sum()) < 255 * 0.6 * s * s:
                continue
            used[y:y + h, x:x + w] |= ink_in
            regions.append((x / s, y / s, (x + w) / s, (y + h) / s, rot))
    return _merge_regions(regions), used


def _merge_regions(regions):
    """Gộp vùng chữ cùng dòng (chồng ≥ 60 % chiều cao, khe < 0,9 × chiều cao) – chữ lớn có khoảng cách từ rộng.
    Gộp cả hai nửa trên/dưới của một dòng chữ bị nét dài cắt ngang (nét bị xóa trước khi tìm chữ để lại khe mảnh):
    chồng ≥ 60 % bề ngang, khe dọc < 0,3 × chiều cao lớn hơn."""
    out = [list(r) for r in regions]
    changed = True
    while changed:
        changed = False
        for i in range(len(out)):
            for j in range(i + 1, len(out)):
                a, b = out[i], out[j]
                if a[4] != b[4]:
                    continue
                ax0, ay0, ax1, ay1 = (a[0], a[1], a[2], a[3]) if a[4] == 0 else (a[1], a[0], a[3], a[2])
                bx0, by0, bx1, by1 = (b[0], b[1], b[2], b[3]) if b[4] == 0 else (b[1], b[0], b[3], b[2])
                ha, hb = ay1 - ay0, by1 - by0
                ov = min(ay1, by1) - max(ay0, by0)
                gap = max(ax0, bx0) - min(ax1, bx1)
                wa, wb = ax1 - ax0, bx1 - bx0
                hov = min(ax1, bx1) - max(ax0, bx0)
                vgap = max(ay0, by0) - min(ay1, by1)
                same_line = ov >= 0.6 * min(ha, hb) and gap < 0.9 * max(ha, hb)
                split = hov >= 0.6 * min(wa, wb) and -0.1 * max(ha, hb) <= vgap < 0.3 * max(ha, hb)
                if same_line or split:
                    out[i] = [min(a[0], b[0]), min(a[1], b[1]), max(a[2], b[2]), max(a[3], b[3]), a[4]]
                    out.pop(j)
                    changed = True
                    break
            if changed:
                break
    return [tuple(r) for r in out]


# ---------------------------------------------------------------- nét ngang / đứng

def _bands(mask, s, horizontal):
    """Dải nét ngang (hoặc đứng) → [(tọa độ tâm, đầu, cuối, bề dày)] (px)."""
    n, lab, st, _ = _cc(mask)
    out = []
    for i in range(1, n):
        x, y, w, h, a = st[i]
        if horizontal:
            length, thick = w, a / max(w, 1)
            ys, xs = np.nonzero(lab[y:y + h, x:x + w] == i)
            out.append((y + ys.mean(), x, x + w - 1, thick))
        else:
            length, thick = h, a / max(h, 1)
            ys, xs = np.nonzero(lab[y:y + h, x:x + w] == i)
            out.append((x + xs.mean(), y, y + h - 1, thick))
    return out


def _merge_runs(bands, s):
    """Gộp đoạn thẳng hàng → đoạn liền hoặc chuỗi gạch. Trả [(c, a, b, dày, kiểu)] kiểu: lien | khuat | tam."""
    by_line = defaultdict(list)
    for c, a, b, t in bands:
        by_line[int(round(c / max(1.0, 0.35 * s)))].append((c, a, b, t))
    out = []
    for key in sorted(by_line):
        segs = sorted(by_line[key] + by_line.get(key + 1, [])[:0], key=lambda z: z[1])
        run = [segs[0]]
        groups = []
        for sg in segs[1:]:
            gap = sg[1] - run[-1][2]
            if gap <= 4.0 * s:
                run.append(sg)
            else:
                groups.append(run)
                run = [sg]
        groups.append(run)
        for g in groups:
            c = float(np.mean([z[0] for z in g]))
            t = float(np.median([z[3] for z in g]))
            dashes = [z[2] - z[1] for z in g]
            gaps = [g[i + 1][1] - g[i][2] for i in range(len(g) - 1)]
            big_gaps = [x for x in gaps if x > 0.6 * s]
            if len(g) >= 3 and len(big_gaps) >= 2 and all(d < 30 * s for d in dashes):
                kind = "tam" if np.median(dashes) >= 9 * s else "khuat"
                out.append((c, g[0][1], g[-1][2], t, kind))
            else:
                # tách lại theo khe lớn (> 0,6 mm) nếu không phải chuỗi gạch
                cur = [g[0]]
                for sg in g[1:]:
                    if sg[1] - cur[-1][2] > 0.6 * s:
                        out.append((float(np.mean([z[0] for z in cur])), cur[0][1], cur[-1][2],
                                    float(np.median([z[3] for z in cur])), "lien"))
                        cur = [sg]
                    else:
                        cur.append(sg)
                out.append((float(np.mean([z[0] for z in cur])), cur[0][1], cur[-1][2],
                            float(np.median([z[3] for z in cur])), "lien"))
    return out


# ---------------------------------------------------------------- tròn / cung / xiên

def _ring_cover(mask, cx, cy, r):
    h, w = mask.shape
    n = max(64, int(2 * math.pi * r / 1.5))
    ang = np.linspace(0, 2 * math.pi, n, endpoint=False)
    xs = np.clip(np.round(cx + r * np.cos(ang)).astype(int), 0, w - 1)
    ys = np.clip(np.round(cy + r * np.sin(ang)).astype(int), 0, h - 1)
    return float((mask[ys, xs] > 0).mean())


def find_circles(ink, s):
    """Đường tròn đủ vòng: ứng viên HOUGH_GRADIENT_ALT, giữ khi mực phủ ≥ 85 % chu vi và vòng trong/ngoài cách
    0,8 mm thưa mực (loại ứng viên giả trong vùng dày). Trả [(cx, cy, r)] px."""
    blur = cv2.GaussianBlur(ink, (0, 0), 1.5)
    c = cv2.HoughCircles(blur, cv2.HOUGH_GRADIENT_ALT, dp=1.5, minDist=0.5 * s, param1=300, param2=0.85,
                         minRadius=int(0.8 * s), maxRadius=int(150 * s))
    if c is None:
        return []
    dil = cv2.dilate(ink, np.ones((5, 5), np.uint8))
    out = []
    for cx, cy, r in sorted(c.reshape(-1, 3), key=lambda z: -z[2]):
        off = 0.6 * s                           # quá nửa bề dày nét; vòng đồng tâm cách ≥ 1 mm vẫn qua
        if _ring_cover(dil, cx, cy, r) < 0.85:
            continue
        if _ring_cover(ink, cx, cy, r + off) > 0.6 or (r > 2 * off and _ring_cover(ink, cx, cy, r - off) > 0.6):
            continue
        if any(math.hypot(cx - o[0], cy - o[1]) < 0.3 * s and abs(r - o[2]) < 0.3 * s for o in out):
            continue
        out.append((float(cx), float(cy), float(r)))
    return out


def _curves(rest, s):
    """Thành phần còn lại (sau khi bỏ nét ngang/đứng, chữ) → đoạn xiên, cung/đường tròn (khớp trên xương),
    còn lại thì Hough đoạn thẳng. Trả (lines [(x1,y1,x2,y2,góc)], circles [(cx,cy,r)], arcs [(cx,cy,r,a0,a1)]) px."""
    from pdf.geom import fit_circle
    skel = _skeleton(rest)
    n, lab, st, _ = _cc(cv2.dilate(rest, np.ones((3, 3), np.uint8)))
    lines, arcs, leftovers = [], [], np.zeros_like(rest)
    for i in range(1, n):
        x, y, w, h, a = st[i]
        if max(w, h) < 0.8 * s:
            continue
        sub = (lab[y:y + h, x:x + w] == i) & (skel[y:y + h, x:x + w] > 0)
        ys, xs = np.nonzero(sub)
        if len(xs) < 6:
            continue
        P = np.column_stack([xs + x, ys + y]).astype(np.float64)
        c0 = P.mean(0)
        ev, evec = np.linalg.eigh(np.cov((P - c0).T))
        if math.sqrt(max(ev[0], 0)) < 0.15 * s:                 # thẳng
            d = evec[:, 1]
            tproj = (P - c0) @ d
            p1, p2 = c0 + d * tproj.min(), c0 + d * tproj.max()
            ang = math.degrees(math.atan2(p2[1] - p1[1], p2[0] - p1[0])) % 180
            lines.append((p1[0], p1[1], p2[0], p2[1], ang))
            continue
        fc = fit_circle(P)
        if fc and fc[3] < max(0.3 * s, 0.03 * fc[2]) and 0.5 * s <= fc[2] <= 300 * s:
            cx, cy, r = fc[0], fc[1], fc[2]
            angs = np.sort(np.degrees(np.arctan2(P[:, 1] - cy, P[:, 0] - cx)) % 360)
            gaps = np.diff(np.concatenate([angs, angs[:1] + 360]))
            k = int(np.argmax(gaps))
            span = 360 - gaps[k]
            if span >= 25:
                a0 = angs[(k + 1) % len(angs)]
                arcs.append([cx, cy, r, a0, a0 + span])
                continue
        leftovers[y:y + h, x:x + w] |= (sub * 255).astype(np.uint8)
    hl = cv2.HoughLinesP(leftovers, 1, np.pi / 360, threshold=int(1.0 * s), minLineLength=int(1.5 * s),
                         maxLineGap=int(0.5 * s))
    if hl is not None:
        for x1, y1, x2, y2 in hl.reshape(-1, 4):
            lines.append((float(x1), float(y1), float(x2), float(y2),
                          math.degrees(math.atan2(y2 - y1, x2 - x1)) % 180))
    # gộp cung cùng tâm/bán kính; phủ ≥ 330° → đường tròn
    groups = []
    for a in arcs:
        for g in groups:
            if math.hypot(g[0][0] - a[0], g[0][1] - a[1]) < 0.4 * s and abs(g[0][2] - a[2]) < 0.4 * s:
                g.append(a)
                break
        else:
            groups.append([a])
    circles, arcs_out, dashed = [], [], []
    for g in groups:
        cover = np.zeros(360, bool)
        for _, _, _, a0, a1 in g:
            idx = np.arange(int(a0), int(math.ceil(a1))) % 360
            cover[idx] = True
        cx = float(np.mean([a[0] for a in g]))
        cy = float(np.mean([a[1] for a in g]))
        r = float(np.mean([a[2] for a in g]))
        if cover.mean() >= 330 / 360:
            circles.append((cx, cy, r))
        elif len(g) >= 4 and cover.mean() >= 0.5:
            dashed.append((cx, cy, r))         # nhiều cung rời cùng tâm: đường tròn nét chấm gạch (vòng tâm lỗ)
        else:
            arcs_out.extend((a[0], a[1], a[2], a[3], a[4]) for a in g)
    return lines, circles, arcs_out, dashed


def _seg_dist(l, px, py):
    x1, y1, x2, y2 = l[:4]
    vx, vy = x2 - x1, y2 - y1
    L2 = vx * vx + vy * vy or 1.0
    t = max(0.0, min(1.0, ((px - x1) * vx + (py - y1) * vy) / L2))
    return math.hypot(px - (x1 + t * vx), py - (y1 + t * vy))


# ---------------------------------------------------------------- tổng hợp

def trace(ink, s, frame_mm=None, title_mm=None, not_text=()):
    """→ dict: lines [(x1,y1,x2,y2,bề dày mm, kiểu, lớp)], circles, arcs, text_regions, stats (mm, y xuống).
    not_text: hộp (x0, y0, x1, y1) mm mà agent đã xác định KHÔNG phải chữ (ghi "" trong chu.json) – mực trong đó
    trả lại cho bước đồ nét thay vì bị loại cùng vùng chữ."""
    # đường tròn trước: vòng lớn (r ≥ 3 mm) xóa khỏi mực rồi mới tìm chữ (vòng bị đường tâm cắt thành cung nhỏ dễ
    # bị nhận là chữ); vòng nhỏ nằm trong vùng chữ là chữ O/0, ngoài vùng chữ là lỗ
    circles_all = find_circles(ink, s)
    ink2 = ink.copy()
    big = [c for c in circles_all if c[2] >= 3 * s]
    for cx, cy, r in big:
        cv2.circle(ink2, (int(round(cx)), int(round(cy))), int(round(r)), 0, max(4, int(1.0 * s)))
    kl6 = max(9, int(6 * s))
    very_long = cv2.bitwise_or(
        cv2.morphologyEx(ink2, cv2.MORPH_OPEN, cv2.getStructuringElement(cv2.MORPH_RECT, (kl6, 1))),
        cv2.morphologyEx(ink2, cv2.MORPH_OPEN, cv2.getStructuringElement(cv2.MORPH_RECT, (1, kl6))))
    regions, text_ink = text_regions(ink2, s, very_long)
    restored = 0
    for bx0, by0, bx1, by1 in not_text:
        hit = [r for r in regions if r[0] < bx1 and r[2] > bx0 and r[1] < by1 and r[3] > by0
               and (min(r[2], bx1) - max(r[0], bx0)) * (min(r[3], by1) - max(r[1], by0))
               >= 0.5 * (r[2] - r[0]) * (r[3] - r[1])]
        regions = [r for r in regions if r not in hit]
        X0, Y0 = max(0, int(bx0 * s) - 2), max(0, int(by0 * s) - 2)
        X1, Y1 = int(bx1 * s) + 3, int(by1 * s) + 3
        text_ink[Y0:Y1, X0:X1] = 0
        restored += 1 if hit else 0
    small = [c for c in circles_all if c[2] < 3 * s and not any(
        x0 * s <= c[0] <= x1 * s and y0 * s <= c[1] <= y1 * s for x0, y0, x1, y1, _ in regions)]
    full_circles = big + small
    no_text = cv2.bitwise_and(ink2, cv2.bitwise_not(cv2.dilate(text_ink, np.ones((3, 3), np.uint8))))
    for cx, cy, r in small:
        cv2.circle(no_text, (int(round(cx)), int(round(cy))), int(round(r)), 0, max(4, int(1.0 * s)))
    kl = max(5, int(1.5 * s))
    hor = cv2.morphologyEx(no_text, cv2.MORPH_OPEN, cv2.getStructuringElement(cv2.MORPH_RECT, (kl, 1)))
    ver = cv2.morphologyEx(no_text, cv2.MORPH_OPEN, cv2.getStructuringElement(cv2.MORPH_RECT, (1, kl)))
    H = _merge_runs(_bands(hor, s, True), s)
    V = _merge_runs(_bands(ver, s, False), s)
    rest = cv2.bitwise_and(no_text, cv2.bitwise_not(cv2.dilate(cv2.bitwise_or(hor, ver), np.ones((5, 5), np.uint8))))
    rest = cv2.morphologyEx(rest, cv2.MORPH_OPEN, np.ones((2, 2), np.uint8))
    diag, circ_px, arc_px, dashed_px = _curves(rest, s)
    circ_px = full_circles + circ_px
    diag = [d for d in diag if min(d[4], 180 - d[4]) >= 3 and abs(d[4] - 90) >= 3]
    diag = _merge_collinear(diag, s)

    widths = [t for *_, t, k in H + V if k == "lien"]
    thr = _thick_threshold(widths) if widths else 1.5
    lines = []
    for c, a, b, t, kind in H:
        lines.append((a / s, c / s, b / s, c / s, t / s, kind))
    for c, a, b, t, kind in V:
        lines.append((c / s, a / s, c / s, b / s, t / s, kind))
    hatch = _hatch_flags(diag, s)
    for (x1, y1, x2, y2, ang), is_h in zip(diag, hatch):
        lines.append((x1 / s, y1 / s, x2 / s, y2 / s, 0.0, "gach" if is_h else "xien"))
    out_lines = []
    for x1, y1, x2, y2, t, kind in lines:
        if kind == "khuat":
            cls = "khuat"
        elif kind == "tam":
            cls = "duong_tam"
        elif kind == "gach":
            cls = "gach_mat_cat"
        elif kind == "xien":
            cls = "manh_lien"
        else:
            cls = "thay" if t * s >= thr else "manh_lien"
        if _on_frame((x1, y1, x2, y2), frame_mm, title_mm):
            cls = "khung_ten"
        out_lines.append((round(x1, 3), round(y1, 3), round(x2, 3), round(y2, 3), round(t, 3), cls))
    circles = [(round(cx / s, 3), round(cy / s, 3), round(r / s, 3)) for cx, cy, r in circ_px]
    arcs = [(round(cx / s, 3), round(cy / s, 3), round(r / s, 3), round(a0, 2), round(a1, 2))
            for cx, cy, r, a0, a1 in arc_px]
    center_circles = [(round(cx / s, 3), round(cy / s, 3), round(r / s, 3)) for cx, cy, r in dashed_px]
    return {"lines": out_lines, "circles": circles, "arcs": arcs, "center_circles": center_circles,
            "text_regions": regions,
            "stats": {"nguong_dam_mm": round(thr / s, 3), "so_net_ngang": len(H), "so_net_dung": len(V),
                      "so_net_xien": len(diag), "so_gach_mat_cat": int(sum(hatch)), "so_tron": len(circles),
                      "so_cung": len(arcs), "so_tron_tam": len(center_circles), "so_vung_chu": len(regions),
                      "vung_tra_lai_net": restored}}


def _thick_threshold(widths):
    """Ngưỡng bề dày (px) tách đậm/mảnh: khe lớn nhất giữa hai cụm (Otsu một chiều)."""
    w = np.sort(np.asarray(widths, float))
    if len(w) < 4 or w[-1] / max(w[0], 1e-6) < 1.3:
        return w[-1] + 1 if len(w) else 1.0
    best, thr = -1, w[len(w) // 2]
    for i in range(1, len(w)):
        a, b = w[:i], w[i:]
        v = len(a) * len(b) * (a.mean() - b.mean()) ** 2
        if v > best:
            best, thr = v, (w[i - 1] + w[i]) / 2
    return thr


def _perp(l, px, py):
    """Khoảng cách từ điểm tới ĐƯỜNG THẲNG chứa đoạn l (không kẹp vào đoạn)."""
    x1, y1, x2, y2 = l[:4]
    L = math.hypot(x2 - x1, y2 - y1) or 1.0
    return abs((px - x1) * (y2 - y1) - (py - y1) * (x2 - x1)) / L


def _merge_collinear(diag, s, ang=2.0, tol_mm=0.4, gap_mm=2.5):
    """Gộp đoạn xiên thẳng hàng (cùng góc ±ang°, lệch pháp tuyến ≤ tol_mm, hở ≤ gap_mm): đường dẫn/nét xiên bị nét
    khác cắt qua (nét đứt, đường tâm, viền) vỡ thành nhiều khúc. Gạch mặt cắt song song nhưng lệch pháp tuyến nên
    không bị gộp."""
    segs = [list(d) for d in diag]
    changed = True
    while changed:
        changed = False
        for i in range(len(segs)):
            a = segs[i]
            L = math.hypot(a[2] - a[0], a[3] - a[1])
            if L < 1e-9:
                continue
            ux, uy = (a[2] - a[0]) / L, (a[3] - a[1]) / L
            for j in range(i + 1, len(segs)):
                b = segs[j]
                da = abs(a[4] - b[4]) % 180
                if min(da, 180 - da) > ang:
                    continue
                if max(_perp(a, b[0], b[1]), _perp(a, b[2], b[3])) > tol_mm * s:
                    continue
                tb = sorted(((b[0] - a[0]) * ux + (b[1] - a[1]) * uy, (b[2] - a[0]) * ux + (b[3] - a[1]) * uy))
                if tb[0] > L + gap_mm * s or tb[1] < -gap_mm * s:
                    continue
                # đoạn mới nối hai đầu xa nhất (phương lấy theo cả hai khúc, không giữ phương của khúc đầu)
                pts = [(a[0], a[1]), (a[2], a[3]), (b[0], b[1]), (b[2], b[3])]
                p, q = max(((p, q) for p in pts for q in pts), key=lambda pq: math.dist(*pq))
                deg = math.degrees(math.atan2(q[1] - p[1], q[0] - p[0])) % 180
                segs[i] = [p[0], p[1], q[0], q[1], deg]
                segs.pop(j)
                changed = True
                break
            if changed:
                break
    return [tuple(x) for x in segs]


def _hatch_flags(diag, s):
    """Đoạn xiên thuộc gạch mặt cắt: có ≥ 2 đoạn khác cùng góc (±2°) cách nhau 1–6 mm theo pháp tuyến (đoạn thẳng
    hàng – khúc của cùng một nét – không tính)."""
    flags = []
    for i, a in enumerate(diag):
        cnt = 0
        for j, b in enumerate(diag):
            if i == j or abs(a[4] - b[4]) > 2:
                continue
            d = _perp(a, (b[0] + b[2]) / 2, (b[1] + b[3]) / 2)
            if 0.8 * s <= d <= 6 * s:
                cnt += 1
        flags.append(cnt >= 2)
    return flags


def _on_frame(seg, frame_mm, title_mm, tol=0.8):
    x1, y1, x2, y2 = seg
    if frame_mm:
        fx0, fy0, fx1, fy1 = frame_mm
        if (abs(y1 - y2) < tol and (abs(y1 - fy0) < tol or abs(y1 - fy1) < tol)) or \
                (abs(x1 - x2) < tol and (abs(x1 - fx0) < tol or abs(x1 - fx1) < tol)):
            return True
    if title_mm:
        tx0, ty0, tx1, ty1 = title_mm
        if min(x1, x2) >= tx0 - tol and max(x1, x2) <= tx1 + tol and min(y1, y2) >= ty0 - tol and \
                max(y1, y2) <= ty1 + tol:
            return True
    return False
