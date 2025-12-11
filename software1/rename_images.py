import os
import sys
import argparse
import re
from datetime import datetime
from pathlib import Path
from typing import List, Optional, Tuple

try:
    from PIL import Image
except Exception as e:
    print("[WARN] Pillow not available or failed to import:", e)
    Image = None  # type: ignore

# Lazy import pytesseract to allow running even if OCR not available
def try_import_pytesseract():
    try:
        import pytesseract  # type: ignore
        return pytesseract
    except Exception as e:
        print("[WARN] pytesseract not available:", e)
        return None

INVALID_CHARS_PATTERN = re.compile(r"[\\/:*?\"<>|]\s*")
MULTISPACE_PATTERN = re.compile(r"\s+")

IMAGE_EXTS = {".png", ".jpg", ".jpeg", ".bmp", ".tif", ".tiff", ".webp", ".gif"}


def sanitize_title(text: str, max_len: int = 30) -> str:
    # Remove zero-width and control characters
    text = ''.join(ch for ch in text if ch.isprintable())
    # Replace invalid filename chars with space
    text = INVALID_CHARS_PATTERN.sub(" ", text)
    # Collapse spaces and underscores
    text = MULTISPACE_PATTERN.sub(" ", text).strip()
    # Replace spaces with underscore
    text = text.replace(" ", "_")
    # Limit length
    if len(text) > max_len:
        text = text[:max_len].rstrip("_")
    # Remove trailing dots
    text = text.rstrip('.')
    return text


def pick_title_from_text(full_text: str) -> str:
    # Split into lines, keep order
    lines = [ln.strip() for ln in full_text.splitlines()]
    lines = [ln for ln in lines if ln]
    if not lines:
        return ""

    # Heuristic: Prefer the first reasonable-length line that contains CJK or alnum
    def score(line: str) -> Tuple[int, int, int]:
        # higher is better: presence of CJK, length up to 40, fewer non-word chars
        cjk = sum(1 for ch in line if '\u4e00' <= ch <= '\u9fff')
        alnum = sum(1 for ch in line if ch.isalnum())
        nonword = sum(1 for ch in line if not (ch.isalnum() or ch.isspace() or ch in '-_、，。,.;:：；（）()[]【】'))
        length = len(line)
        # prioritize CJK > alnum, penalize nonword, prefer length ~ 6-30
        length_pref = -abs(18 - min(length, 40))
        return (cjk * 3 + alnum, length_pref, -nonword)

    # Consider only first 12 lines as likely header/title area
    top_lines = lines[:12]
    top_lines.sort(key=score, reverse=True)
    best = top_lines[0] if top_lines else lines[0]
    sanitized = sanitize_title(best)
    # If sanitized becomes empty or too short, fallback to longest line
    if len(sanitized) < 2:
        longest = max(lines[:12] or lines, key=len)
        sanitized = sanitize_title(longest)
    # As a final fallback
    return sanitized


def get_file_creation_dt(path: Path) -> datetime:
    # On Windows, getctime is creation time
    st = path.stat()
    ts_ns = getattr(st, "st_ctime_ns", None)
    if ts_ns is not None:
        return datetime.fromtimestamp(ts_ns / 1_000_000_000)
    return datetime.fromtimestamp(st.st_ctime)

def get_file_modified_dt(path: Path) -> datetime:
    # Last write time
    st = path.stat()
    ts_ns = getattr(st, "st_mtime_ns", None)
    if ts_ns is not None:
        return datetime.fromtimestamp(ts_ns / 1_000_000_000)
    return datetime.fromtimestamp(st.st_mtime)

def get_file_dt(path: Path, source: str) -> datetime:
    if source == "modified":
        return get_file_modified_dt(path)
    # default to creation
    return get_file_creation_dt(path)


def format_dt(dt: datetime) -> str:
    # Include milliseconds to fully disambiguate shots taken within the same second
    return dt.strftime("%Y%m%d_%H%M%S") + f"_{dt.microsecond//1000:03d}"


def ocr_image(img_path: Path, tess_cmd: Optional[str], tessdata_dir: Optional[Path], langs: str = "chi_sim+eng") -> str:
    pytesseract = try_import_pytesseract()
    if pytesseract is None or Image is None:
        return ""

    if tess_cmd and Path(tess_cmd).exists():
        pytesseract.pytesseract.tesseract_cmd = tess_cmd

    config = "--psm 6"
    if tessdata_dir and tessdata_dir.exists():
        config += f" --tessdata-dir \"{str(tessdata_dir)}\""

    # Try chi_sim+eng, then eng
    languages_to_try = [langs, "eng"] if "chi_sim" in langs else [langs]

    try:
        with Image.open(img_path) as im:
            # Convert to RGB to avoid mode issues
            im = im.convert("RGB")
            for lang in languages_to_try:
                try:
                    text = pytesseract.image_to_string(im, lang=lang, config=config)
                    if text and text.strip():
                        return text
                except Exception as e:
                    # Continue with fallback
                    last_err = e
            return ""
    except Exception as e:
        return ""


def propose_new_name(path: Path, title: str, dt_str: str, prefix: str = "") -> str:
    base = dt_str
    if title:
        base = f"{dt_str}_{title}"
    if prefix:
        base = f"{prefix}{base}"
    # Keep original extension
    return base + path.suffix.lower()


def ensure_unique(target: Path) -> Path:
    if not target.exists():
        return target
    stem = target.stem
    suffix = target.suffix
    parent = target.parent
    i = 1
    while True:
        candidate = parent / f"{stem}_{i}{suffix}"
        if not candidate.exists():
            return candidate
        i += 1

