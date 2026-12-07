"""Compatibility wrapper re-exporting Mode A SherpaEngine as RecognizerWorker."""

from __future__ import annotations

from bangla_voice.engines.sherpa_engine import SherpaEngine as RecognizerWorker
from bangla_voice.engines.sherpa_engine import create_online_recognizer
from bangla_voice.live_commit import post_process_final_text

__all__ = ["RecognizerWorker", "create_online_recognizer", "post_process_final_text"]
