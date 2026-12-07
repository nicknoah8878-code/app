"""Unicode Bengali to Bijoy Classic (SutonnyMJ ANSI) converter.

Mapping and contextual rules follow the MIT-licensed OpenBangla/poriborton
Bijoy 2000 / SutonnyMJ specification, representing Windows-1252 bytes 0x80-0x9F
strictly as their Windows-1252 Unicode characters (e.g. 0x86 -> U+2020 DAGGER,
0x87 -> U+2021 DOUBLE DAGGER, 0x89 -> U+2030 PER MILLE, 0x8A -> U+0160 S CARON,
0x9A -> U+0161 s caron, 0x9B -> U+203A SINGLE RIGHT ANGLE QUOTATION) and NEVER
as C1 control characters U+0080..U+009F.

Key contextual rules handled automatically:
    - All ~200+ SutonnyMJ conjuncts (যুক্তবর্ণ), including 3-consonant clusters
      (স্প্র, স্ত্র, ন্ত্র, ন্দ্র, চ্ছ্ব, ক্ষ্ম, গ্ধ্র, etc.), plus ZWNJ/hasanta splits.
    - Word-initial vs mid-word এ-কার / ঐ-কার matra rules:
      word start -> '†' (U+2020) / 'ˆ' (U+02C6) without connecting matra;
      mid-word   -> '‡' (U+2021) / '‰' (U+2030) with connecting matra.
    - Context-aware উ-কার / ঊ-কার / ঋ-কার glyphs and special ligatures
      (গু -> ¸, শু -> ï, হু -> û, হৃ -> ü, ন্তু -> š‘, স্তু -> ¯‘, রু -> i“, রূ -> iƒ).
    - Reph (র্ -> ©), Ya-phala (্য -> ¨), and R+ZWJ+্য (র‍্য -> i¨).
"""

from __future__ import annotations

import logging
import sys
import unicodedata
from typing import Iterable

logger = logging.getLogger(__name__)

# Bengali Unicode constants
_B_ANUSHAR = "\u0982"
_B_CHANDRA = "\u0981"
_B_BISHARGA = "\u0983"
_B_A = "\u0985"
_B_OU = "\u0994"
_B_K = "\u0995"
_B_H = "\u09b9"
_B_RR = "\u09dc"
_B_RH = "\u09dd"
_B_Y = "\u09df"
_B_KHANDATTA = "\u09ce"
_B_AA_KAR = "\u09be"
_B_I_KAR = "\u09bf"
_B_II_KAR = "\u09c0"
_B_U_KAR = "\u09c1"
_B_UU_KAR = "\u09c2"
_B_RRI_KAR = "\u09c3"
_B_E_KAR = "\u09c7"
_B_OI_KAR = "\u09c8"
_B_O_KAR = "\u09cb"
_B_OU_KAR = "\u09cc"
_B_HASANTA = "\u09cd"
_B_DARI = "\u0964"
_B_DDARI = "\u0965"
_ZWJ = "\u200d"
_ZWNJ = "\u200c"

_CURLY_QUOTES = {"\u2018", "\u2019", "\u201c", "\u201d"}

