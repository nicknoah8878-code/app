"""Unicode Bengali to Bijoy Classic (SutonnyMJ ANSI) converter and RTF builder."""

from __future__ import annotations

import logging
import re
import unicodedata
from typing import Optional

logger = logging.getLogger(__name__)

_CONVERTER_INSTANCE: Optional[object] = None

_FALLBACK_VOWEL_KARS_PRE = {"\u09bf": "w", "\u09c7": "\u2020", "\u09c8": "\u2030"}
_FALLBACK_CONSONANTS = {
    "অ": "A", "আ": "Av", "ই": "B", "ঈ": "C", "উ": "D", "ঊ": "E", "ঋ": "F",
    "এ": "G", "ঐ": "H", "ও": "I", "ঔ": "J",
    "ক": "K", "খ": "L", "গ": "M", "ঘ": "N", "ঙ": "O",
    "চ": "P", "ছ": "Q", "জ": "R", "ঝ": "S", "ঞ": "T",
    "ট": "U", "ঠ": "V", "ড": "W", "ঢ": "X", "ণ": "Y",
    "ত": "Z", "থ": "_", "দ": "`", "ধ": "a", "ন": "b",
    "প": "c", "ফ": "d", "ব": "e", "ভ": "f", "ম": "g",
    "য": "h", "র": "i", "ল": "j", "শ": "k", "ষ": "l",
    "স": "m", "হ": "n", "\u09dc": "o", "\u09dd": "p", "\u09df": "q",
    "ৎ": "r", "ং": "s", "ঃ": "t", "ঁ": "u",
    "া": "v", "ী": "x", "ু": "z", "ূ": "~", "ৃ": "\u201e",
    "্": "&", "।": "|",
    "০": "0", "১": "1", "২": "2", "৩": "3", "৪": "4",
    "৫": "5", "৬": "6", "৭": "7", "৮": "8", "৯": "9",
}
_FALLBACK_CONJUNCTS = {
    "ক্ষ": "\u00b6", "জ্ঞ": "\u00c1", "ক্ত": "\u00b3", "ন্ত": "\u0161\u00cd",
    "ন্দ": "\u203a`", "ঙ্গ": "\u00bd", "ঙ্ক": "\u00bc", "ষ্ট": "\u00f4",
    "ষ্ঠ": "\u00f5", "স্ত": "\u00af\u00cd", "স্ব": "\u00af^", "ত্র": "\u00ce",
    "শ্র": "k\u00ab", "প্র": "c\u00ab", "ক্র": "K\u00ab", "গ্র": "M\u00ab",
    "ব্র": "e\u00ab", "দ্র": "`\u00ab", "ত্ত": "\u00cb", "দ্দ": "\u00d8",
    "দ্ধ": "\u00d7", "ন্ন": "\u00e3", "ন্ম": "\u00e4", "ম্প": "\u00ec",
    "ম্ব": "\u00ef", "ল্ল": "\u00f9", "হ্ম": "\u00fd",
}


def _normalize_bengali_unicode(text: str) -> str:
    """Normalize decomposed characters (e.g. য+় -> য়) before Bijoy conversion."""
    norm = unicodedata.normalize("NFC", text)
    # Note: U+09DC (ড়), U+09DD (ঢ়), U+09DF (য়) are Unicode NFC composition exclusions,
    # so NFC decomposes them; recompose explicitly to single codepoints after NFC.
    norm = (
        norm.replace("\u09af\u09bc", "\u09df")
        .replace("\u09a1\u09bc", "\u09dc")
        .replace("\u09a2\u09bc", "\u09dd")
        .replace("\u09c7\u09be", "\u09cb")
        .replace("\u09c7\u09d7", "\u09cc")
        .replace("\u200c", "")
    )
    return norm


def _get_bijoy_converter() -> Optional[object]:
    global _CONVERTER_INSTANCE
    if _CONVERTER_INSTANCE is not None:
        return _CONVERTER_INSTANCE
    try:
        from bijoy2unicode import converter

        _CONVERTER_INSTANCE = converter.Unicode()
        return _CONVERTER_INSTANCE
    except Exception as exc:
        logger.warning("bijoy2unicode not available (%s); using built-in fallback converter.", exc)
        return None


def _fallback_unicode_to_bijoy(text: str) -> str:
    """Pure-Python Unicode->Bijoy converter used if bijoy2unicode is absent or misses chars."""
    out = _normalize_bengali_unicode(text)
    out = out.replace("\u09cb", "\u09c7\u09be")
    out = out.replace("\u09cc", "\u09c7\u09d7")
    out = re.sub(
        r"([\u0995-\u09b9\u09dc-\u09df](?:\u09cd[\u0995-\u09b9\u09dc-\u09df])*)([\u09bf\u09c7\u09c8])",
        lambda m: _FALLBACK_VOWEL_KARS_PRE.get(m.group(2), m.group(2)) + m.group(1),
        out,
    )
    out = re.sub(
        r"\u09b0\u09cd([\u0995-\u09b9\u09dc-\u09df](?:\u09cd[\u0995-\u09b9\u09dc-\u09df])*)",
        lambda m: m.group(1) + "\u00a9",
        out,
    )
    out = out.replace("\u09cd\u09af", "\u00a8")
    out = out.replace("\u09cd\u09b0", "\u00ab")
    for uni, bij in _FALLBACK_CONJUNCTS.items():
        out = out.replace(uni, bij)
    out = out.replace("\u09d7", "\u0160")
    return "".join(_FALLBACK_CONSONANTS.get(ch, ch) for ch in out)


def convert_unicode_to_bijoy(text: str) -> str:
    """Convert Bengali Unicode text into Bijoy Classic (SutonnyMJ) encoding."""
    if not text:
        return ""
    normalized = _normalize_bengali_unicode(text)
    conv = _get_bijoy_converter()
    if conv is not None:
        try:
            converted = str(conv.convertUnicodeToBijoy(normalized))
            # Clean up any leftover Unicode Bengali codepoints if bijoy2unicode missed them
            if any("\u0980" <= ch <= "\u09ff" for ch in converted):
                converted = _fallback_unicode_to_bijoy(converted)
            return converted
        except Exception as exc:
            logger.warning("bijoy2unicode conversion failed (%s); using fallback.", exc)
    return _fallback_unicode_to_bijoy(normalized)


def apply_output_encoding(text: str, output_encoding: str = "unicode") -> str:
    """Return Unicode or Bijoy-converted text according to user configuration."""
    if output_encoding == "bijoy":
        return convert_unicode_to_bijoy(text)
    return text


def build_sutonny_rtf(bijoy_text: str) -> bytes:
    """Build an ANSI/cp1252 RTF payload tagged with SutonnyMJ for Microsoft Word."""
    cp_bytes = bijoy_text.encode("cp1252", errors="replace")
    parts: list[str] = [
        r"{\rtf1\ansi\ansicpg1252\deff0{\fonttbl{\f0\fnil\fcharset0 SutonnyMJ;}}\f0 "
    ]
    for b in cp_bytes:
        if b == 0x5C:  # '\'
            parts.append(r"\\")
        elif b == 0x7B:  # '{'
            parts.append(r"\{")
        elif b == 0x7D:  # '}'
            parts.append(r"\}")
        elif b == 0x0A:
            parts.append(r"\line ")
        elif b == 0x0D:
            continue
        elif 0x20 <= b <= 0x7E:
            parts.append(chr(b))
        else:
            parts.append(f"\\'{b:02x}")
    parts.append("}")
    return "".join(parts).encode("ascii")
