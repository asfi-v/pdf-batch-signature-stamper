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
- Two sizing strategies:
  - **A4 normalization** (default): uniform output pages and consistent signature size across every document
  - **Original dimensions** (`--no-normalize-a4`): keeps A4–A0 sheets full scale with fixed-point or proportional signature sizing
- Anchor presets (`bottom-right`, `center-right`, `top-right`) with point or ratio margins
- `--dry-run` preview mode and per-page CSV audit log (`stamp_audit.csv`) flagging rotations and `CropBox != MediaBox` offsets
- Skips encrypted/corrupt PDFs gracefully without aborting the batch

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
## Repository Structure / Directory tree

<img width="997" height="356" alt="image" src="https://github.com/user-attachments/assets/b11a92c6-5a34-43ef-8300-cc96cc20b197" />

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

### 1. Default: Normalize A4–A0 pages to A4 (uniform signature size)
```bash
python stamp_right.py
```

### 2. Keep original A4–A0 sizes with proportional scaling & margins
Best when fine CAD linework on A0/A1 drawings must stay full resolution:
```bash
python stamp_right.py --no-normalize-a4 --sig-width-ratio 0.11 --right-margin-ratio 0.18 --y-margin-ratio 0.05
```

### 3. Center-right placement near the edge
```bash
python stamp_right.py --anchor center-right --right-margin-pt 24
```

### 4. Custom paths & stronger white-background cleanup
If faint grey scan artifacts appear around ink strokes, lower `--white-threshold` (default `242`):
```bash
python stamp_right.py -i "D:/drawings/in" -o "D:/drawings/out" -s "D:/assets/sig.jpg" --white-threshold 225
```

### 5. Signature already has clean transparency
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
| `--sig-width-pt` | `95.0` | Fixed signature width in PDF points (`~33.5 mm`) |
| `--sig-width-ratio` | `None` | Width as a fraction of page width (overrides `--sig-width-pt`) |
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

## Privacy Note

The included `.gitignore` blocks `pdfs_in/*`, `pdfs_out/*`, `signature.*`, `*.pdf`, and `*.csv`. Always check `git status` before pushing so no personal signatures or internal documents are uploaded.

---

## License

This project uses **PyMuPDF**, which is dual-licensed under the **GNU AGPL-3.0** and a commercial Artifex license. For open-source publication on GitHub, distribute this repository under **GNU AGPL-3.0** (add the official text via GitHub's *Add file → LICENSE* template).