# Complete Bijoy 2000 / SutonnyMJ character & conjunct map (OpenBangla/poriborton, MIT)
_MAP: dict[str, str] = {
    "\u09e6": "0",  # ০
    "\u09e7": "1",  # ১
    "\u09e8": "2",  # ২
    "\u09e9": "3",  # ৩
    "\u09ea": "4",  # ৪
    "\u09eb": "5",  # ৫
    "\u09ec": "6",  # ৬
    "\u09ed": "7",  # ৭
    "\u09ee": "8",  # ৮
    "\u09ef": "9",  # ৯
    "\u09ce": "r",  # ৎ
    "\u0981": "u",  # ঁ
    "\u0982": "s",  # ং
    "\u0983": "t",  # ঃ
    "\u09f3": "$",  # ৳
    # Curly quotation marks (U+2018..U+201D)
    "\u201c": "\u00d2",  # “ -> Ò
    "\u201d": "\u00d3",  # ” -> Ó
    "\u2018": "\u00d4",  # ‘ -> Ô
    "\u2019": "\u00d5",  # ’ -> Õ
    # Independent vowels & consonants
    "\u0985": "A",       # অ
    "\u0986": "Av",      # আ
    "\u0987": "B",       # ই
    "\u0988": "C",       # ঈ
    "\u0989": "D",       # উ
    "\u098a": "E",       # ঊ
    "\u098b": "F",       # ঋ
    "\u098f": "G",       # এ
    "\u0990": "H",       # ঐ
    "\u0993": "I",       # ও
    "\u0994": "J",       # ঔ
    "\u0995": "K",       # ক
    "\u0996": "L",       # খ
    "\u0997": "M",       # গ
    "\u0998": "N",       # ঘ
    "\u0999": "O",       # ঙ
    "\u099a": "P",       # চ
    "\u099b": "Q",       # ছ
    "\u099c": "R",       # জ
    "\u099d": "S",       # ঝ
    "\u099e": "T",       # ঞ
    "\u099f": "U",       # ট
    "\u09a0": "V",       # ঠ
    "\u09a1": "W",       # ড
    "\u09a2": "X",       # ঢ
    "\u09a3": "Y",       # ণ
    "\u09a4": "Z",       # ত
    "\u09a5": "_",       # থ
    "\u09a6": "`",       # দ
    "\u09a7": "a",       # ধ
    "\u09a8": "b",       # ন
    "\u09aa": "c",       # প
    "\u09ab": "d",       # ফ
    "\u09ac": "e",       # ব
    "\u09ad": "f",       # ভ
    "\u09ae": "g",       # ম
    "\u09af": "h",       # য
    "\u09b0": "i",       # র
    "\u09b2": "j",       # ল
    "\u09b6": "k",       # শ
    "\u09b7": "l",       # ষ
    "\u09b8": "m",       # স
    "\u09b9": "n",       # হ
    "\u09dd": "p",       # ঢ়
    "\u09dc": "o",       # ড়
    "\u09df": "q",       # য়
    "\u09af\u09bc": "q",  # য + ়
    # Conjuncts (যুক্তবর্ণ)
    "\u09b8\u09cd\u09aa\u09cd\u09b0": "\u00afc\u00d6",        # স্প্র
    "\u09b8\u09cd\u09a4\u09cd\u09b0": "\u00af\u00bf",         # স্ত্র
    "\u09b8\u09cd\u09a4\u09cd\u09ac": "\u00af\u2014\u00a1",   # স্ত্ব
    "\u09b8\u09cd\u099f\u09cd\u09b0": "\u00f7\u00aa",         # স্ট্র
    "\u09b8\u09cd\u0995\u09cd\u09b0": "\u00af\u0152",         # স্ক্র
    "\u09b7\u09cd\u09aa\u09cd\u09b0": "\u00aec\u00d6",        # ষ্প্র
    "\u09b7\u09cd\u099f\u09cd\u09b0": "\u00f3\u00aa",         # ষ্ট্র
    "\u09b7\u09cd\u0995\u09cd\u09b0": "\u00ae\u0152",         # ষ্ক্র
    "\u09b7\u09cd\u0995\u09cd\u09ac": "\u00ae\u2039\u00a1",   # ষ্ক্ব
    "\u09b6\u09cd\u09b2": "k\u2212",                          # শ্ল
    "\u09ae\u09cd\u09ad\u09cd\u09b0": "\u00a4\u00a3",         # ম্ভ্র
    "\u09ae\u09cd\u09ac\u09cd\u09b0": "\u00a4^\u00aa",        # ম্ব্র
    "\u09ae\u09cd\u09aa\u09cd\u09b0": "\u00a4c\u00d6",        # ম্প্র
    "\u09a8\u09cd\u09a7\u09cd\u09b0": "\u00dc\u00aa",         # ন্ধ্র
    "\u09a8\u09cd\u09a6\u09cd\u09b0": "\u203a`\u00aa",        # ন্দ্র
    "\u09a8\u09cd\u09a6\u09cd\u09ac": "\u203a\u00d8",         # ন্দ্ব
    "\u09a8\u09cd\u09a5\u09cd\u09b0": "\u0161\u2019\u00aa",   # ন্থ্র
    "\u09a8\u09cd\u09a4\u09cd\u09b0": "\u0161\u00bf",         # ন্ত্র
    "\u09a8\u09cd\u09a4\u09cd\u09ac": "\u0161\u2014\u00a1",   # ন্ত্ব
    "\u09a8\u09cd\u09a1\u09cd\u09b0": "\u00db\u00aa",         # ন্ড্র
    "\u09a8\u09cd\u099f\u09cd\u09b0": "\u203aU\u00aa",        # ন্ট্র
    "\u09a8\u09cd\u09b8": "\u00dd",                           # ন্স
    "\u09a6\u09cd\u09ad\u09cd\u09b0": "\u2122\u00a3",         # দ্ভ্র
    "\u09a6\u09cd\u09a6\u09cd\u09ac": "\u00cf\u00a1",         # দ্দ্ব
    "\u09a4\u09cd\u09a4\u09cd\u09b0": "\u00cb\u00ab",         # ত্ত্র
    "\u09a4\u09cd\u09a4\u09cd\u09ac": "\u00cb\u00a1",         # ত্ত্ব
    "\u09a3\u09cd\u09a1\u09cd\u09b0": "\u00ca\u00aa",         # ণ্ড্র
    "\u099c\u09cd\u099c\u09cd\u09ac": "\u00be\u00a1",         # জ্জ্ব
    "\u099a\u09cd\u099b\u09cd\u09b0": "\u201dQ\u00aa",        # চ্ছ্র
    "\u099a\u09cd\u099b\u09cd\u09ac": "\u201dQ\u00a1",        # চ্ছ্ব
    "\u0999\u09cd\u0998\u09cd\u09b0": "\u2022N\u00aa",        # ঙ্ঘ্র
    "\u0999\u09cd\u0995\u09cd\u09b7": "\u2022\u00b6",         # ঙ্ক্ষ
    "\u0997\u09cd\u09a7\u09cd\u09b0": "\u00bb\u00aa",         # গ্ধ্র
    "\u0995\u09cd\u09b7\u09cd\u09ae": "\u00b2",               # ক্ষ্ম
    "\u0995\u09cd\u09b7\u09cd\u09ac": "\u00b6\u00a1",         # ক্ষ্ব
    "\u0995\u09cd\u09b7\u09cd\u09a3": "\u00b6\u00e8",         # ক্ষ্ণ
    "\u0995\u09cd\u09a4\u09cd\u09b0": "\u00b3\u00ab",         # ক্ত্র
    "\u0995\u09cd\u099f\u09cd\u09b0": "\u00b1\u00aa",         # ক্ট্র
    "\u09b9\u09cd\u09b0": "n\u00aa",                          # হ্র
    "\u09b9\u09cd\u09ae": "\u00fe",                           # হ্ম
    "\u09b9\u09cd\u09ac": "n\u0178",                          # হ্ব
    "\u09b9\u09cd\u09a8": "\u00fd",                           # হ্ন
    "\u09b9\u09cd\u09a3": "n\u0153",                          # হ্ণ
    "\u09b9\u09cd\u09b2": "n\u00ac",                          # হ্ল
    "\u09b8\u09cd\u09b2": "\u00af\u00ac",                     # স্ল
    "\u09b8\u09cd\u09b0": "m\u00aa",                          # স্র
    "\u09b8\u09cd\u09ae": "\u00af\u00a7",                     # স্ম
    "\u09b8\u09cd\u09ac": "\u00af^",                          # স্ব
    "\u09b8\u09cd\u09ab": "\u00f9",                           # স্ফ
    "\u09b8\u09cd\u09aa": "\u00afc",                          # স্প
    "\u09b8\u09cd\u09aa\u09cd\u09b2": "\u00afc\u2212",        # স্প্ল
    "\u09b8\u09cd\u09a8": "\u00f8",                           # স্ন
    "\u09b8\u09cd\u09a5": "\u00af\u2019",                     # স্থ
    "\u09b8\u09cd\u09a4": "\u00af\u2014",                     # স্ত
    "\u09b8\u09cd\u099f": "\u00f7",                           # স্ট
    "\u09b8\u09cd\u0996": "\u00f6",                           # স্খ
    "\u09b8\u09cd\u0995": "\u00af\u2039",                     # স্ক
    "\u09b7\u09cd\u09ae": "\u00ae\u00a7",                     # ষ্ম
    "\u09b7\u09cd\u09ac": "\u00ae^",                          # ষ্ব
    "\u09b7\u09cd\u09ab": "\u00f5",                           # ষ্ফ
    "\u09b7\u09cd\u09aa": "\u00aec",                          # ষ্প
    "\u09b7\u09cd\u09a3": "\u00f2",                           # ষ্ণ
    "\u09b7\u09cd\u09a3\u09cd\u09ac": "\u00f2\u00a1",         # ষ্ণ্ব
    "\u09b7\u09cd\u09a0": "\u00f4",                           # ষ্ঠ
    "\u09b7\u09cd\u099f": "\u00f3",                           # ষ্ট
    "\u09b7\u09cd\u0995": "\u00ae\u2039",                     # ষ্ক
    "\u09b6\u09cd\u09b0": "k\u00aa",                          # শ্র
    "\u09b6\u09cd\u09ae": "k\u00a5",                          # শ্ম
    "\u09b6\u09cd\u09ac": "k\u00a6",                          # শ্ব
    "\u09b6\u09cd\u09a8": "k\u0153",                          # শ্ন
    "\u09b6\u09cd\u099b": "\u00f1",                           # শ্ছ
    "\u09b6\u09cd\u099a": "\u00f0",                           # শ্চ
    "\u09b2\u09cd\u09b2": "j\u2212",                          # ল্ল
    "\u09b2\u09cd\u09ae": "j\u00a5",                          # ল্ম
    "\u09b2\u09cd\u09ac": "j\u00a1",                          # ল্ব
    "\u09b2\u09cd\u09aa": "\u00ed",                           # ল্প
    "\u09b2\u09cd\u09a1": "\u00ec",                           # ল্ড
    "\u09b2\u09cd\u099f": "\u00eb",                           # ল্ট
    "\u09b2\u09cd\u0997": "\u00ea",                           # ল্গ
    "\u09b2\u09cd\u0995": "\u00e9",                           # ল্ক
    "\u09b2\u09cd\u09ad": "j\u00a2",                          # ল্ভ
    "\u09b2\u09cd\u09ab": "\u00ee",                           # ল্ফ
    "\u09ae\u09cd\u09b2": "\u00a4\u00ac",                     # ম্ল
    "\u09ae\u09cd\u09b0": "g\u00aa",                          # ম্র
    "\u09ae\u09cd\u09ae": "\u00a4\u00a7",                     # ম্ম
    "\u09ae\u09cd\u09ad": "\u00a4\u00a2",                     # ম্ভ
    "\u09ae\u09cd\u09ac": "\u00a4^",                          # ম্ব
    "\u09ae\u09cd\u09ab": "\u00e7",                           # ম্ফ
    "\u09ae\u09cd\u09aa": "\u00a4c",                          # ম্প
    "\u09ae\u09cd\u09a8": "\u00e6",                           # ম্ন
    "\u09ad\u09cd\u09b0": "\u00e5",                           # ভ্র
    "\u09ad\u09cd\u09ac": "f\u00a1",                          # ভ্ব
    "\u09ad\u09cd\u09b2": "f\u00ac",                          # ভ্ল
    "\u09ac\u09cd\u09b0": "e\u00aa",                          # ব্র
    "\u09ac\u09cd\u09ac": "e\u0178",                          # ব্ব
    "\u09ac\u09cd\u09a7": "\u00e4",                           # ব্ধ
    "\u09ac\u09cd\u09a6": "\u00e3",                           # ব্দ
    "\u09ac\u09cd\u099c": "\u00e2",                           # ব্জ
    "\u09ac\u09cd\u09b2": "e\u00ad",                          # ব্ল
    "\u09ab\u09cd\u09b2": "d\u00ac",                          # ফ্ল
    "\u09ab\u09cd\u09b0": "d\u00ab",                          # ফ্র
    "\u09aa\u09cd\u09b8": "\u00e1",                           # প্স
    "\u09aa\u09cd\u09b0": "c\u00d6",                          # প্র
    "\u09aa\u09cd\u09aa": "\u00e0",                           # প্প
    "\u09aa\u09cd\u09b2": "c\u00ad",                          # প্ল
    "\u09aa\u09cd\u09a8": "c\u0153",                          # প্ন
    "\u09aa\u09cd\u09a4": "\u00df",                           # প্ত
    "\u09aa\u09cd\u099f": "\u00de",                           # প্ট
    "\u09a8\u09cd\u09ae": "b\u00a5",                          # ন্ম
    "\u09a8\u09cd\u09ac": "\u0161^",                          # ন্ব
    "\u09a8\u09cd\u09a8": "b\u0153",                          # ন্ন
    "\u09a8\u09cd\u09b9": "\u203an",                          # ন্হ
    "\u09a8\u09cd\u09a7": "\u00dc",                           # ন্ধ
    "\u09a8\u09cd\u09a6": "\u203a`",                          # ন্দ
    "\u09a8\u09cd\u09a5": "\u0161\u2019",                     # ন্থ
    "\u09a8\u09cd\u09a4": "\u0161\u2014",                     # ন্ত
    "\u09a8\u09cd\u09a1": "\u00db",                           # ন্ড
    "\u09a8\u09cd\u09a0": "\u00da",                           # ন্ঠ
    "\u09a8\u09cd\u099f": "\u203aU",                          # ন্ট
    "\u09a7\u09cd\u09b0": "a\u00aa",                          # ধ্র
    "\u09a7\u09cd\u09ae": "a\u00a5",                          # ধ্ম
    "\u09a7\u09cd\u09ac": "a\u0178",                          # ধ্ব
    "\u09a7\u09cd\u09a8": "a\u0153",                          # ধ্ন
    "\u09a6\u09cd\u09b0": "`\u00aa",                          # দ্র
    "\u09a6\u09cd\u09ae": "\u00d9",                           # দ্ম
    "\u09a6\u09cd\u09ad": "\u2122\u00a2",                     # দ্ভ
    "\u09a6\u09cd\u09ac": "\u00d8",                           # দ্ব
    "\u09a6\u09cd\u09a7": "\u00d7",                           # দ্ধ
    "\u09a6\u09cd\u09a6": "\u00cf",                           # দ্দ
    "\u09a6\u09cd\u0998": "\u2122N",                          # দ্ঘ
    "\u09a6\u09cd\u0997": "\u02dcM",                          # দ্গ
    "\u09a5\u09cd\u09b0": "_\u00aa",                          # থ্র
    "\u09a5\u09cd\u09ac": "_\u00a1",                          # থ্ব
    "\u09a4\u09cd\u09b0": "\u00ce",                           # ত্র
    "\u09a4\u09cd\u09ae": "\u00cd",                           # ত্ম
    "\u09a4\u09cd\u09ac": "Z\u00a1",                          # ত্ব
    "\u09a4\u09cd\u09a8": "Z\u0153",                          # ত্ন
    "\u09a4\u09cd\u09a5": "\u00cc",                           # ত্থ
    "\u09a4\u09cd\u09a4": "\u00cb",                           # ত্ত
    "\u09a3\u09cd\u09ae": "Y\u00a5",                          # ণ্ম
    "\u09a3\u09cd\u09ac": "Y\u00a1",                          # ণ্ব
    "\u09a3\u09cd\u09a3": "Y\u00e8",                          # ণ্ণ
    "\u09a3\u09cd\u09a2": "YX",                               # ণ্ঢ
    "\u09a3\u09cd\u09a1": "\u00ca",                           # ণ্ড
    "\u09a3\u09cd\u09a0": "\u00c9",                           # ণ্ঠ
    "\u09a3\u09cd\u099f": "\u00c8",                           # ণ্ট
    "\u09a2\u09cd\u09b0": "X\u00aa",                          # ঢ্র
    "\u09a1\u09cd\u09b0": "W\u00aa",                          # ড্র
    "\u09a1\u09cd\u09ac": "W\u00a1",                          # ড্ব
    "\u09a1\u09cd\u09a1": "\u00c7",                           # ড্ড
    "\u09a1\u09cd\u09ae": "W\u00a5",                          # ড্ম
    "\u09a8\u09cd\u09a1\u09cd\u09ac": "\u00db\u00a1",         # ন্ড্ব
    "\u099f\u09cd\u09b0": "U\u00aa",                          # ট্র
    "\u099f\u09cd\u09ae": "U\u00a5",                          # ট্ম
    "\u099f\u09cd\u09ac": "U\u00a1",                          # ট্ব
    "\u099f\u09cd\u099f": "\u00c6",                           # ট্ট
    "\u099e\u09cd\u099d": "\u00c5",                           # ঞ্ঝ
    "\u099e\u09cd\u099c": "\u00c4",                           # ঞ্জ
    "\u099e\u09cd\u099b": "\u00c3",                           # ঞ্ছ
    "\u099e\u09cd\u099a": "\u00c2",                           # ঞ্চ
    "\u099c\u09cd\u09b0": "R\u00aa",                          # জ্র
    "\u099c\u09cd\u09ac": "R\u00a1",                          # জ্ব
    "\u099c\u09cd\u099e": "\u00c1",                           # জ্ঞ
    "\u099c\u09cd\u099d": "\u00c0",                           # জ্ঝ
    "\u099c\u09cd\u099c": "\u00be",                           # জ্জ
    "\u099a\u09cd\u09ac": "\u201d\u00a1",                     # চ্ব
    "\u099a\u09cd\u099e": "\u201dT",                          # চ্ঞ
    "\u099a\u09cd\u099b": "\u201dQ",                          # চ্ছ
    "\u099a\u09cd\u099a": "\u201dP",                          # চ্চ
    "\u0999\u09cd\u09ae": "\u2022g",                          # ঙ্ম
    "\u0999\u09cd\u0998": "\u2022N",                          # ঙ্ঘ
    "\u0999\u09cd\u0997": "\u00bd",                           # ঙ্গ
    "\u0999\u09cd\u0996": "\u2022L",                          # ঙ্খ
    "\u0999\u09cd\u0995": "\u00bc",                           # ঙ্ক
    "\u0998\u09cd\u09b0": "N\u00aa",                          # ঘ্র
    "\u0998\u09cd\u09a8": "N\u0153",                          # ঘ্ন
    "\u0997\u09cd\u09b0": "M\u00d6",                          # গ্র
    "\u0997\u09cd\u09ae": "M\u00a5",                          # গ্ম
    "\u0997\u09cd\u09ac": "M\u00a6",                          # গ্ব
    "\u0997\u09cd\u09a8": "M\u0153",                          # গ্ন
    "\u0997\u09cd\u09b2": "M\u2212",                          # গ্ল
    "\u0997\u09cd\u09a7": "\u00bb",                           # গ্ধ
    "\u0996\u09cd\u09b0": "L\u00aa",                          # খ্র
    "\u0995\u09cd\u09b8": "\u00b7",                           # ক্স
    "\u0995\u09cd\u09b7": "\u00b6",                           # ক্ষ
    "\u0995\u09cd\u09b2": "K\u00ac",                          # ক্ল
    "\u0995\u09cd\u09a8": "K\u00e8",                          # ক্ন
    "\u0995\u09cd\u09b0": "\u00b5",                           # ক্র
    "\u0995\u09cd\u09ae": "\u00b4",                           # ক্ম
    "\u0995\u09cd\u09ac": "K\u00a1",                          # ক্ব
    "\u0995\u09cd\u09a4": "\u00b3",                           # ক্ত
    "\u0995\u09cd\u099f": "\u00b1",                           # ক্ট
    "\u0995\u09cd\u0995": "\u00b0",                           # ক্ক
    "\u09dc\u09cd\u0997": "\u00ff",                           # ড়্গ
}

