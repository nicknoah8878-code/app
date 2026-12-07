"""User-editable Bengali correction dictionary (wrong -> right) with safe boundaries.

Applies NFC + Bengali nukta normalization, uses explicit start/end/whitespace/punctuation
boundaries (including Bengali danda '।' and double danda '॥') instead of unreliable
regex \\b word boundaries, supports multi-word phrases, and matches longest-first in a
single non-overlapping pass.
"""

from __future__ import annotations

import csv
import json
import logging
import unicodedata
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, Iterable, Optional

from bangla_voice.bijoy_converter import normalize_bengali_nfc
from bangla_voice.config import get_corrections_path

logger = logging.getLogger(__name__)

_EXTRA_BOUNDARY_CHARS = frozenset("।॥.,!?;:'\"()[]{}«»-–—/\\@#$%^&*_+=~<>`|\u2018\u2019\u201c\u201d\u2026")


def is_boundary_char(ch: str) -> bool:
    """Return True if character acts as an explicit Bengali/ASCII word boundary."""
    if not ch:
        return True
    if ch.isspace() or ch in _EXTRA_BOUNDARY_CHARS:
        return True
    cat = unicodedata.category(ch)
    # Punctuation ('P*') or Symbol ('S*') acts as boundary; combining marks ('Mc'/'Mn') do NOT.
    return cat.startswith("P") or cat.startswith("S")


@dataclass
class CorrectionEntry:
    """A single wrong -> right replacement rule."""

    wrong: str
    right: str
    enabled: bool = True

    def normalized(self) -> "CorrectionEntry":
        return CorrectionEntry(
            wrong=normalize_bengali_nfc(self.wrong).strip(),
            right=normalize_bengali_nfc(self.right).strip(),
            enabled=bool(self.enabled),
        )


def default_correction_entries() -> list[CorrectionEntry]:
    """Start with ZERO enabled rules plus clearly marked disabled examples."""
    return [
        CorrectionEntry(
            wrong="উদাহরণ: মডেল যা ভুল লেখে",
            right="সঠিক বানান এখানে লিখুন",
            enabled=False,
        ),
        CorrectionEntry(
            wrong="উদাহরণ: দুই শব্দের ভুল",
            right="দুই শব্দের সঠিক রূপ",
            enabled=False,
        ),
    ]


