"""Unicode Bengali to Bijoy Classic (SutonnyMJ ANSI) converter.

Mapping source:
    Standard Bijoy Classic / SutonnyMJ Windows-1252 glyph mapping (OmicronLab /
    classic Bijoy layout), where bytes 0x80-0x9F are explicitly represented as
    their Windows-1252 Unicode characters (e.g. 0x86 -> U+2020 DAGGER,
    0x89 -> U+2030 PER MILLE, 0x8A -> U+0160 S CARON, 0x9A -> U+0161 s caron,
    0x9B -> U+203A SINGLE RIGHT ANGLE QUOTATION) and NEVER as C1 controls
    U+0080..U+009F.

Note on rare conjuncts:
    Well-established SutonnyMJ single-glyph conjuncts are matched longest-first;
    less common conjuncts compose dynamically using consonant + hasanta ('&') +
    consonant, matching Bijoy keyboard composition.
"""

from __future__ import annotations

import logging
import re
import sys
import unicodedata
from typing import Iterable

logger = logging.getLogger(__name__)

# Pre-base vowel kars moved before the consonant/conjunct cluster
_PRE_KAR_MAP: dict[str, str] = {
    "\u09bf": "w",       # ই-কার (ি)
    "\u09c7": "\u2020",  # এ-কার (ে) -> Windows-1252 0x86 DAGGER
    "\u09c8": "\u2030",  # ঐ-কার (ৈ) -> Windows-1252 0x89 PER MILLE
}

# Well-established SutonnyMJ single-glyph conjuncts (matched longest-first)
_CONJUNCT_GLYPHS: tuple[tuple[str, str], ...] = (
    ("ক্ষ", "\u00b6"),         # ¶
    ("জ্ঞ", "\u00c1"),         # Á
    ("ক্ত", "\u00b3"),         # ³
    ("ন্ত", "\u0161\u00cd"),   # šÍ
    ("ন্দ", "\u203a`"),        # ›`
    ("ঙ্গ", "\u00bd"),         # ½
    ("ঙ্ক", "\u00bc"),         # ¼
    ("ষ্ট", "\u00f4"),         # ô
    ("স্ত", "\u00af\u00cd"),   # ¯Í
    ("স্ব", "\u00af^"),        # ¯^
    ("ত্র", "\u00ce"),         # Î
    ("শ্র", "k\u00ab"),        # k«
    ("প্র", "c\u00ab"),        # c«
    ("ক্র", "K\u00ab"),        # K«
    ("গ্র", "M\u00ab"),        # M«
    ("ব্র", "e\u00ab"),        # e«
    ("দ্র", "`\u00ab"),        # `«
)

_CHAR_MAP: dict[str, str] = {
    # Independent vowels
    "\u0985": "A",     # অ
    "\u0986": "Av",    # আ
    "\u0987": "B",     # ই
    "\u0988": "C",     # ঈ
    "\u0989": "D",     # উ
    "\u098a": "E",     # ঊ
    "\u098b": "F",     # ঋ
    "\u098f": "G",     # এ
    "\u0990": "H",     # ঐ
    "\u0993": "I",     # ও
    "\u0994": "J",     # ঔ
    # Consonants
    "\u0995": "K",     # ক
    "\u0996": "L",     # খ
    "\u0997": "M",     # গ
    "\u0998": "N",     # ঘ
    "\u0999": "O",     # ঙ
    "\u099a": "P",     # চ
    "\u099b": "Q",     # ছ
    "\u099c": "R",     # জ
    "\u099d": "S",     # ঝ
    "\u099e": "T",     # ঞ
    "\u099f": "U",     # ট
    "\u09a0": "V",     # ঠ
    "\u09a1": "W",     # ড
    "\u09a2": "X",     # ঢ
    "\u09a3": "Y",     # ণ
    "\u09a4": "Z",     # ত
    "\u09a5": "_",     # থ
    "\u09a6": "`",     # দ
    "\u09a7": "a",     # ধ
    "\u09a8": "b",     # ন
    "\u09aa": "c",     # প
    "\u09ab": "d",     # ফ
    "\u09ac": "e",     # ব
    "\u09ad": "f",     # ভ
    "\u09ae": "g",     # ম
    "\u09af": "h",     # য
    "\u09b0": "i",     # র
    "\u09b2": "j",     # ল
    "\u09b6": "k",     # শ
    "\u09b7": "l",     # ষ
    "\u09b8": "m",     # স
    "\u09b9": "n",     # হ
    "\u09dc": "o",     # ড়
    "\u09dd": "p",     # ঢ়
    "\u09df": "q",     # য়
    "\u09ce": "r",     # ৎ
    "\u0982": "s",     # ং
    "\u0983": "t",     # ঃ
    "\u0981": "u",     # ঁ
    # Post-base vowel kars & signs
    "\u09be": "v",       # া
    "\u09c0": "x",       # ী
    "\u09c1": "z",       # ু
    "\u09c2": "~",       # ূ
    "\u09c3": "\u201e",  # ৃ -> Windows-1252 0x84 DOUBLE LOW-9 QUOTATION
    "\u09d7": "\u0160",  # ৗ (ৌ length mark) -> Windows-1252 0x8A S CARON
    "\u09cd": "&",       # ্ (hasanta)
    # Bengali danda & digits
    "\u0964": "|",       # ।
    "\u0965": "||",      # ॥
    "\u09e6": "0",
    "\u09e7": "1",
    "\u09e8": "2",
    "\u09e9": "3",
    "\u09ea": "4",
    "\u09eb": "5",
    "\u09ec": "6",
    "\u09ed": "7",
    "\u09ee": "8",
    "\u09ef": "9",
}

