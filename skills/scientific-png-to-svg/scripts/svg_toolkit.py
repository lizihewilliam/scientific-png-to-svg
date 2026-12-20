#!/usr/bin/env python3
"""
Portable toolkit for converting scientific PNG illustrations into
pure-vector, semantically grouped, PowerPoint-native editable SVGs.

Dependencies: numpy, opencv-python (cv2), Pillow (PIL), standard library.
"""

import argparse
import math
import re
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

import cv2
import numpy as np
from PIL import Image


# ---------------------------------------------------------------------------
# Geometry & Bezier Utilities (PPT-native: M, L, C, Z only; zero transforms)
# ---------------------------------------------------------------------------

def contour_to_bezier_d(pts: np.ndarray, tension: float = 0.22) -> str:
    """Fit a smooth closed Catmull-Rom cubic Bezier path to 2D polygon points."""
    n = len(pts)
    if n < 3:
        return ""
    parts = [f"M{pts[0, 0]:.1f},{pts[0, 1]:.1f}"]
    for i in range(n):
        p0 = pts[(i - 1) % n]
        p1 = pts[i]
        p2 = pts[(i + 1) % n]
        p3 = pts[(i + 2) % n]
        v1, v2, v3 = p1 - p0, p2 - p1, p3 - p2
        l1 = np.linalg.norm(v1) + 1e-6
        l2 = np.linalg.norm(v2) + 1e-6
        l3 = np.linalg.norm(v3) + 1e-6
        cos1 = float(np.clip(np.dot(v1, v2) / (l1 * l2), -1.0, 1.0))
        cos2 = float(np.clip(np.dot(v2, v3) / (l2 * l3), -1.0, 1.0))
        t1 = tension * (0.5 + 0.5 * cos1) if cos1 > -0.3 else 0.0
        t2 = tension * (0.5 + 0.5 * cos2) if cos2 > -0.3 else 0.0
        c1 = p1 + (p2 - p0) * t1
        c2 = p2 - (p3 - p1) * t2
        parts.append(
            f"C{c1[0]:.1f},{c1[1]:.1f} {c2[0]:.1f},{c2[1]:.1f} {p2[0]:.1f},{p2[1]:.1f}"
        )
    parts.append("Z")
    return " ".join(parts)


def rotated_rrect_path(
    cx: float,
    cy: float,
    x0: float,
    y0: float,
    w: float,
    h: float,
    r: float,
    angle_deg: float,
) -> str:
    """Return a pre-baked rotated rounded-rectangle path (no SVG transform or A arc)."""
    rad = math.radians(angle_deg)
    ca, sa = math.cos(rad), math.sin(rad)

    def tf(x: float, y: float) -> str:
        return f"{cx + x * ca - y * sa:.1f},{cy + x * sa + y * ca:.1f}"

    r = min(r, w / 2.0, h / 2.0)
    k = r * 0.55228475
    x1, y1 = x0 + w, y0 + h
    return " ".join(
        [
            f"M{tf(x0 + r, y0)}",
            f"L{tf(x1 - r, y0)}",
            f"C{tf(x1 - r + k, y0)} {tf(x1, y0 + r - k)} {tf(x1, y0 + r)}",
            f"L{tf(x1, y1 - r)}",
            f"C{tf(x1, y1 - r + k)} {tf(x1 - r + k, y1)} {tf(x1 - r, y1)}",
            f"L{tf(x0 + r, y1)}",
            f"C{tf(x0 + r - k, y1)} {tf(x0, y1 - r + k)} {tf(x0, y1 - r)}",
            f"L{tf(x0, y0 + r)}",
            f"C{tf(x0, y0 + r - k)} {tf(x0 + r - k, y0)} {tf(x0 + r, y0)}",
            "Z",
        ]
    )