_BASE_LINE_RIGHT_CHARS = frozenset(
    {
        "খ",
        "গ",
        "ঘ",
        "ন",
        "ণ",
        "থ",
        "দ",
        "ধ",
        "প",
        "ব",
        "ম",
        "য",
        "র",
        "ল",
        "শ",
        "ষ",
        "স",
        "হ",
        "য়",
    }
)

_SPECIAL_R_FOLA = frozenset(
    {
        "শ্র",
        "দ্র",
        "গ্র",
        "ত্র",
        "জ্র",
        "থ্র",
        "ধ্র",
        "প্র",
        "ব্র",
        "ভ্র",
        "ম্র",
        "স্র",
        "ন্দ্র",
        "ম্প্র",
        "ষ্প্র",
        "স্প্র",
    }
)

_SPECIAL_L_FOLA = frozenset({"গ্ল", "প্ল", "ব্ল", "শ্ল", "স্ল"})


def normalize_bengali_nfc(text: str) -> str:
    """Normalize Bengali Unicode to NFC and recompose ড়/ঢ়/য়/ো/ৌ sequences."""
    norm = unicodedata.normalize("NFC", text)
    # Unicode NFC decomposes U+09DC/U+09DD/U+09DF (Composition Exclusions); recompose them.
    return (
        norm.replace("\u09af\u09bc", "\u09df")
        .replace("\u09a1\u09bc", "\u09dc")
        .replace("\u09a2\u09bc", "\u09dd")
        .replace("\u09c7\u09be", "\u09cb")
        .replace("\u09c7\u09d7", "\u09cc")
    )


