"""Bengali (default) and English UI localization strings."""

from __future__ import annotations

STRINGS: dict[str, dict[str, str]] = {
    "bn": {
        "app_title": "বাংলা ভয়েস টাইপিং",
        "tray_idle": "বাংলা ভয়েস টাইপিং — প্রস্তুত ({hotkey})",
        "tray_listening": "বাংলা ভয়েস টাইপিং — শুনছে... ({hotkey})",
        "menu_start": "শুরু করুন ({hotkey})",
        "menu_stop": "থামুন ({hotkey})",
        "menu_show_bar": "ভাসমান বার দেখান",
        "menu_hide_bar": "ভাসমান বার লুকান",
        "menu_encoding_unicode": "মোড: ইউনিকোড",
        "menu_encoding_bijoy": "মোড: বিজয় (SutonnyMJ)",
        "menu_settings": "সেটিংস",
        "menu_about": "সম্পর্কে",
        "menu_quit": "বন্ধ করুন",
        "overlay_idle": "প্রস্তুত — শুরু করতে ক্লিক করুন বা {hotkey} চাপুন",
        "overlay_listening": "শুনছে... বাংলায় বলুন",
        "overlay_loading": "মডেল লোড হচ্ছে...",
        "overlay_btn_start": "শুরু",
        "overlay_btn_stop": "থামুন",
        "overlay_tip_settings": "সেটিংস",
        "overlay_tip_hide": "ট্রে-তে লুকান",
        "overlay_tip_encoding": "ইউনিকোড ↔ বিজয় (SutonnyMJ) পরিবর্তন করুন",
        "mode_unicode": "ইউনিকোড",
        "mode_bijoy": "বিজয় (SutonnyMJ)",
        "notify_started": "ভয়েস টাইপিং চালু হয়েছে। বাংলায় কথা বলুন।",
        "notify_stopped": "ভয়েস টাইপিং বন্ধ হয়েছে।",
        "notify_already_running": "অ্যাপটি ইতিমধ্যে চালু আছে।",
        "err_model_missing_title": "বাংলা স্পিচ মডেল পাওয়া যায়নি",
        "err_model_missing_body": (
            "বাংলা স্পিচ মডেল ফাইল পাওয়া যায়নি:\n{path}\n\n"
            "আপনি কি এখন ইন্টারনেট থেকে মডেলটি ডাউনলোড করতে চান? "
            "(একবার ডাউনলোড হয়ে গেলে অ্যাপটি সম্পূর্ণ অফলাইনে চলবে।)"
        ),
        "btn_download_now": "এখনই ডাউনলোড করুন",
        "btn_later": "পরে",
        "dlg_dl_title": "বাংলা মডেল ডাউনলোড",
        "dlg_dl_preparing": "ডাউনলোড শুরু হচ্ছে...",
        "dlg_dl_downloading": "মডেল ডাউনলোড হচ্ছে... {downloaded:.1f} MB / {total:.1f} MB",
        "dlg_dl_downloading_unknown": "মডেল ডাউনলোড হচ্ছে... {downloaded:.1f} MB",
        "dlg_dl_retrying": "সংযোগ বিচ্ছিন্ন হয়েছে, আবার চেষ্টা করা হচ্ছে ({attempt}/3)...",
        "dlg_dl_extracting": "ফাইল আনজিপ করা হচ্ছে, অনুগ্রহ করে অপেক্ষা করুন...",
        "dlg_dl_verifying": "মডেল ফাইল যাচাই করা হচ্ছে...",
        "dlg_dl_success": "বাংলা মডেল সফলভাবে ইনস্টল হয়েছে! এখন সম্পূর্ণ অফলাইনে ব্যবহার করতে পারবেন।",
        "dlg_dl_no_internet": (
            "ইন্টারনেট সংযোগ পাওয়া যায়নি বা সার্ভারের সাথে যোগাযোগ করা যায়নি।\n\n"
            "অনুগ্রহ করে ইন্টারনেট সংযোগ পরীক্ষা করে আবার চেষ্টা করুন।\nবিস্তারিত: {detail}"
        ),
        "dlg_dl_failed": "মডেল ডাউনলোড বা আনজিপ করতে সমস্যা হয়েছে:\n{detail}",
        "dlg_dl_cancelled": "ডাউনলোড বাতিল করা হয়েছে।",
        "err_no_mic_title": "মাইক্রোফোন পাওয়া যায়নি",
        "err_no_mic_body": "কোনো কার্যকর মাইক্রোফোন শনাক্ত করা যায়নি। অনুগ্রহ করে মাইক্রোফোন সংযুক্ত করে আবার চেষ্টা করুন।",
        "err_mic_disconnected": "মাইক্রোফোন সংযোগ বিচ্ছিন্ন হয়েছে। শোনা বন্ধ করা হলো।",
        "err_hotkey_title": "হটকি নিবন্ধন ব্যর্থ",
        "err_hotkey_body": "'{hotkey}' হটকিটি অন্য কোনো অ্যাপ ব্যবহার করছে। অনুগ্রহ করে সেটিংস থেকে অন্য একটি হটকি বেছে নিন।",
        "err_admin_target": (
            "লক্ষ্য উইন্ডোটি Administrator মোডে চলছে। সাধারণ মোডে থাকা অ্যাপ থেকে সেখানে টাইপ করা যায় না। "
            "সেই অ্যাপে টাইপ করতে চাইলে Bangla Voice Typing-কে 'Run as administrator' হিসেবে চালু করুন।"
        ),
        "err_oom": "মেমোরি (RAM) যথেষ্ট নয়। থ্রেড সংখ্যা কমিয়ে আবার চেষ্টা করুন।",
        "err_generic": "একটি ত্রুটি ঘটেছে: {detail}",
        "settings_title": "সেটিংস — বাংলা ভয়েস টাইপিং",
        "lbl_language": "ভাষা (Language):",
        "lang_bn": "বাংলা",
        "lang_en": "English",
        "lbl_hotkey": "গ্লোবাল হটকি:",
        "lbl_key": "কী:",
        "lbl_mic": "মাইক্রোফোন:",
        "mic_default": "সিস্টেম ডিফল্ট মাইক্রোফোন",
        "btn_mic_test": "মাইক্রোফোন পরীক্ষা",
        "btn_mic_testing": "পরীক্ষা চলছে...",
        "mic_test_ok": "মাইক্রোফোন কাজ করছে (শব্দের মাত্রা: {level}%)",
        "mic_test_quiet": "মাইক্রোফোন চালু আছে, কিন্তু কোনো শব্দ পাওয়া যায়নি।",
        "mic_test_fail": "মাইক্রোফোন পরীক্ষা ব্যর্থ হয়েছে: {detail}",
        "lbl_output_encoding": "আউটপুট ফরম্যাট (কিবোর্ড):",
        "enc_unicode": "ইউনিকোড (Notepad, Word, Chrome, WhatsApp)",
        "enc_bijoy": "বিজয় ক্লাসিক / SutonnyMJ (MS Word RTF ও Photoshop-এ স্বয়ংক্রিয়)",
        "lbl_typing_method": "টাইপিং পদ্ধতি:",
        "method_unicode": "সরাসরি ইউনিকোড/ANSI (SendInput — ক্লিপবোর্ড নিরাপদ)",
        "method_clipboard": "ক্লিপবোর্ড পেস্ট (Ctrl+V — বিকল্প পদ্ধতি)",
        "chk_live_word_typing": "কথা বলার সাথে সাথে শব্দ টাইপ করুন (Live word typing)",
        "chk_trailing_space": "প্রতিটি বাক্য বা শব্দের পর একটি স্পেস যোগ করুন",
        "chk_start_windows": "উইন্ডোজ চালুর সাথে সাথে স্বয়ংক্রিয়ভাবে চালু করুন",
        "lbl_model_dir": "মডেল ফোল্ডার:",
        "lbl_model_url": "মডেল ডাউনলোড URL:",
        "btn_download_model": "মডেল ডাউনলোড করুন",
        "btn_browse": "ব্রাউজ...",
        "lbl_threads": "CPU থ্রেড সংখ্যা:",
        "lbl_endpoint": "বাক্য শেষ শনাক্তকরণ (Endpoint):",
        "ep_realtime": "তৎক্ষণাৎ (কথা বলার সাথে সাথে)",
        "ep_fast": "দ্রুত (সুপারিশকৃত)",
        "ep_normal": "স্বাভাবিক (মাঝারি বিরতি)",
        "ep_patient": "ধীর (লম্বা বিরতি)",
        "btn_save": "সংরক্ষণ করুন",
        "btn_cancel": "বাতিল",
        "about_title": "সম্পর্কে — বাংলা ভয়েস টাইপিং",
        "about_body": (
            "বাংলা ভয়েস টাইপিং (সংস্করণ {version})\n\n"
            "উইন্ডোজ ১০ ও ১১-এর জন্য সম্পূর্ণ অফলাইন বাংলা ভয়েস টাইপিং অ্যাপ।\n"
            "সুবিধা: ইউনিকোড এবং বিজয় (SutonnyMJ) অটো-কনভার্টার সহ।\n"
            "ইঞ্জিন: sherpa-onnx (CPU Zipformer2 স্ট্রিমিং)\n"
            "ফন্ট: Noto Sans Bengali (SIL OFL 1.1)\n\n"
            "টিপস: ভাসমান বারটি টেনে পর্দার যেকোনো জায়গায় সরাতে পারবেন। {hotkey} চেপে বা বার-এর 'শুরু' বোতামে ক্লিক করে শুরু করুন।"
        ),
    },
    "en": {
        "app_title": "Bangla Voice Typing",
        "tray_idle": "Bangla Voice Typing — Ready ({hotkey})",
        "tray_listening": "Bangla Voice Typing — Listening... ({hotkey})",
        "menu_start": "Start Listening ({hotkey})",
        "menu_stop": "Stop Listening ({hotkey})",
        "menu_show_bar": "Show Floating Bar",
        "menu_hide_bar": "Hide Floating Bar",
        "menu_encoding_unicode": "Output: Unicode",
        "menu_encoding_bijoy": "Output: Bijoy (SutonnyMJ)",
        "menu_settings": "Settings",
        "menu_about": "About",
        "menu_quit": "Quit",
        "overlay_idle": "Ready — Click Start or press {hotkey}",
        "overlay_listening": "Listening... Speak in Bengali",
        "overlay_loading": "Loading speech model...",
        "overlay_btn_start": "Start",
        "overlay_btn_stop": "Stop",
        "overlay_tip_settings": "Settings",
        "overlay_tip_hide": "Hide to tray",
        "overlay_tip_encoding": "Toggle Unicode ↔ Bijoy (SutonnyMJ)",
        "mode_unicode": "Unicode",
        "mode_bijoy": "Bijoy (SutonnyMJ)",
        "notify_started": "Voice typing started. Speak in Bengali.",
        "notify_stopped": "Voice typing stopped.",
        "notify_already_running": "App is already running.",
        "err_model_missing_title": "Speech Model Missing",
        "err_model_missing_body": (
            "Bengali speech model files were not found at:\n{path}\n\n"
            "Would you like to download the model now? "
            "(Once downloaded, the app works 100% offline.)"
        ),
        "btn_download_now": "Download Now",
        "btn_later": "Later",
        "dlg_dl_title": "Download Bengali Model",
        "dlg_dl_preparing": "Starting download...",
        "dlg_dl_downloading": "Downloading model... {downloaded:.1f} MB / {total:.1f} MB",
        "dlg_dl_downloading_unknown": "Downloading model... {downloaded:.1f} MB",
        "dlg_dl_retrying": "Connection interrupted, retrying ({attempt}/3)...",
        "dlg_dl_extracting": "Extracting archive, please wait...",
        "dlg_dl_verifying": "Verifying model files...",
        "dlg_dl_success": "Model downloaded and verified! The app now works completely offline.",
        "dlg_dl_no_internet": (
            "No internet connection or unable to reach the download server.\n\n"
            "Please check your connection and try again.\nDetails: {detail}"
        ),
        "dlg_dl_failed": "Failed to download or extract model:\n{detail}",
        "dlg_dl_cancelled": "Download cancelled.",
        "err_no_mic_title": "No Microphone Found",
        "err_no_mic_body": "No working input microphone was detected. Please connect a microphone and try again.",
        "err_mic_disconnected": "Microphone was disconnected. Listening stopped.",
        "err_hotkey_title": "Hotkey Registration Failed",
        "err_hotkey_body": "The hotkey '{hotkey}' is already used by another app. Please choose another hotkey in Settings.",
        "err_admin_target": (
            "The target window is running as Administrator. Standard apps cannot type into elevated windows. "
            "Run Bangla Voice Typing as administrator to type into that app."
        ),
        "err_oom": "Out of memory (RAM). Try reducing CPU threads in Settings.",
        "err_generic": "An error occurred: {detail}",
        "settings_title": "Settings — Bangla Voice Typing",
        "lbl_language": "Language:",
        "lang_bn": "বাংলা",
        "lang_en": "English",
        "lbl_hotkey": "Global Hotkey:",
        "lbl_key": "Key:",
        "lbl_mic": "Microphone:",
        "mic_default": "System Default Microphone",
        "btn_mic_test": "Test Mic",
        "btn_mic_testing": "Testing...",
        "mic_test_ok": "Microphone works (peak level: {level}%)",
        "mic_test_quiet": "Microphone opened, but no sound was detected.",
        "mic_test_fail": "Microphone test failed: {detail}",
        "lbl_output_encoding": "Output Format:",
        "enc_unicode": "Unicode (Notepad, Word, Chrome, WhatsApp)",
        "enc_bijoy": "Bijoy Classic / ANSI (SutonnyMJ)",
        "lbl_typing_method": "Typing Method:",
        "method_unicode": "Direct SendInput (preserves clipboard)",
        "method_clipboard": "Clipboard Paste (Ctrl+V fallback)",
        "chk_live_word_typing": "Type completed words live while speaking",
        "chk_trailing_space": "Add trailing space after each phrase/word",
        "chk_start_windows": "Start automatically with Windows",
        "lbl_model_dir": "Model Folder:",
        "lbl_model_url": "Model Download URL:",
        "btn_download_model": "Download Model",
        "btn_browse": "Browse...",
        "lbl_threads": "CPU Threads:",
        "lbl_endpoint": "Endpoint Sensitivity:",
        "ep_realtime": "Instant (as you speak)",
        "ep_fast": "Fast (recommended)",
        "ep_normal": "Normal (moderate pauses)",
        "ep_patient": "Patient (longer pauses)",
        "btn_save": "Save",
        "btn_cancel": "Cancel",
        "about_title": "About — Bangla Voice Typing",
        "about_body": (
            "Bangla Voice Typing (v{version})\n\n"
            "100% offline Bengali voice typing for Windows 10 & 11.\n"
            "Includes automatic Unicode-to-Bijoy (SutonnyMJ) conversion.\n"
            "Engine: sherpa-onnx (CPU Zipformer2 streaming)\n"
            "Font: Noto Sans Bengali (SIL OFL 1.1)\n\n"
            "Tip: Drag the floating bar anywhere on screen. Click Start or press {hotkey}."
        ),
    },
}


def tr(lang: str, key: str, **kwargs: object) -> str:
    """Lookup localized UI string with English fallback."""
    lang_map = STRINGS.get(lang, STRINGS["bn"])
    template = lang_map.get(key) or STRINGS["en"].get(key, key)
    if kwargs:
        try:
            return template.format(**kwargs)
        except Exception:
            return template
    return template
