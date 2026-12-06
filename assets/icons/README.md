# Application & Tray Icons

Run `python scripts/generate_icons.py` to generate:
- `app.ico` (multi-size Windows icon)
- `tray_idle.png` (grey idle microphone icon)
- `tray_listening.png` (red active microphone icon)

The GitHub Actions workflow runs `scripts/generate_icons.py` automatically before packaging.