def contains_c1_controls(text: str) -> bool:
    """Return True if text contains invisible C1 control characters U+0080..U+009F."""
    return any(0x80 <= ord(ch) <= 0x9F for ch in text)


def _is_kar(c: str) -> bool:
    return _B_AA_KAR <= c <= _B_OU_KAR


def _is_front_kar(c: str) -> bool:
    return c in (_B_I_KAR, _B_E_KAR, _B_OI_KAR)


def _is_vowel(c: str) -> bool:
    return _B_A <= c <= _B_OU


def _is_consonant(c: str) -> bool:
    return (_B_K <= c <= _B_H) or (c in (_B_RR, _B_RH, _B_Y))


def _is_bengali_word_char(c: str) -> bool:
    return (
        _is_consonant(c)
        or _is_vowel(c)
        or _is_kar(c)
        or c in (_B_HASANTA, _B_KHANDATTA, _B_ANUSHAR, _B_CHANDRA, _B_BISHARGA, _ZWJ, _ZWNJ)
    )


def _is_front_facing(preceding: str) -> bool:
    """Return True when এ-কার/ঐ-কার sits on the leading consonant/conjunct of a word."""
    if not preceding:
        return True

    encountered_hasanta = False
    encountered_consonant = False

    for c in reversed(preceding):
        if c == _B_HASANTA:
            encountered_hasanta = True
            continue
        if _is_consonant(c) and encountered_consonant and not encountered_hasanta:
            return False
        if _is_consonant(c):
            encountered_consonant = True
            encountered_hasanta = False
            continue
        if c.isspace() or not _is_bengali_word_char(c):
            break
        if _is_vowel(c) or _is_kar(c) or c in (_B_KHANDATTA, _B_ANUSHAR, _B_BISHARGA):
            return False

    return True


