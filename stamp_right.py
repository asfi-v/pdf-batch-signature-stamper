from __future__ import annotations

import argparse
import csv
import io
import sys
from pathlib import Path

try:
    from PIL import Image
except ImportError:
    sys.exit(
        "Missing dependency: Pillow ('PIL').\n"
        "Activate your virtual environment and run: pip install -r requirements.txt"
    )

try:
    import pymupdf
except ImportError:
    sys.exit(
        "Missing dependency: PyMuPDF ('pymupdf').\n"
        "Activate your virtual environment and run: pip install -r requirements.txt"
    )

# A4 dimensions in PDF points (1 pt = 1/72 inch)
A4_SHORT_PT = 595.2756  # 210 mm
A4_LONG_PT = 841.8898   # 297 mm
PT_TO_MM = 25.4 / 72.0

CSV_HEADERS = [
    "file",
    "page",
    "orig_rotation_deg",
    "crop_diff",
    "orig_w_mm",
    "orig_h_mm",
    "orientation",
    "out_w_mm",
    "out_h_mm",
    "sig_w_mm",
    "sig_h_mm",
    "status",
]


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description=(
            "Batch-stamp a signature image onto mixed-size (A4-A0), mixed-orientation PDFs "
            "with automatic white-background removal, rotation baking, and optional A4 normalization."
        )
    )
    parser.add_argument("-i", "--input", type=Path, default=Path("pdfs_in"), help="Input folder (scanned recursively). Default: pdfs_in")
    parser.add_argument("-o", "--output", type=Path, default=Path("pdfs_out"), help="Output folder (originals stay untouched). Default: pdfs_out")
    parser.add_argument("-s", "--signature", type=Path, default=Path("signature.png"), help="Path to signature image (PNG/JPG). Default: signature.png")
    parser.add_argument("--log", type=Path, default=Path("stamp_audit.csv"), help="CSV audit log output path. Default: stamp_audit.csv")

    # Page sizing mode
    parser.add_argument(
        "--normalize-a4",
        action=argparse.BooleanOptionalAction,
        default=True,
        help="Scale every page to A4 while preserving portrait/landscape orientation (use --no-normalize-a4 to keep original dimensions). Default: enabled",
    )

    # Signature sizing
    parser.add_argument("--sig-width-pt", type=float, default=95.0, help="Fixed signature width in PDF points (~33.5 mm). Used unless --sig-width-ratio is set. Default: 95.0")
    parser.add_argument("--sig-width-ratio", type=float, default=None, help="Optional: signature width as a fraction of page width (e.g., 0.11). Recommended with --no-normalize-a4.")
    parser.add_argument("--min-width-pt", type=float, default=45.0, help="Minimum width clamp when using --sig-width-ratio. Default: 45.0")
    parser.add_argument("--max-width-pt", type=float, default=260.0, help="Maximum width clamp when using --sig-width-ratio. Default: 260.0")

    # Signature anchor & margins
    parser.add_argument(
        "--anchor",
        choices=("bottom-right", "center-right", "top-right"),
        default="bottom-right",
        help="Vertical edge anchor along the right side. Default: bottom-right",
    )
    parser.add_argument("--right-margin-pt", type=float, default=110.0, help="Distance from right edge to signature's right edge in points. Default: 110.0")
    parser.add_argument("--y-margin-pt", type=float, default=28.0, help="Distance from bottom edge (bottom-right) or top edge (top-right) in points. Default: 28.0")
    parser.add_argument("--right-margin-ratio", type=float, default=None, help="Optional: right margin as a fraction of page width (overrides --right-margin-pt).")
    parser.add_argument("--y-margin-ratio", type=float, default=None, help="Optional: vertical margin as a fraction of page height (overrides --y-margin-pt).")

    # Background cleanup
    parser.add_argument("--white-threshold", type=int, default=242, help="RGB cutoff (0-255) for converting white/near-white pixels to transparent. Default: 242")
    parser.add_argument("--keep-bg", action="store_true", help="Skip white-background removal (keeps image colors as-is; outer transparent padding is still trimmed).")

    # Safety / preview
    parser.add_argument("--dry-run", action="store_true", help="Inspect page sizes/rotations and write stamp_audit.csv without creating stamped PDFs.")

    args = parser.parse_args()
    if not (0 <= args.white_threshold <= 255):
        parser.error("--white-threshold must be between 0 and 255.")
    if args.sig_width_pt <= 0:
        parser.error("--sig-width-pt must be greater than 0.")
    if args.sig_width_ratio is not None and not (0 < args.sig_width_ratio < 1):
        parser.error("--sig-width-ratio must be between 0 and 1.")
    return args