# Ensure uniqueness within the current session (preview) regardless of filesystem state
# This makes the preview report reflect the final unique names that would be used.
def ensure_unique_session(target: Path, used: set) -> Path:
    candidate = target
    if str(candidate) not in used:
        used.add(str(candidate))
        return candidate
    stem = candidate.stem
    suffix = candidate.suffix
    parent = candidate.parent
    i = 1
    while True:
        new_candidate = parent / f"{stem}_{i}{suffix}"
        if str(new_candidate) not in used:
            used.add(str(new_candidate))
            return new_candidate
        i += 1


def collect_images(root: Path, recursive: bool) -> List[Path]:
    if recursive:
        return [p for p in root.rglob('*') if p.is_file() and p.suffix.lower() in IMAGE_EXTS]
    else:
        return [p for p in root.glob('*') if p.is_file() and p.suffix.lower() in IMAGE_EXTS]


def write_report(rows: List[Tuple[str, str, str, str]], out_path: Path):
    # rows: (original_abs, proposed_abs, date_str, title)
    header = "original_path,proposed_path,date_str,title\n"
    with open(out_path, 'w', encoding='utf-8') as f:
        f.write(header)
        for orig, prop, ds, title in rows:
            # Escape quotes
            def esc(s: str) -> str:
                if '"' in s or ',' in s:
                    return '"' + s.replace('"', '""') + '"'
                return s
            f.write(
                f"{esc(orig)},{esc(prop)},{esc(ds)},{esc(title)}\n"
            )


def main():
    parser = argparse.ArgumentParser(description="Rename PPT screenshots by creation time and OCR title")
    parser.add_argument("--root", required=True, help="Root directory containing images")
    parser.add_argument("--apply", action="store_true", help="Apply changes (rename files)")
    parser.add_argument("--dry-run", action="store_true", help="Preview changes without renaming")
    parser.add_argument("--no-recursive", action="store_true", help="Do not process subfolders")
    parser.add_argument("--tesseract-cmd", default=None, help="Path to tesseract.exe if not in PATH")
    parser.add_argument("--tessdata-dir", default=None, help="Path to tessdata directory to prefer (optional)")
    parser.add_argument("--langs", default="chi_sim+eng", help="Languages to use for OCR (default chi_sim+eng)")
    parser.add_argument("--no-ocr", action="store_true", help="Disable OCR and use time-only filenames")
    parser.add_argument("--time-source", choices=["creation", "modified"], default="creation", help="Use creation or modified time for ordering and naming")
    parser.add_argument("--add-index", action="store_true", help="Prefix zero-padded index to enforce display order")
    parser.add_argument("--index-width", type=int, default=4, help="Zero-padding width for index prefix")

    args = parser.parse_args()

    root = Path(args.root)
    if not root.exists() or not root.is_dir():
        print(f"[ERROR] Root directory not found: {root}")
        sys.exit(1)

    recursive = not args.no_recursive

    # Guess tesseract.exe if not provided
    tess_cmd = args.tesseract_cmd
    if not tess_cmd:
        candidates = [
            r"C:\\Program Files\\Tesseract-OCR\\tesseract.exe",
            r"C:\\Program Files (x86)\\Tesseract-OCR\\tesseract.exe",
            "tesseract",
        ]
        for c in candidates:
            if c == "tesseract":
                tess_cmd = c
                break
            if Path(c).exists():
                tess_cmd = c
                break

    tessdata_dir = Path(args.tessdata_dir) if args.tessdata_dir else None

    images = collect_images(root, recursive)
    if not images:
        print("[INFO] No images found to process.")
        sys.exit(0)

    print(f"[INFO] Found {len(images)} images under {root} (recursive={recursive}).")
    used_targets = set()

    # Build sorted list by chosen time source, then path for deterministic order
    items = []
    for img in images:
        try:
            dt = get_file_dt(img, args.time_source)
        except Exception:
            dt = datetime.now()
        items.append((img, dt))
    items.sort(key=lambda x: (x[1], str(x[0]).lower()))
    idx_width = max(args.index_width, len(str(len(items))))

    rows = []
    for idx, (img, dt) in enumerate(items, start=1):
        ds = format_dt(dt)

        if args.no_ocr:
            title = ""
        else:
            text = ocr_image(img, tess_cmd=tess_cmd, tessdata_dir=tessdata_dir, langs=args.langs)
            title = pick_title_from_text(text) if text else ""
        prefix = f"{idx:0{idx_width}d}_" if args.add_index else ""
        new_name = propose_new_name(img, title, ds, prefix)
        proposed_path = img.with_name(new_name)
        # Ensure uniqueness for preview and for actual apply consistency
        proposed_path = ensure_unique_session(proposed_path, used_targets)
        rows.append((str(img.resolve()), str(proposed_path.resolve()), ds, title))

    # Write preview report in the root directory
    report_name = "ppt_rename_preview.csv" if args.dry_run or not args.apply else "ppt_rename_report.csv"
    report_path = root / report_name
    write_report(rows, report_path)
    print(f"[INFO] Report written to: {report_path}")

    if args.apply:
        # Perform actual renames
        for (orig, prop, ds, title) in rows:
            src = Path(orig)
            dst = Path(prop)
            if src.exists():
                try:
                    if dst.exists():
                        dst = ensure_unique(dst)
                    src.rename(dst)
                except Exception as e:
                    print(f"[WARN] Failed to rename {src} -> {dst}: {e}")
        print("[INFO] Renaming complete. Final report at:", report_path)
    else:
        print("[INFO] Dry-run only. No files were renamed.")


if __name__ == "__main__":
    main()