def _last(text: str, n: int) -> str | None:
    if not text:
        return None
    return text[-n:] if len(text) >= n else text


def _replace_kar(kar: str, front: bool, preceding: str) -> str:
    if kar == _B_AA_KAR:
        return "v"
    if kar == _B_II_KAR:
        return "x"
    if kar == _B_I_KAR:
        return "w"
    if kar == _B_E_KAR:
        return "\u2020" if front else "\u2021"  # † (word-start) vs ‡ (mid-word)
    if kar == _B_OI_KAR:
        return "\u02c6" if front else "\u2030"  # ˆ (word-start) vs ‰ (mid-word)

    if kar == _B_U_KAR:
        if preceding == "র":
            return "\u201c"  # “
        tail1 = _last(preceding, 1)
        if tail1 == "র":
            if _last(preceding, 3) in _SPECIAL_R_FOLA or _last(preceding, 5) in _SPECIAL_R_FOLA:
                return "\u201c"
            return "y"
        if tail1 == "ল":
            if _last(preceding, 3) in _SPECIAL_L_FOLA or _last(preceding, 5) == "স্প্ল":
                return "\u201c"
            return "y"
        if tail1 == "ণ":
            return "z" if _last(preceding, 3) == "ষ্ণ" else "y"
        if tail1 == "ষ":
            return "z" if _last(preceding, 3) == "ক্ষ" else "y"
        if tail1 in _BASE_LINE_RIGHT_CHARS:
            return "y"
        if tail1 in ("ড়", "ঢ়"):
            return "\u2013"  # –
        return "z"

    if kar == _B_UU_KAR:
        if preceding == "র":
            return "\u0192"  # ƒ
        tail1 = _last(preceding, 1)
        if tail1 == "র":
            if _last(preceding, 3) in _SPECIAL_R_FOLA or _last(preceding, 5) in _SPECIAL_R_FOLA:
                return "\u0192"
            return "~"
        if tail1 == "ল":
            if _last(preceding, 3) in _SPECIAL_L_FOLA or _last(preceding, 5) == "স্প্ল":
                return "\u0192"
            return "~"
        if tail1 == "ষ":
            return "\u201a" if _last(preceding, 3) == "ক্ষ" else "~"
        if tail1 in _BASE_LINE_RIGHT_CHARS:
            return "~"
        return "\u201a"  # ‚

    if kar == _B_RRI_KAR:
        tail1 = _last(preceding, 1)
        if tail1 in _BASE_LINE_RIGHT_CHARS:
            return "\u201e"  # „
        return "\u2026"  # …

    return kar