def mask_to_svg_path_d(
    mask_u8: np.ndarray,
    offset_x: float = 0.0,
    offset_y: float = 0.0,
    scale: float = 1.0,
    tx: float = 0.0,
    ty: float = 0.0,
    epsilon: float = 1.8,
    min_area: float = 25.0,
    upscale: int = 2,
) -> str:
    """Convert a binary uint8 mask to baked-coordinate cubic Bezier SVG path data."""
    if mask_u8.max() == 0:
        return ""
    pad = 2
    m = cv2.copyMakeBorder(mask_u8, pad, pad, pad, pad, cv2.BORDER_CONSTANT, value=0)
    if upscale > 1:
        m = cv2.resize(
            m, (m.shape[1] * upscale, m.shape[0] * upscale), interpolation=cv2.INTER_LINEAR
        )
        m = cv2.GaussianBlur(m, (3, 3), 0.8)
        _, m = cv2.threshold(m, 127, 255, cv2.THRESH_BINARY)

    contours, _ = cv2.findContours(m, cv2.RETR_CCOMP, cv2.CHAIN_APPROX_NONE)
    subpaths = []
    area_thresh = min_area * (upscale ** 2)
    eps = epsilon * upscale
    for cnt in contours:
        if cv2.contourArea(cnt) < area_thresh:
            continue
        approx = cv2.approxPolyDP(cnt, eps, True)
        if len(approx) < 3:
            continue
        pts = approx.reshape(-1, 2).astype(np.float64) / upscale - pad
        pts[:, 0] = (pts[:, 0] + offset_x) * scale + tx
        pts[:, 1] = (pts[:, 1] + offset_y) * scale + ty
        d = contour_to_bezier_d(pts)
        if d:
            subpaths.append(d)
    return " ".join(subpaths)


def rgb_to_hex(rgb) -> str:
    return "#{:02X}{:02X}{:02X}".format(
        int(round(float(rgb[0]))),
        int(round(float(rgb[1]))),
        int(round(float(rgb[2]))),
    )


def hex_luminance(hex_color: str) -> float:
    h = hex_color.lstrip("#")
    r, g, b = int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)
    return 0.299 * r + 0.587 * g + 0.114 * b


# ---------------------------------------------------------------------------
# Subcommand 1: inspect (Connected Components Audit)
# ---------------------------------------------------------------------------

def cmd_inspect(args):
    img = np.array(Image.open(args.input).convert("RGBA"))
    h, w = img.shape[:2]
    alpha_bin = (img[:, :, 3] > args.alpha_thresh).astype(np.uint8)
    n, _, stats, centroids = cv2.connectedComponentsWithStats(alpha_bin)
    print(f"Image: {args.input} ({w}x{h}), alpha_thresh={args.alpha_thresh}")
    print(f"{'ID':>4}  {'X':>5} {'Y':>5} {'W':>5} {'H':>5}  {'CX':>6} {'CY':>6}  {'Area':>9}")
    kept = 0
    for i in range(1, n):
        x, y, cw, ch, area = stats[i]
        if area < args.min_area:
            continue
        cx, cy = centroids[i]
        print(f"{i:4d}  {x:5d} {y:5d} {cw:5d} {ch:5d}  {cx:6.1f} {cy:6.1f}  {area:9d}")
        kept += 1
    print(f"Total components >= {args.min_area}px: {kept}")


# ---------------------------------------------------------------------------
# Subcommand 2: vectorize (LAB K-means + Catmull-Rom Baked Vectorization)
# ---------------------------------------------------------------------------