_CLUSTER_RE = re.compile(
    r"((?:\u09b0\u09cd)?[\u0995-\u09b9\u09dc-\u09df](?:\u09cd[\u0995-\u09b9\u09dc-\u09df])*)([\u09bf\u09c7\u09c8])"
)
_REPH_RE = re.compile(
    r"\u09b0\u09cd([\u0995-\u09b9\u09dc-\u09df](?:\u09cd[\u0995-\u09b9\u09dc-\u09df])*)"
)
_BENGALI_RUN_RE = re.compile(r"[\u0964\u0965\u0980-\u09ff\u200c\u200d]+")


def normalize_bengali_nfc(text: str) -> str:
    """Normalize Bengali Unicode to NFC and recompose ড়/ঢ়/য় exclusions."""
    norm = unicodedata.normalize("NFC", text)
    # Unicode NFC decomposes U+09DC/U+09DD/U+09DF (Composition Exclusions); recompose them.
    return (
        norm.replace("\u09af\u09bc", "\u09df")
        .replace("\u09a1\u09bc", "\u09dc")
        .replace("\u09a2\u09bc", "\u09dd")
        .replace("\u09c7\u09be", "\u09cb")
        .replace("\u09c7\u09d7", "\u09cc")
        .replace("\u200c", "")
    )


def contains_c1_controls(text: str) -> bool:
    """Return True if text contains invisible C1 control characters U+0080..U+009F."""
    return any(0x80 <= ord(ch) <= 0x9F for ch in text)


def _convert_bengali_segment(segment: str) -> str:
    """Convert a contiguous Bengali Unicode run into Bijoy Classic (SutonnyMJ)."""
    out = normalize_bengali_nfc(segment)
    # 1. Split two-part vowel signs ো (ে+া) and ৌ (ে+ৗ) before reordering
    out = out.replace("\u09cb", "\u09c7\u09be")
    out = out.replace("\u09cc", "\u09c7\u09d7")

    # 2. Move pre-base kars (ি, ে, ৈ) before the consonant/conjunct cluster
    #    Repeat once in case of nested clusters; match greedy cluster before pre-kar.
    out = _CLUSTER_RE.sub(
        lambda m: _PRE_KAR_MAP.get(m.group(2), m.group(2)) + m.group(1),
        out,
    )

    # 3. Handle Reph (র্) by moving © (U+00A9) after the consonant/conjunct cluster
    out = _REPH_RE.sub(lambda m: m.group(1) + "\u00a9", out)

    # 4. Handle Ya-phala (্য) and Ra-phala (্র)
    out = out.replace("\u09cd\u09af", "\u00a8")  # ¨ (U+00A8)
    out = out.replace("\u09cd\u09b0", "\u00ab")  # « (U+00AB)

    # 5. Match single-glyph SutonnyMJ conjuncts longest-first
    for uni_conj, bijoy_glyph in sorted(_CONJUNCT_GLYPHS, key=lambda item: len(item[0]), reverse=True):
        out = out.replace(uni_conj, bijoy_glyph)

    # 6. Map remaining Bengali letters, vowel signs, hasanta, digits, and danda
    return "".join(_CHAR_MAP.get(ch, ch) for ch in out)


def unicode_to_bijoy(text: str) -> str:
    """Convert Unicode Bengali text (preserving spaces, English, and punctuation) to Bijoy."""
    if not text:
        return ""
    # Process word/token runs cleanly so spaces, numbers, and ASCII punctuation stay untouched
    converted = _BENGALI_RUN_RE.sub(lambda m: _convert_bengali_segment(m.group(0)), text)
    if contains_c1_controls(converted):
        raise ValueError("Internal converter error: C1 control character emitted in Bijoy output")
    return converted


def apply_output_encoding(text: str, output_encoding: str = "unicode") -> str:
    """Convert Unicode text to Bijoy only when `output_encoding == 'bijoy'`."""
    if output_encoding == "bijoy":
        return unicode_to_bijoy(text)
    return text


def format_codepoints_hex(text: str) -> str:
    """Format hex Unicode codepoints for DEBUG logging and troubleshooting."""
    return " ".join(f"U+{ord(ch):04X}" for ch in text)


def is_sutonny_mj_installed(qt_families: Iterable[str] | None = None) -> bool:
    """Check whether SutonnyMJ is installed via QFontDatabase families and/or Windows registry."""
    if qt_families is not None:
        for fam in qt_families:
            if "sutonnymj" in fam.lower():
                return True

    if sys.platform == "win32":
        try:
            import winreg

            for root_hive in (winreg.HKEY_LOCAL_MACHINE, winreg.HKEY_CURRENT_USER):
                try:
                    with winreg.OpenKey(
                        root_hive, r"SOFTWARE\Microsoft\Windows NT\CurrentVersion\Fonts"
                    ) as key:
                        idx = 0
                        while True:
                            try:
                                name, val, _ = winreg.EnumValue(key, idx)
                                if "sutonnymj" in str(name).lower() or "sutonnymj" in str(val).lower():
                                    return True
                                idx += 1
                            except OSError:
                                break
                except OSError:
                    continue
        except Exception as exc:
            logger.debug("Registry check for SutonnyMJ failed: %s", exc)
    return False