def _lookup_or_compose_fallback(cluster: str) -> str:
    """Resolve `cluster` from `_MAP`, falling back gracefully on ultra-rare conjuncts."""
    mapped = _MAP.get(cluster)
    if mapped is not None:
        return mapped
    if _B_HASANTA not in cluster:
        return cluster
    # Fallback for any unlisted 3+ consonant conjunct: keep longest known prefix + '&'
    idx = cluster.rfind(_B_HASANTA)
    while idx > 0:
        prefix = cluster[:idx]
        if prefix in _MAP:
            rest = cluster[idx + 1 :]
            return _MAP[prefix] + "&" + _lookup_or_compose_fallback(rest)
        idx = cluster.rfind(_B_HASANTA, 0, idx)
    parts = cluster.split(_B_HASANTA)
    return "&".join(_MAP.get(part, part) for part in parts)


def _flush_buffer(buf: list[str], out: list[str]) -> None:
    if not buf:
        return
    s = "".join(buf)
    buf.clear()

    reph = False
    z_fola = False
    hasanta = False

    if s.startswith("র্"):
        s = s[2:]
        reph = True

    if s.startswith("র\u200d"):
        s = "র" + s[2:]

    if s.endswith("্য"):
        s = s[:-2]
        z_fola = True

    if s.endswith(_B_HASANTA):
        s = s[:-1]
        hasanta = True

    if s:
        out.append(_lookup_or_compose_fallback(s))

    if z_fola:
        out.append("\u00a8")  # ¨
    if reph:
        out.append("\u00a9")  # ©
    if hasanta:
        out.append("&")