def vectorize_rgba_mask(
    img_rgba: np.ndarray,
    region_mask: np.ndarray,
    n_colors: int = 6,
    dark_lum: float = 128.0,
    alpha_thresh: int = 70,
    scale: float = 1.0,
    tx: float = 0.0,
    ty: float = 0.0,
    epsilon: float = 1.8,
    min_area: float = 25.0,
    upscale: int = 2,
):
    """Vectorize an isolated RGBA region into layered (hex_color, path_d) tuples."""
    h, w = img_rgba.shape[:2]
    ys, xs = np.where((region_mask > 0) & (img_rgba[:, :, 3] > alpha_thresh))
    if len(xs) == 0:
        return []

    x1, x2 = max(0, int(xs.min()) - 4), min(w, int(xs.max()) + 5)
    y1, y2 = max(0, int(ys.min()) - 4), min(h, int(ys.max()) + 5)
    sub_rgb = img_rgba[y1:y2, x1:x2, :3]
    sub_a = img_rgba[y1:y2, x1:x2, 3]
    sub_m = (region_mask[y1:y2, x1:x2] > 0) & (sub_a > alpha_thresh)

    lum = 0.299 * sub_rgb[:, :, 0] + 0.587 * sub_rgb[:, :, 1] + 0.114 * sub_rgb[:, :, 2]
    dark_m = sub_m & (lum < dark_lum)
    outline_rgb = (
        np.median(sub_rgb[dark_m], axis=0)
        if dark_m.sum() > 25
        else np.array([103.0, 114.0, 133.0])
    )

    paths = []
    d_sil = mask_to_svg_path_d(
        sub_m.astype(np.uint8) * 255,
        offset_x=x1,
        offset_y=y1,
        scale=scale,
        tx=tx,
        ty=ty,
        epsilon=epsilon,
        min_area=min_area,
        upscale=upscale,
    )
    if d_sil:
        paths.append((rgb_to_hex(outline_rgb), d_sil))

    int_m = sub_m & (~dark_m)
    if int_m.sum() > n_colors * 10:
        lab = cv2.cvtColor(sub_rgb, cv2.COLOR_RGB2LAB).astype(np.float32)
        pts_lab = lab[int_m]
        pts_rgb = sub_rgb[int_m].astype(np.float32)
        k_eff = min(n_colors, max(1, len(pts_lab) // 50))
        criteria = (cv2.TERM_CRITERIA_EPS + cv2.TERM_CRITERIA_MAX_ITER, 25, 0.5)
        _, clab, _ = cv2.kmeans(pts_lab, k_eff, None, criteria, 5, cv2.KMEANS_PP_CENTERS)
        clab = clab.flatten()

        clusters = []
        for cid in range(k_eff):
            sel = clab == cid
            if sel.sum() < max(30, int(min_area)):
                continue
            clusters.append((int(sel.sum()), cid, np.median(pts_rgb[sel], axis=0)))
        clusters.sort(key=lambda c: -c[0])

        label_img = np.full(sub_m.shape, -1, dtype=np.int32)
        label_img[int_m] = clab
        kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (3, 3))
        for _, cid, med_rgb in clusters:
            cm = (label_img == cid).astype(np.uint8) * 255
            cm = cv2.morphologyEx(cm, cv2.MORPH_CLOSE, kernel)
            d_c = mask_to_svg_path_d(
                cm,
                offset_x=x1,
                offset_y=y1,
                scale=scale,
                tx=tx,
                ty=ty,
                epsilon=epsilon * 1.05,
                min_area=min_area,
                upscale=upscale,
            )
            if d_c:
                paths.append((rgb_to_hex(med_rgb), d_c))

    if dark_m.sum() > 25:
        d_ink = mask_to_svg_path_d(
            dark_m.astype(np.uint8) * 255,
            offset_x=x1,
            offset_y=y1,
            scale=scale,
            tx=tx,
            ty=ty,
            epsilon=max(1.0, epsilon * 0.8),
            min_area=max(10.0, min_area * 0.5),
            upscale=upscale,
        )
        if d_ink:
            paths.append((rgb_to_hex(outline_rgb), d_ink))

    return paths


def cmd_vectorize(args):
    img = np.array(Image.open(args.input).convert("RGBA"))
    h, w = img.shape[:2]

    if args.component_ids:
        wanted = {int(x.strip()) for x in args.component_ids.split(",") if x.strip()}
        alpha_bin = (img[:, :, 3] > args.alpha_thresh).astype(np.uint8)
        _, labels, _, _ = cv2.connectedComponentsWithStats(alpha_bin)
        region_mask = np.isin(labels, list(wanted)).astype(np.uint8) * 255
    else:
        region_mask = (img[:, :, 3] > args.alpha_thresh).astype(np.uint8) * 255

    ys, xs = np.where(region_mask > 0)
    if len(xs) == 0:
        sys.exit("Error: Empty foreground mask.")
    bx1, bx2 = int(xs.min()), int(xs.max())
    by1, by2 = int(ys.min()), int(ys.max())
    bw, bh = bx2 - bx1 + 1, by2 - by1 + 1

    canvas_w, canvas_h = w, h
    scale, tx, ty = 1.0, 0.0, 0.0
    if args.target_box:
        x_dst, y_dst, w_dst, h_dst = [float(v) for v in args.target_box.split(",")]
        scale = min(w_dst / bw, h_dst / bh)
        tx = x_dst + (w_dst - bw * scale) / 2.0 - bx1 * scale
        ty = y_dst + (h_dst - bh * scale) / 2.0 - by1 * scale
        if args.canvas:
            canvas_w, canvas_h = [int(v) for v in args.canvas.split("x")]

    paths = vectorize_rgba_mask(
        img,
        region_mask,
        n_colors=args.n_colors,
        dark_lum=args.dark_lum,
        alpha_thresh=args.alpha_thresh,
        scale=scale,
        tx=tx,
        ty=ty,
        epsilon=args.epsilon,
        min_area=args.min_area,
        upscale=args.upscale,
    )

    lines = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {canvas_w} {canvas_h}" width="{canvas_w}" height="{canvas_h}">',
        f'  <g id="{args.group_id}">',
        *[f'    <path fill="{c}" fill-rule="evenodd" d="{d}" />' for c, d in paths],
        "  </g>",
        "</svg>",
        "",
    ]
    Path(args.out).write_text("\n".join(lines), encoding="utf-8")
    print(f"Wrote {args.out} ({len(paths)} vector layers, {Path(args.out).stat().st_size / 1024:.1f} KB)")