def prepare_signature(sig_path: Path, remove_bg: bool, threshold: int) -> tuple[bytes, float]:
    """Load signature image, optionally strip near-white background, trim transparent margins."""
    if not sig_path.exists():
        raise FileNotFoundError(f"Signature image not found: {sig_path}")

    with Image.open(sig_path) as raw:
        img = raw.convert("RGBA")

    if remove_bg:
        px = img.load()
        width, height = img.size
        for y in range(height):
            for x in range(width):
                r, g, b, a = px[x, y]
                if a > 0 and r >= threshold and g >= threshold and b >= threshold:
                    px[x, y] = (r, g, b, 0)

    bbox = img.getbbox()
    if bbox is None:
        raise ValueError(
            "Signature image became completely transparent after background removal. "
            "Try raising --white-threshold or pass --keep-bg."
        )

    img = img.crop(bbox)
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue(), (img.height / img.width)


def a4_rect_for_orientation(width: float, height: float) -> pymupdf.Rect:
    """Return an A4 target page rectangle matching the input's visual orientation."""
    if width >= height:
        return pymupdf.Rect(0, 0, A4_LONG_PT, A4_SHORT_PT)
    return pymupdf.Rect(0, 0, A4_SHORT_PT, A4_LONG_PT)


def compute_signature_rect(
    work_rect: pymupdf.Rect,
    sig_aspect: float,
    args: argparse.Namespace,
) -> tuple[pymupdf.Rect, float, float]:
    """Calculate the signature bounding box within the target visual page rectangle."""
    if args.sig_width_ratio is not None:
        sig_w = work_rect.width * args.sig_width_ratio
        sig_w = max(args.min_width_pt, min(args.max_width_pt, sig_w))
    else:
        sig_w = args.sig_width_pt

    # Keep signature within 90% of page bounds even on unusually small sheets
    sig_w = min(sig_w, work_rect.width * 0.9)
    sig_h = sig_w * sig_aspect
    if sig_h > work_rect.height * 0.9:
        sig_h = work_rect.height * 0.9
        sig_w = sig_h / sig_aspect

    right_margin = (
        work_rect.width * args.right_margin_ratio
        if args.right_margin_ratio is not None
        else args.right_margin_pt
    )
    y_margin = (
        work_rect.height * args.y_margin_ratio
        if args.y_margin_ratio is not None
        else args.y_margin_pt
    )

    x1 = work_rect.x1 - right_margin
    x0 = x1 - sig_w

    if args.anchor == "bottom-right":
        y1 = work_rect.y1 - y_margin
        y0 = y1 - sig_h
    elif args.anchor == "top-right":
        y0 = work_rect.y0 + y_margin
        y1 = y0 + sig_h
    else:  # center-right
        y_mid = (work_rect.y0 + work_rect.y1) / 2.0
        y0 = y_mid - sig_h / 2.0
        y1 = y_mid + sig_h / 2.0

    # Clamp inside visible page rectangle
    if x0 < work_rect.x0:
        x0 = work_rect.x0
        x1 = x0 + sig_w
    if x1 > work_rect.x1:
        x1 = work_rect.x1
        x0 = x1 - sig_w
    if y0 < work_rect.y0:
        y0 = work_rect.y0
        y1 = y0 + sig_h
    if y1 > work_rect.y1:
        y1 = work_rect.y1
        y0 = y1 - sig_h

    return pymupdf.Rect(x0, y0, x1, y1), sig_w, sig_h