def unicode_to_bijoy(text: str) -> str:
    """Convert Unicode Bengali text (preserving spaces, English, and punctuation) to Bijoy."""
    if not text:
        return ""

    normalized = normalize_bengali_nfc(text)
    out: list[str] = []
    buf: list[str] = []
    encountered_hasanta = False

    for pos, c in enumerate(normalized):
        if c == _B_O_KAR:
            out.append(_replace_kar(_B_E_KAR, _is_front_facing(normalized[:pos]), ""))
            _flush_buffer(buf, out)
            out.append("v")
        elif c == _B_OU_KAR:
            out.append(_replace_kar(_B_E_KAR, _is_front_facing(normalized[:pos]), ""))
            _flush_buffer(buf, out)
            out.append("\u0160")  # Š
        elif _is_front_kar(c):
            out.append(_replace_kar(c, _is_front_facing(normalized[:pos]), ""))
            _flush_buffer(buf, out)
        elif c == _B_U_KAR and "".join(buf) == "গ":
            out.append("\u00b8")  # ¸
            buf.clear()
        elif c == _B_U_KAR and "".join(buf) == "শ":
            out.append("\u00ef")  # ï
            buf.clear()
        elif c == _B_U_KAR and "".join(buf) == "হ":
            out.append("\u00fb")  # û
            buf.clear()
        elif c == _B_U_KAR and len(buf) >= 2 and buf[-2] == _B_HASANTA and buf[-1] == "ত" and "".join(buf) in ("ন্ত", "স্ত", "র্ন্ত", "র্স্ত"):
            reph_tail = "".join(buf).startswith("র্")
            _flush_buffer(buf, out)
            if reph_tail and len(out) >= 2 and out[-1] == "\u00a9" and out[-2].endswith("\u2014"):
                out[-2] = out[-2][:-1] + "\u2018"  # ‘
            elif out and out[-1].endswith("\u2014"):
                out[-1] = out[-1][:-1] + "\u2018"  # ‘
            else:
                out.append("z")
        elif c == _B_RRI_KAR and "".join(buf) == "হ":
            out.append("\u00fc")  # ü
            buf.clear()
        elif _is_kar(c):
            preceding_buf = "".join(buf)
            kar = _replace_kar(c, False, preceding_buf)
            _flush_buffer(buf, out)
            out.append(kar)
        elif c == _B_HASANTA:
            encountered_hasanta = True
            buf.append(_B_HASANTA)
        elif c == _B_DARI:
            _flush_buffer(buf, out)
            out.append("|")
        elif c == _B_DDARI:
            _flush_buffer(buf, out)
            out.append("\\")
        elif c == _ZWJ:
            buf.append(_ZWJ)
        elif c == _ZWNJ:
            if buf and buf[-1] == _B_HASANTA:
                buf.pop()
                _flush_buffer(buf, out)
                out.append("&")
                encountered_hasanta = False
        elif encountered_hasanta:
            buf.append(c)
            encountered_hasanta = False
        elif ("\u0980" <= c <= "\u09ff") or (c in _CURLY_QUOTES):
            _flush_buffer(buf, out)
            buf.append(c)
        else:
            _flush_buffer(buf, out)
            out.append(c)

    if buf:
        _flush_buffer(buf, out)

    converted = "".join(out)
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