# ---------------------------------------------------------------------------
# Subcommand 3: remap-palette (Cross-Figure 1-to-1 Palette Lock)
# ---------------------------------------------------------------------------

def extract_group_block(svg_text: str, group_id: str):
    pattern = re.compile(
        rf'(<g\b[^>]*\bid="{re.escape(group_id)}"[^>]*>.*?</g>)', re.DOTALL
    )
    m = pattern.search(svg_text)
    if not m:
        raise ValueError(f'Group id="{group_id}" not found.')
    return m.group(1), m.span(1)


def extract_sorted_fills(block: str):
    fills = sorted(set(re.findall(r'fill="(#[0-9A-Fa-f]{6})"', block)), key=hex_luminance)
    return [c.upper() for c in fills]


def cmd_remap_palette(args):
    ref_text = Path(args.ref_svg).read_text(encoding="utf-8")
    tgt_text = Path(args.target_svg).read_text(encoding="utf-8")

    ref_block, _ = extract_group_block(ref_text, args.ref_group)
    tgt_block, (s_idx, e_idx) = extract_group_block(tgt_text, args.target_group)

    ref_colors = extract_sorted_fills(ref_block)
    tgt_colors = extract_sorted_fills(tgt_block)
    if not ref_colors or not tgt_colors:
        sys.exit("Error: Could not extract hex fills from one of the specified groups.")

    mapping = {}
    for i, tc in enumerate(tgt_colors):
        if len(tgt_colors) == 1:
            rc = ref_colors[0]
        else:
            pos = i * (len(ref_colors) - 1) / (len(tgt_colors) - 1)
            rc = ref_colors[int(round(pos))]
        mapping[tc] = rc

    def repl(match):
        old_hex = match.group(1).upper()
        return f'fill="{mapping.get(old_hex, old_hex)}"'

    new_block = re.sub(r'fill="(#[0-9A-Fa-f]{6})"', repl, tgt_block)
    new_svg = tgt_text[:s_idx] + new_block + tgt_text[e_idx:]
    out_path = Path(args.out or args.target_svg)
    out_path.write_text(new_svg, encoding="utf-8")

    print("Applied 1-to-1 luminance-ranked palette mapping:")
    for k, v in mapping.items():
        print(f"  {k} -> {v}")
    print(f"Saved: {out_path}")


# ---------------------------------------------------------------------------
# Subcommand 4: audit (PowerPoint Convert-to-Shape Compatibility Check)
# ---------------------------------------------------------------------------

def cmd_audit(args):
    text = Path(args.input).read_text(encoding="utf-8")
    issues = []

    if re.search(r"<image\b|data:image/", text, re.IGNORECASE):
        issues.append("FAIL: Embedded raster <image> or base64 data URI detected.")
    if re.search(r'\btransform\s*=', text):
        issues.append("FAIL: SVG transform= attribute detected (bake coordinates instead).")

    d_attrs = re.findall(r'\bd="([^"]+)"', text)
    arc_count = sum(1 for d in d_attrs if re.search(r"[Aa]\s*[-0-9.]", d))
    if arc_count:
        issues.append(f"FAIL: Elliptical arc command (A/a) found in {arc_count} path(s).")

    root = ET.fromstring(text)
    ns = "{http://www.w3.org/2000/svg}"
    top_groups = [el.attrib.get("id", "<unnamed>") for el in root if el.tag in (f"{ns}g", "g")]
    non_groups = [el.tag for el in root if el.tag not in (f"{ns}g", "g", f"{ns}defs", "defs")]
    if non_groups:
        issues.append(f"WARN: Top-level ungrouped elements found: {len(non_groups)}")

    size_kb = Path(args.input).stat().st_size / 1024.0
    print(f"Audit: {args.input} ({size_kb:.1f} KB)")
    print(f"Top-level semantic groups ({len(top_groups)}): {top_groups}")
    if issues:
        for item in issues:
            print(" ", item)
        sys.exit(1 if any(i.startswith("FAIL") for i in issues) else 0)
    print("PASS: 100% pure-vector, zero transforms, zero A-arcs, PPT-native ready.")


