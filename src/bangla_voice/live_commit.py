"""Pure-Python live word commit tracker for zero-backspace streaming dictation."""

from __future__ import annotations


def post_process_final_text(text: str) -> str:
    """Normalize finalized phrase text.

    Extension point: a future voice_commands module (e.g. spoken 'দাঁড়ি', 'কমা',
    'নতুন লাইন') can transform `text` here before it is typed.
    """
    return text.strip()


class LiveCommitTracker:
    """Commits completed whitespace-delimited words forward without ever sending Backspace."""

    def __init__(self, enabled: bool = True, stability_hits: int = 2) -> None:
        self.enabled = enabled
        self.stability_hits = max(1, stability_hits)
        self._committed = ""
        self._candidate = ""
        self._hits = 0

    def reset(self) -> None:
        self._committed = ""
        self._candidate = ""
        self._hits = 0

    def step(self, current_text: str) -> str:
        """Return newly stabilized words to type immediately, or empty string."""
        if not self.enabled:
            return ""
        clean = current_text.strip()
        last_space = clean.rfind(" ")
        if last_space <= 0:
            return ""

        prefix = clean[:last_space].strip()
        if not prefix or not prefix.startswith(self._committed):
            return ""
        if len(prefix) <= len(self._committed):
            return ""

        if prefix == self._candidate:
            self._hits += 1
        else:
            self._candidate = prefix
            self._hits = 1

        if self._hits >= self.stability_hits:
            delta = prefix[len(self._committed) :].strip()
            self._committed = prefix
            return post_process_final_text(delta)
        return ""

    def flush_remainder(self, current_text: str) -> str:
        """Return remaining uncommitted words at endpoint or stop."""
        clean = current_text.strip()
        if not clean:
            self.reset()
            return ""
        if self._committed and clean.startswith(self._committed):
            rem = clean[len(self._committed) :].strip()
        elif self._committed and len(clean) <= len(self._committed):
            rem = ""
        elif self._committed:
            c_words = self._committed.split()
            n_words = clean.split()
            common = 0
            for cw, nw in zip(c_words, n_words):
                if cw == nw:
                    common += 1
                else:
                    break
            rem = " ".join(n_words[common:]) if common > 0 else clean
        else:
            rem = clean
        self.reset()
        return post_process_final_text(rem)