def process_pdf(
    src_pdf: Path,
    rel_path: Path,
    dst_pdf: Path,
    sig_bytes: bytes,
    sig_aspect: float,
    args: argparse.Namespace,
) -> tuple[str, list[list[object]]]:
    """Process a single PDF and return (status, audit_rows)."""
    rows: list[list[object]] = []
    src_doc = pymupdf.open(src_pdf)
    dst_doc = None if args.dry_run else pymupdf.open()

    try:
        if src_doc.needs_pass:
            rows.append([str(rel_path), "", "", "", "", "", "", "", "", "", "", "skipped_encrypted"])
            return "skipped_encrypted", rows

        for page_idx in range(len(src_doc)):
            src_page = src_doc[page_idx]
            orig_rot = src_page.rotation
            crop_diff = src_page.cropbox != src_page.mediabox

            # Bake /Rotate into the in-memory page stream so show_pdf_page(..., rotate=0)
            # preserves the exact visual orientation and avoids clipping title blocks.
            if orig_rot:
                src_page.remove_rotation()
                src_page = src_doc[page_idx]

            vis_rect = src_page.rect
            is_landscape = vis_rect.width >= vis_rect.height
            orient = "landscape" if is_landscape else "portrait"

            if args.normalize_a4:
                work_rect = a4_rect_for_orientation(vis_rect.width, vis_rect.height)
            else:
                work_rect = vis_rect

            sig_rect, sig_w, sig_h = compute_signature_rect(work_rect, sig_aspect, args)

            if not args.dry_run and dst_doc is not None:
                if args.normalize_a4:
                    new_page = dst_doc.new_page(width=work_rect.width, height=work_rect.height)
                    new_page.show_pdf_page(
                        work_rect,
                        src_doc,
                        page_idx,
                        keep_proportion=True,
                        rotate=0,
                    )
                else:
                    dst_doc.insert_pdf(src_doc, from_page=page_idx, to_page=page_idx)
                    new_page = dst_doc[-1]
                    work_rect = new_page.rect
                    sig_rect, sig_w, sig_h = compute_signature_rect(work_rect, sig_aspect, args)

                new_page.insert_image(
                    sig_rect,
                    stream=sig_bytes,
                    overlay=True,
                    keep_proportion=True,
                )

            rows.append([
                str(rel_path),
                page_idx + 1,
                orig_rot,
                crop_diff,
                round(vis_rect.width * PT_TO_MM, 1),
                round(vis_rect.height * PT_TO_MM, 1),
                orient,
                round(work_rect.width * PT_TO_MM, 1),
                round(work_rect.height * PT_TO_MM, 1),
                round(sig_w * PT_TO_MM, 1),
                round(sig_h * PT_TO_MM, 1),
                "dry_run" if args.dry_run else "stamped",
            ])

        if not args.dry_run and dst_doc is not None:
            dst_pdf.parent.mkdir(parents=True, exist_ok=True)
            dst_doc.save(dst_pdf, garbage=4, deflate=True)

        return ("dry_run" if args.dry_run else "stamped"), rows
    finally:
        if dst_doc is not None:
            dst_doc.close()
        src_doc.close()


def main() -> None:
    args = parse_args()

    if not args.input.exists():
        sys.exit(f"Input folder not found: {args.input}")

    sig_bytes, sig_aspect = prepare_signature(
        args.signature,
        remove_bg=not args.keep_bg,
        threshold=args.white_threshold,
    )

    out_resolved = args.output.resolve()
    pdf_files = sorted(
        p
        for p in args.input.rglob("*")
        if p.is_file()
        and p.suffix.lower() == ".pdf"
        and out_resolved not in p.resolve().parents
    )

    if not pdf_files:
        print(f"No PDF files found in {args.input}")
        return

    all_rows: list[list[object]] = []
    counts = {"stamped": 0, "dry_run": 0, "skipped_encrypted": 0, "error": 0}

    for src_pdf in pdf_files:
        rel_path = src_pdf.relative_to(args.input)
        dst_pdf = args.output / rel_path
        try:
            status, rows = process_pdf(src_pdf, rel_path, dst_pdf, sig_bytes, sig_aspect, args)
            all_rows.extend(rows)
            counts[status] += 1
            print(f"[{status.upper()}] {rel_path} ({len(rows)} pages)")
        except Exception as exc:
            counts["error"] += 1
            all_rows.append([str(rel_path), "", "", "", "", "", "", "", "", "", "", f"error: {exc}"])
            print(f"[ERROR] {rel_path}: {exc}")

    args.log.parent.mkdir(parents=True, exist_ok=True)
    with args.log.open("w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(CSV_HEADERS)
        writer.writerows(all_rows)

    print(
        f"\nFinished: {counts['stamped']} stamped, {counts['dry_run']} dry-run, "
        f"{counts['skipped_encrypted']} skipped (encrypted), {counts['error']} errors."
    )
    print(f"Audit log written to: {args.log}")


if __name__ == "__main__":
    main()