# ---------------------------------------------------------------------------
# Subcommand 5: explode (Visual Overlap & Bleed Verification SVG)
# ---------------------------------------------------------------------------

def cmd_explode(args):
    text = Path(args.input).read_text(encoding="utf-8")
    root = ET.fromstring(text)
    vb = root.attrib.get("viewBox", "0 0 1200 1200").split()
    vw, vh = float(vb[2]), float(vb[3])

    ns = "{http://www.w3.org/2000/svg}"
    ET.register_namespace("", "http://www.w3.org/2000/svg")
    groups = [el for el in root if el.tag in (f"{ns}g", "g")]
    cols = max(1, math.ceil(math.sqrt(len(groups))))
    rows = max(1, math.ceil(len(groups) / cols))
    pad = 80.0
    out_w = int(cols * (vw + pad) + pad)
    out_h = int(rows * (vh + pad) + pad)

    parts = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {out_w} {out_h}" width="{out_w}" height="{out_h}">',
    ]
    for idx, g in enumerate(groups):
        r, c = divmod(idx, cols)
        ox = pad + c * (vw + pad)
        oy = pad + r * (vh + pad)
        gid = g.attrib.get("id", f"group_{idx}")
        parts.append(
            f'  <rect x="{ox:.0f}" y="{oy:.0f}" width="{vw:.0f}" height="{vh:.0f}" '
            f'fill="#F4F5FA" stroke="#C0C6D4" stroke-width="4" stroke-dasharray="16,10" />'
        )
        parts.append(
            f'  <text x="{ox + 20:.0f}" y="{oy + 48:.0f}" font-family="sans-serif" '
            f'font-size="36" fill="#4A5568">{gid}</text>'
        )
        g_str = ET.tostring(g, encoding="unicode")
        parts.append(f'  <g transform="translate({ox:.0f},{oy:.0f})">{g_str}</g>')
    parts.append("</svg>")
    Path(args.out).write_text("\n".join(parts) + "\n", encoding="utf-8")
    print(f"Wrote exploded verification SVG ({len(groups)} groups): {args.out}")


# ---------------------------------------------------------------------------
# CLI Entrypoint
# ---------------------------------------------------------------------------

def main():
    parser = argparse.ArgumentParser(description="Scientific PNG to PPT-native SVG toolkit")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_ins = sub.add_parser("inspect", help="Inspect RGBA connected components")
    p_ins.add_argument("input")
    p_ins.add_argument("--alpha-thresh", type=int, default=20)
    p_ins.add_argument("--min-area", type=int, default=50)
    p_ins.set_defaults(func=cmd_inspect)

    p_vec = sub.add_parser("vectorize", help="Vectorize isolated PNG/components into baked SVG")
    p_vec.add_argument("input")
    p_vec.add_argument("--group-id", default="group_subject")
    p_vec.add_argument("--component-ids", default="", help="Comma-separated IDs from inspect")
    p_vec.add_argument("--n-colors", type=int, default=6)
    p_vec.add_argument("--dark-lum", type=float, default=128.0)
    p_vec.add_argument("--alpha-thresh", type=int, default=70)
    p_vec.add_argument("--epsilon", type=float, default=1.8)
    p_vec.add_argument("--min-area", type=float, default=25.0)
    p_vec.add_argument("--upscale", type=int, default=2)
    p_vec.add_argument("--target-box", default="", help="x,y,w,h in target canvas coords")
    p_vec.add_argument("--canvas", default="1200x1200", help="WxH when using --target-box")
    p_vec.add_argument("--out", required=True)
    p_vec.set_defaults(func=cmd_vectorize)

    p_map = sub.add_parser("remap-palette", help="1-to-1 luminance-ranked cross-figure color lock")
    p_map.add_argument("--ref-svg", required=True)
    p_map.add_argument("--ref-group", required=True)
    p_map.add_argument("--target-svg", required=True)
    p_map.add_argument("--target-group", required=True)
    p_map.add_argument("--out", default="")
    p_map.set_defaults(func=cmd_remap_palette)

    p_aud = sub.add_parser("audit", help="Check SVG for PowerPoint Convert-to-Shape compatibility")
    p_aud.add_argument("input")
    p_aud.set_defaults(func=cmd_audit)

    p_exp = sub.add_parser("explode", help="Generate exploded-view SVG to inspect overlaps/bleed")
    p_exp.add_argument("input")
    p_exp.add_argument("--out", required=True)
    p_exp.set_defaults(func=cmd_explode)

    args = parser.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()