class CorrectionDictionary:
    """Loads, stores, edits, imports/exports, and applies Bengali text corrections."""

    def __init__(self, path: Optional[Path] = None, entries: Optional[Iterable[CorrectionEntry]] = None) -> None:
        self._path = path or get_corrections_path()
        if entries is not None:
            self._entries = [e.normalized() for e in entries]
        else:
            self._entries = []
            self.load()

    @property
    def path(self) -> Path:
        return self._path

    @property
    def entries(self) -> list[CorrectionEntry]:
        return list(self._entries)

    def set_entries(self, entries: Iterable[CorrectionEntry]) -> None:
        self._entries = [e.normalized() for e in entries if e.wrong.strip()]

    def add_or_update(self, wrong: str, right: str, enabled: bool = True) -> CorrectionEntry:
        norm_w = normalize_bengali_nfc(wrong).strip()
        norm_r = normalize_bengali_nfc(right).strip()
        if not norm_w:
            raise ValueError("Empty 'wrong' phrase cannot be added")
        for idx, existing in enumerate(self._entries):
            if existing.wrong == norm_w:
                updated = CorrectionEntry(wrong=norm_w, right=norm_r, enabled=enabled)
                self._entries[idx] = updated
                return updated
        created = CorrectionEntry(wrong=norm_w, right=norm_r, enabled=enabled)
        self._entries.append(created)
        return created

    def remove_at(self, index: int) -> None:
        if 0 <= index < len(self._entries):
            self._entries.pop(index)

    def load(self) -> None:
        if not self._path.is_file():
            self._entries = default_correction_entries()
            self.save()
            return
        try:
            raw: Any = json.loads(self._path.read_text(encoding="utf-8"))
            if not isinstance(raw, list):
                raise ValueError("corrections.json must be a JSON list")
            loaded: list[CorrectionEntry] = []
            for item in raw:
                if not isinstance(item, dict):
                    continue
                w = str(item.get("wrong", "")).strip()
                r = str(item.get("right", "")).strip()
                if not w:
                    continue
                loaded.append(
                    CorrectionEntry(
                        wrong=w,
                        right=r,
                        enabled=bool(item.get("enabled", True)),
                    ).normalized()
                )
            self._entries = loaded
        except Exception as exc:
            logger.warning("Failed to load %s (%s); keeping defaults.", self._path, exc)
            self._entries = default_correction_entries()

    def save(self) -> None:
        self._path.parent.mkdir(parents=True, exist_ok=True)
        payload = [asdict(e) for e in self._entries]
        self._path.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")

    def apply(self, text: str) -> str:
        """Apply enabled corrections longest-first using explicit Bengali word boundaries."""
        if not text:
            return ""
        norm_text = normalize_bengali_nfc(text)
        active = sorted(
            (e for e in self._entries if e.enabled and e.wrong),
            key=lambda e: len(e.wrong),
            reverse=True,
        )
        if not active:
            return norm_text

        n = len(norm_text)
        out: list[str] = []
        i = 0
        while i < n:
            matched: Optional[CorrectionEntry] = None
            if i == 0 or is_boundary_char(norm_text[i - 1]):
                for entry in active:
                    w = entry.wrong
                    end = i + len(w)
                    if end <= n and norm_text.startswith(w, i):
                        if end == n or is_boundary_char(norm_text[end]):
                            matched = entry
                            break
            if matched is not None:
                out.append(matched.right)
                i += len(matched.wrong)
            else:
                out.append(norm_text[i])
                i += 1
        return "".join(out)

    def export_file(self, dest_path: Path) -> None:
        """Export dictionary to JSON or UTF-8 CSV based on file extension."""
        dest_path.parent.mkdir(parents=True, exist_ok=True)
        if dest_path.suffix.lower() == ".csv":
            with open(dest_path, "w", encoding="utf-8-sig", newline="") as f:
                writer = csv.writer(f)
                writer.writerow(["wrong", "right", "enabled"])
                for entry in self._entries:
                    writer.writerow([entry.wrong, entry.right, "true" if entry.enabled else "false"])
        else:
            payload = [asdict(e) for e in self._entries]
            dest_path.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")

    def import_file(self, src_path: Path, merge: bool = True) -> int:
        """Import pairs from JSON or CSV and return count of imported/updated entries."""
        imported: list[CorrectionEntry] = []
        if src_path.suffix.lower() == ".csv":
            with open(src_path, "r", encoding="utf-8-sig", newline="") as f:
                reader = csv.DictReader(f)
                for row in reader:
                    w = str(row.get("wrong", "")).strip()
                    r = str(row.get("right", "")).strip()
                    en_raw = str(row.get("enabled", "true")).strip().lower()
                    en = en_raw not in ("0", "false", "no", "off")
                    if w:
                        imported.append(CorrectionEntry(wrong=w, right=r, enabled=en).normalized())
        else:
            raw: Any = json.loads(src_path.read_text(encoding="utf-8"))
            if not isinstance(raw, list):
                raise ValueError("JSON corrections import must be a list")
            for item in raw:
                if isinstance(item, dict):
                    w = str(item.get("wrong", "")).strip()
                    r = str(item.get("right", "")).strip()
                    if w:
                        imported.append(
                            CorrectionEntry(
                                wrong=w, right=r, enabled=bool(item.get("enabled", True))
                            ).normalized()
                        )

        if not merge:
            self._entries = []
        for item in imported:
            self.add_or_update(item.wrong, item.right, item.enabled)
        return len(imported)
