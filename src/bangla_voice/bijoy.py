"""Backwards-compatible re-export wrapper for bijoy_converter."""

from bangla_voice.bijoy_converter import (
    apply_output_encoding,
    contains_c1_controls,
    format_codepoints_hex,
    is_sutonny_mj_installed,
    normalize_bengali_nfc,
    unicode_to_bijoy,
    unicode_to_bijoy as convert_unicode_to_bijoy,
)

__all__ = [
    "apply_output_encoding",
    "contains_c1_controls",
    "convert_unicode_to_bijoy",
    "format_codepoints_hex",
    "is_sutonny_mj_installed",
    "normalize_bengali_nfc",
    "unicode_to_bijoy",
]
