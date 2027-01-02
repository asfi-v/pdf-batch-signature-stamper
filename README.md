# PDF Batch Signature Stamper

Batch-stamp a visual signature image onto the right side of mixed-size PDFs (**A4 through A0**, portrait, landscape, and rotated CAD drawings) **without manually sorting files into folders**.

Built with **PyMuPDF** and **Pillow**, it handles the three edge cases that break standard GUI batch watermark tools:
1. **White background removal** — strips white/near-white pixels from scanned signatures and trims transparent padding automatically.
2. **Baked rotation handling** — resolves PDF `/Rotate` flags (`90°`, `180°`, `270°`) in memory before embedding so title blocks never rotate sideways or clip off the edge.
3. **Uniform A4 normalization (optional)** — scales mixed A4–A0 sheets down to A4 while preserving each page's portrait/landscape orientation so the signature lands at an identical size and margin on every page.

> **Compliance Notice:** This tool inserts a **visual image signature**, not a cryptographic/certificate digital signature (DSC / PKCS#12). If compliance requires tamper-evident signing, apply your certificate signature *after* running this script (signing first will break verification if pages are modified later).

---
## Features

- Processes ungrouped folders recursively (`.pdf` and `.PDF`), preserving subfolder structure in `pdfs_out/`
- Leaves source files untouched and skips files inside the output directory
- Auto-removes white/near-white backgrounds with a configurable RGB threshold and crops empty outer borders
- Two page-sizing strategies:
  - **A4 normalization** (default): uniform output pages and consistent signature size across every document
  - **Original dimensions** (`--no-normalize-a4`): keeps A4–A0 sheets full scale with fixed-point or proportional signature sizing
- Optional **random per-page offset (`--jitter`)** with configurable range, basis (`sig` or `page`), and optional `--seed` for reproducible testing
- Optional **JPEG rasterization (`--dpi` / `--jpeg-quality`)** processed one page at a time to keep memory usage low, printing before/after file sizes (`MB -> MB`) in the console
- Anchor presets (`bottom-right`, `center-right`, `top-right`) with point or ratio margins
- **One-click Windows launcher (`run_stamp.bat`)** that auto-selects `.venv`, prompts for optional jitter and 75 DPI compression, and accepts CLI flags directly
- `--dry-run` preview mode and per-page CSV audit log (`stamp_audit.csv`) recording rotations, `CropBox != MediaBox` offsets, jitter shifts, and output DPI
- Skips encrypted/corrupt PDFs gracefully without aborting the batch

---

## Repository Structure / Directory tree

```text
pdf-batch-signature-stamper/
├── .gitignore
├── requirements.txt
├── stamp_right.py
├── README.md
├── LICENSE              
├── pdfs_in/
│   └── keep the input PDF file
└── pdfs_out/
    └── Output PDF File Generated here
```
  <img width="997" height="356" alt="image" src="https://github.com/user-attachments/assets/b11a92c6-5a34-43ef-8300-cc96cc20b197" />

---


## Requirements

- **Python 3.10+**
- `pymupdf>=1.24.0`
- `pillow>=10.0.0`

Works on Windows 11, macOS, and Linux.

---

## Installation

### Windows (PowerShell)
```powershell
git clone [https://github.com/asfi-v/pdf-batch-signature-stamper.git]
cd pdf-batch-signature-stamper

python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements.txt
```
> **PowerShell blocked script error?** Run `Set-ExecutionPolicy -Scope CurrentUser -ExecutionPolicy RemoteSigned`, or invoke the venv Python directly without activating:
> `.\.venv\Scripts\python.exe -m pip install -r requirements.txt`

### macOS / Linux
```bash
git clone [https://github.com/](https://github.com/)<your-username>/pdf-batch-signature-stamper.git
cd pdf-batch-signature-stamper

python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

---

## Quick Start

1. Place your ungrouped PDFs inside `pdfs_in/` (subfolders are preserved).
2. Save your signature image (PNG or JPG) as `signature.png` in the repo root.
3. Preview page sizes and rotations first:
   ```bash
   python stamp_right.py --dry-run
   ```
4. Run the stamp job:
   ```bash
   python stamp_right.py
   ```
5. Review stamped copies in `pdfs_out/` and inspect `stamp_audit.csv` for any pages with non-zero `orig_rotation_deg` or `crop_diff=True`.

---

## Usage Examples

### 1. Default: Normalize A4–A0 pages to A4 (fixed position, vector quality)
```bash
python stamp_right.py
```

### 2. Random per-page placement shift (`--jitter`)
Applies a random 5%–10% shift in both X and Y (left/right and up/down) around the anchor on every page:
```bash
python stamp_right.py --jitter
```
- **Safe default (`--jitter-basis sig`):** calculates 5%–10% from the signature width (at `95 pt` / `~33.5 mm`, that shifts roughly **`±1.7 mm` to `±3.4 mm`** on both axes—subtle and safely clear of borders).
- **Wider shift (`--jitter-basis page`):** calculates 5%–10% from full page width and height (on A4 portrait, `±10.5–21.0 mm` X and `±14.9–29.7 mm` Y; pair with a larger `--y-margin-pt` so offsets do not clamp against the bottom edge).
- **Custom shift range and repeatable test seed:**
  ```bash
  python stamp_right.py --jitter --jitter-min 10 --jitter-max 20 --seed 42
  ```

### 3. Reduce output file size (`--dpi`)
Rasterizes each stamped page to RGB JPEG at the requested DPI (also permanently flattening the signature into the page image):
```bash
python stamp_right.py --dpi 75
```
For tighter compression (lower JPEG quality):
```bash
python stamp_right.py --dpi 75 --jpeg-quality 60
```
For better legibility of small dimension text on dense drawings:
```bash
python stamp_right.py --dpi 150 --jpeg-quality 75
```

### 4. Combined: natural placement shift + 75 DPI compression
```bash
python stamp_right.py --jitter --dpi 75
```

### 5. Keep original A4–A0 sizes with proportional scaling & margins
Best when fine CAD linework on A0/A1 drawings must stay full resolution:
```bash
python stamp_right.py --no-normalize-a4 --sig-width-ratio 0.11 --right-margin-ratio 0.18 --y-margin-ratio 0.05
```

### 6. Center-right placement near the edge
```bash
python stamp_right.py --anchor center-right --right-margin-pt 24
```

### 7. Custom paths & stronger white-background cleanup
If faint grey scan artifacts appear around ink strokes, lower `--white-threshold` (default `242`):
```bash
python stamp_right.py -i "D:/drawings/in" -o "D:/drawings/out" -s "D:/assets/sig.jpg" --white-threshold 225
```

### 8. Signature already has clean transparency
```bash
python stamp_right.py --keep-bg
```

---

## CLI Reference

| Flag | Default | Description |
| :--- | :--- | :--- |
| `-i`, `--input` | `pdfs_in` | Input folder (recursive scan) |
| `-o`, `--output` | `pdfs_out` | Output folder (created automatically) |
| `-s`, `--signature` | `signature.png` | Signature image file (PNG/JPG) |
| `--log` | `stamp_audit.csv` | Path for the CSV audit report |
| `--normalize-a4` / `--no-normalize-a4` | Enabled | Fit pages into A4 (preserving orientation) or retain original page dimensions |
| `--dpi` | `None` (off) | Rasterize each stamped page to JPEG at this DPI (`36–600`) to shrink file size and flatten |
| `--jpeg-quality` | `75` | JPEG quality (`1–100`) used when `--dpi` is set |
| `--jitter` | Off | Randomly shift signature X/Y position per page |
| `--jitter-min` | `5.0` | Minimum random shift percentage (`>= 0`, `<= --jitter-max`) |
| `--jitter-max` | `10.0` | Maximum random shift percentage (`<= 50`) |
| `--jitter-basis` | `sig` | Reference span for jitter percentage: `sig` (signature width) or `page` (full page width/height) |
| `--seed` | `None` | Optional integer random seed for reproducible offsets during testing |
| `--sig-width-pt` | `95.0` | Fixed signature width in PDF points (`~33.5 mm`, must be `> 0`) |
| `--sig-width-ratio` | `None` | Width as a fraction of page width (`0–1`, overrides `--sig-width-pt`) |
| `--min-width-pt` / `--max-width-pt` | `45.0` / `260.0` | Clamps width when `--sig-width-ratio` is active |
| `--anchor` | `bottom-right` | Right-edge anchor: `bottom-right`, `center-right`, or `top-right` |
| `--right-margin-pt` | `110.0` | Gap from right edge to signature's right edge (`pt`) |
| `--y-margin-pt` | `28.0` | Gap from bottom (`bottom-right`) or top (`top-right`) edge (`pt`) |
| `--right-margin-ratio` / `--y-margin-ratio` | `None` | Fractional margins overriding the point values |
| `--white-threshold` | `242` | RGB cutoff (`0–255`) for transparency conversion |
| `--keep-bg` | Off | Skip white-background pixel removal |
| `--dry-run` | Off | Generate only `stamp_audit.csv`; write no PDFs |

> **Unit note:** `1 mm ≈ 2.835 pt` (for reference, A4 is `595.3 × 841.9 pt`).

---

## Audit Log (`stamp_audit.csv`)

Every run writes a per-page audit CSV with the following columns:

| Column | Description |
| :--- | :--- |
| `file`, `page` | Relative PDF path and 1-based page number |
| `orig_rotation_deg` | Original `/Rotate` value (`0`, `90`, `180`, `270`) |
| `crop_diff` | `True` if `CropBox != MediaBox` (spot-check these sheets first) |
| `orig_w_mm`, `orig_h_mm` | Visual input dimensions after baking rotation (`mm`) |
| `orientation` | `portrait` or `landscape` |
| `out_w_mm`, `out_h_mm` | Output page dimensions (`mm`) |
| `sig_w_mm`, `sig_h_mm` | Final stamped signature size (`mm`) |
| `offset_x_mm`, `offset_y_mm` | Actual X/Y shift applied by `--jitter` after page-edge clamping (`0.0` when off) |
| `out_dpi` | Requested output DPI or `original` when rasterization is off |
| `status` | `stamped`, `dry_run`, `skipped_encrypted`, or `error: ...` |

---

## How the Script Works (Methods)

- **`prepare_signature(sig_path, remove_bg, threshold)`**  
  Opens the image as `RGBA`, optionally turns pixels where `R, G, B >= threshold` transparent, trims outer empty borders via `Image.getbbox()`, and returns PNG bytes plus aspect ratio so the image is decoded only once per batch.
- **`a4_rect_for_orientation(width, height)`**  
  Selects `841.9 × 595.3 pt` (landscape) or `595.3 × 841.9 pt` (portrait) based on the page's visual aspect ratio.
- **`compute_signature_rect(work_rect, sig_aspect, args)`**  
  Computes target width/height (fixed or ratio-clamped), anchors to the requested edge, and clamps inside `work_rect` so stamps never bleed off small pages.
- **`process_pdf(...)`**  
  Bakes non-zero `/Rotate` flags in memory with `page.remove_rotation()` (leaving disk originals untouched), embeds the visual page onto A4 with `show_pdf_page(..., keep_proportion=True, rotate=0)` or keeps the original page with `insert_pdf()`, overlays the signature stream, and writes per-page metrics to `stamp_audit.csv`.

---

## Troubleshooting

- **`ModuleNotFoundError: No module named 'PIL'`**  
  You are running global `python` instead of your virtual environment. Activate it first (`.\.venv\Scripts\Activate.ps1` on Windows) or call `.\.venv\Scripts\python.exe .\stamp_right.py`.
- **White box or faint halo around signature**  
  Lower `--white-threshold` (try `220–235`) for slightly off-white scans.
- **Signature became completely transparent**  
  Raise `--white-threshold` or pass `--keep-bg` if your ink is very light.
- **Overlaps title block or revision table**  
  Adjust `--right-margin-pt` / `--y-margin-pt` (or switch to `--anchor center-right` / `--anchor top-right`) and inspect `crop_diff=True` pages in `stamp_audit.csv`.

---

## Known Limitations

- **A4 downscaling trade-off:** Shrinking large A0 CAD drawings to A4 produces uniform outputs, but tiny engineering text can become harder to read on screen or when printed at A4. Use `--no-normalize-a4` with ratio flags to keep full vector dimensions.
- **Annotations & bookmarks in A4 mode:** `show_pdf_page()` renders static page content cleanly, but interactive PDF form widgets, comments, annotations, and bookmarks are not carried over when normalizing pages.
- **Visual only:** `insert_image()` does not lock or cryptographically sign documents. Use a certificate workflow afterward if tamper-evidence is required.

---
