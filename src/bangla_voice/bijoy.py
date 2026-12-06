"""Unicode Bengali to Bijoy Classic (SutonnyMJ ANSI) converter."""

from __future__ import annotations

import logging
import re
from typing import Optional

logger = logging.getLogger(__name__)

_CONVERTER_INSTANCE: Optional[object] = None

# Minimal pure-Python fallback table used only if bijoy2unicode package is absent in local dev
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
    "স": "m", "হ": "n", "ড়": "o", "ঢ়": "p", "য়": "q",
    "ৎ": "r", "ং": "s", "ঃ": "t", "ঁ": "u",
    "া": "v", "ী": "x", "ু": "z", "ূ": "~", "ৃ": "\u201e",
    "্": "&", "।": "|",
    "০": "0", "১": "1", "২": "2", "৩": "3", "৪": "4",
    "৫": "5", "৬": "6", "৭": "7", "৮": "8", "৯": "9",
}
_FALLBACK_CONJUNCTS = {
    "ক্ষ": "\u00b6", "জ্ঞ": "\u00c1", "ক্ত": "\u00b3", "ন্ত": "\u0161\u00cd",
    "ন্দ": "\u203a`", "ঙ্গ": "\u00bd", "ঙ্ক": "\u00bc", "ষ্ট": "\u00f4",
    "স্ত": "\u00af", "স্ব": "\u00af^", "ত্র": "\u00ce", "শ্র": "k\u00ab",
    "প্র": "c\u00ab", "ক্র": "K\u00ab", "গ্র": "M\u00ab", "ব্র": "e\u00ab",
}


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
    """Best-effort pure-Python Unicode->Bijoy converter if bijoy2unicode is not installed."""
    out = text
    # Split O-kar and Ou-kar into pre-base E-kar + post-base A/Ou sign
    out = out.replace("\u09cb", "\u09c7\u09be")
    out = out.replace("\u09cc", "\u09c7\u09d7")
    # Move pre-base kar signs before preceding consonant/conjunct cluster
    out = re.sub(
        r"([\u0995-\u09b9\u09dc-\u09df](?:\u09cd[\u0995-\u09b9\u09dc-\u09df])*)([\u09bf\u09c7\u09c8])",
        lambda m: _FALLBACK_VOWEL_KARS_PRE.get(m.group(2), m.group(2)) + m.group(1),
        out,
    )
    # Move Reph (র্) after the following consonant cluster as ©
    out = re.sub(
        r"\u09b0\u09cd([\u0995-\u09b9\u09dc-\u09df](?:\u09cd[\u0995-\u09b9\u09dc-\u09df])*)",
        lambda m: m.group(1) + "\u00a9",
        out,
    )
    # Ya-phala (্য) and Ra-phala (্র)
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
    conv = _get_bijoy_converter()
    if conv is not None:
        try:
            return str(conv.convertUnicodeToBijoy(text))
        except Exception as exc:
            logger.warning("bijoy2unicode conversion failed (%s); using fallback.", exc)
    return _fallback_unicode_to_bijoy(text)


def apply_output_encoding(text: str, output_encoding: str = "unicode") -> str:
    """Return Unicode or Bijoy-converted text according to user configuration."""
    if output_encoding == "bijoy":
        return convert_unicode_to_bijoy(text)
    return text
