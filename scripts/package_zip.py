"""Create and integrity-verify a Windows/WinRAR-compatible portable ZIP archive."""

from __future__ import annotations

import argparse
import sys
import zipfile
from pathlib import Path


def build_verified_zip(src_dir: Path, out_zip: Path) -> int:
    """Package `src_dir` into `out_zip` with POSIX paths and verify every entry CRC."""
    if not src_dir.is_dir():
        raise FileNotFoundError(f"Source directory not found: {src_dir}")

    out_zip.parent.mkdir(parents=True, exist_ok=True)
    tmp_zip = out_zip.with_suffix(".zip.tmp")
    if tmp_zip.exists():
        tmp_zip.unlink()

    files = sorted(p for p in src_dir.rglob("*") if p.is_file())
    if not files:
        raise RuntimeError(f"No files found inside {src_dir}")

    with zipfile.ZipFile(tmp_zip, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=6) as zf:
        for file_path in files:
            arcname = file_path.relative_to(src_dir).as_posix()
            zf.write(file_path, arcname=arcname)

    with zipfile.ZipFile(tmp_zip, "r") as zf:
        bad_entry = zf.testzip()
        if bad_entry is not None:
            tmp_zip.unlink(missing_ok=True)
            raise RuntimeError(f"ZIP CRC verification failed on entry: {bad_entry}")
        entry_count = len(zf.namelist())

    if out_zip.exists():
        out_zip.unlink()
    tmp_zip.replace(out_zip)
    print(f"Created & verified ZIP: {out_zip} ({entry_count} files, {out_zip.stat().st_size} bytes)")
    return entry_count


def main() -> int:
    parser = argparse.ArgumentParser(description="Package and verify portable ZIP archive.")
    parser.add_argument(
        "--src",
        type=Path,
        default=Path("dist/BanglaVoiceTyping"),
        help="Source directory to archive",
    )
    parser.add_argument(
        "--out",
        type=Path,
        default=Path("dist/BanglaVoiceTyping-Portable-win64.zip"),
        help="Destination ZIP path",
    )
    args = parser.parse_args()
    try:
        build_verified_zip(args.src, args.out)
        return 0
    except Exception as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
