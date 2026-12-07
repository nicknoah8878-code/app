"""Bengali (default) and English UI localization strings across all features."""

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
        "menu_mode_fast": "ইঞ্জিন: দ্রুত মোড (Zipformer) ✓",
        "menu_mode_accurate": "ইঞ্জিন: নির্ভুল মোড (Whisper) ✓",
        "menu_review": "রিভিউ ও প্রশিক্ষণ নমুনা",
        "menu_settings": "সেটিংস",
        "menu_about": "সম্পর্কে",
        "menu_quit": "বন্ধ করুন",
        "overlay_idle": "প্রস্তুত — শুরু করতে ক্লিক করুন বা {hotkey} চাপুন",
        "overlay_listening": "শুনছে... বাংলায় বলুন",
        "overlay_loading": "মডেল লোড হচ্ছে...",
        "overlay_processing": "প্রসেসিং...",
        "overlay_btn_start": "শুরু",
        "overlay_btn_stop": "থামুন",
        "overlay_tip_settings": "সেটিংস",
        "overlay_tip_hide": "ট্রে-তে লুকান",
        "overlay_tip_encoding": "ইউনিকোড ↔ বিজয় (SutonnyMJ) পরিবর্তন করুন",
        "mode_unicode": "ইউনিকোড",
        "mode_bijoy": "বিজয় (SutonnyMJ)",
        "notify_started": "ভয়েস টাইপিং চালু হয়েছে। বাংলায় কথা বলুন।",
        "notify_stopped": "ভয়েস টাইপিং বন্ধ হয়েছে।",
        "notify_loading_whisper": "নির্ভুল মোডের Whisper মডেল লোড হচ্ছে, অনুগ্রহ করে একটু অপেক্ষা করুন...",
        "notify_mode_fast": "স্পিচ ইঞ্জিন পরিবর্তন করে 'দ্রুত মোড (Zipformer)' চালু করা হয়েছে।",
        "notify_mode_accurate": "স্পিচ ইঞ্জিন পরিবর্তন করে 'নির্ভুল মোড (Whisper)' চালু করা হয়েছে।",
        "notify_already_running": "অ্যাপটি ইতিমধ্যে চালু আছে।",
        "err_model_missing_title": "বাংলা স্পিচ মডেল পাওয়া যায়নি",
        "err_model_missing_body": (
            "বাংলা স্পিচ মডেল ফাইল পাওয়া যায়নি:\n{path}\n\n"
            "আপনি কি এখন ইন্টারনেট থেকে মডেলটি ডাউনলোড করতে চান? "
            "(শুধু ডাউনলোডের জন্য ইন্টারনেট লাগবে; পরে সম্পূর্ণ অফলাইনে চলবে।)"
        ),
        "err_catalog_missing_body": (
            "প্রয়োজনীয় মডেল পাওয়া যায়নি: {name} (প্রায় {size} MB)।\n\n"
            "আপনি কি এখন এটি ডাউনলোড করতে চান? (শুধু এই ডাউনলোডের জন্যই ইন্টারনেট লাগবে।)"
        ),
        "err_whisper_missing_body": (
            "নির্ভুল মোডের জন্য Silero VAD ও Whisper মডেল ইনস্টল থাকা প্রয়োজন।\n"
            "অনুপস্থিত: {items}\n\nআপনি কি এখন ডাউনলোড করতে চান?"
        ),
        "btn_download_now": "এখনই ডাউনলোড করুন",
        "btn_later": "পরে",
        "dlg_dl_title": "বাংলা মডেল ডাউনলোড",
        "dlg_dl_preparing": "ডাউনলোড শুরু হচ্ছে...",
        "dlg_dl_downloading": "মডেল ডাউনলোড হচ্ছে... {downloaded:.1f} MB / {total:.1f} MB",
        "dlg_dl_downloading_unknown": "মডেল ডাউনলোড হচ্ছে... {downloaded:.1f} MB",
        "dlg_dl_downloading_speed": "ডাউনলোড হচ্ছে... {downloaded:.1f} / {total:.1f} MB ({speed:.2f} MB/s)",
        "dlg_dl_downloading_unknown_speed": "ডাউনলোড হচ্ছে... {downloaded:.1f} MB ({speed:.2f} MB/s)",
        "dlg_dl_retrying": "সংযোগ বিচ্ছিন্ন হয়েছে, আবার চেষ্টা করা হচ্ছে ({attempt}/3)...",
        "dlg_dl_extracting": "ফাইল আনজিপ/এক্সট্র্যাক্ট করা হচ্ছে, অনুগ্রহ করে অপেক্ষা করুন...",
        "dlg_dl_verifying": "মডেল ফাইল যাচাই করা হচ্ছে...",
        "dlg_dl_success": "বাংলা মডেল সফলভাবে ইনস্টল হয়েছে! এখন সম্পূর্ণ অফলাইনে ব্যবহার করতে পারবেন।",
        "dlg_dl_no_internet": (
            "ইন্টারনেট সংযোগ পাওয়া যায়নি বা সার্ভারের সাথে যোগাযোগ করা যায়নি।\n\n"
            "অনুগ্রহ করে ইন্টারনেট সংযোগ পরীক্ষা করে আবার চেষ্টা করুন।\nবিস্তারিত: {detail}"
        ),
        "dlg_dl_err_404": (
            "সার্ভারে মডেল ফাইলটি পাওয়া যায়নি (HTTP 404)।\n"
            "অনুগ্রহ করে সেটিংস থেকে মডেল URL পরীক্ষা করুন (Whisper মডেলের ক্ষেত্রে আপনার GitHub রিপোজিটরিতে Actions → Convert Whisper model একবার চালাতে হবে)।\n"
            "বিস্তারিত: {detail}"
        ),
        "dlg_dl_err_placeholder_url": (
            "Whisper মডেলের ডাউনলোড লিংক এখনো সেট করা হয়নি (YOUR_GITHUB_USERNAME/YOUR_REPO_NAME দেওয়া আছে)।\n\n"
            "সমাধান:\n"
            "১) আপনার GitHub রিপোজিটরিতে যান → Actions → 'Convert Whisper model' → 'Run workflow' ক্লিক করে একবার চালান (প্রায় ১০-১৫ মিনিট লাগবে)।\n"
            "২) নতুন তৈরি ইনস্টলার ব্যবহার করলে বা নিচের 'মডেল ডাউনলোড URL' ঘরে আপনার GitHub Release লিংক বসালে ডাউনলোড হয়ে যাবে:\n"
            "   https://github.com/<আপনার-ইউজারনেম>/<রিপো-নাম>/releases/download/models/whisper-bn-ct2-int8.zip\n\n"
            "দ্রষ্টব্য: Whisper ছাড়াও 'দ্রুত মোড (Zipformer)' ইতিমধ্যেই ইনস্টল আছে এবং এখনই বাংলা টাইপ করতে পারবেন!"
        ),
        "dlg_dl_err_disk_full": (
            "ডিস্কে পর্যাপ্ত খালি জায়গা নেই। কিছু জায়গা খালি করে আবার চেষ্টা করুন।\nবিস্তারিত: {detail}"
        ),
        "dlg_dl_err_corrupt": (
            "ডাউনলোড করা আর্কাইভ ফাইলটি ক্ষতিগ্রস্ত বা অসম্পূর্ণ (checksum/ফাইল যাচাই ব্যর্থ)।\nবিস্তারিত: {detail}"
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
        "err_oom": "মেমোরি (RAM) যথেষ্ট নয়। থ্রেড সংখ্যা কমিয়ে বা দ্রুত মোড ব্যবহার করে আবার চেষ্টা করুন।",
        "err_generic": "একটি ত্রুটি ঘটেছে: {detail}",
        "settings_title": "সেটিংস — বাংলা ভয়েস টাইপিং",
        "tab_voice_mode": "ভয়েস ও মোড",
        "tab_typing_bijoy": "টাইপিং ও বিজয়",
        "tab_models_speed": "মডেল ও স্পিড",
        "tab_corrections_data": "সংশোধন ও ডেটা",
        "lbl_language": "ভাষা (Language):",
        "lang_bn": "বাংলা",
        "lang_en": "English",
        "lbl_recognition_mode": "স্পিচ শনাক্তকরণ মোড:",
        "mode_fast_label": "দ্রুত মোড (কথা বলার সাথে সাথে — sherpa-onnx)",
        "mode_accurate_label": "নির্ভুল মোড (বাক্য শেষে — Whisper + Silero VAD)",
        "mode_accurate_note": "নির্ভুল মোডে কথা বলার সময় নয়, বিরতি নেওয়ার পর বাক্য শেষে বাংলা টাইপ হবে।",
        "whisper_ram_warning": "সতর্কতা: আপনার পিসিতে প্রায় {ram:.1f} GB RAM শনাক্ত হয়েছে। 8 GB-এর কম RAM-এ বড় Whisper মডেল ধীর হতে পারে।",
        "lbl_initial_prompt": "ইঙ্গিত শব্দ (initial prompt):",
        "initial_prompt_placeholder": "যেমন: আসসালামু আলাইকুম ইনশাআল্লাহ মাশাআল্লাহ",
        "initial_prompt_note": "ঐচ্ছিক (শুধু নির্ভুল মোড): আরবি বা বিশেষ শব্দের বানান ঠিক রাখতে কয়েকটি শব্দ লিখে দিতে পারেন।",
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
        "enc_bijoy": "বিজয় ক্লাসিক / SutonnyMJ (SendInput UTF-16)",
        "bijoy_notice": "Bijoy মোডে লেখার আগে Word বা অন্য প্রোগ্রামে ফন্ট SutonnyMJ বেছে নিন।",
        "bijoy_font_ok": "SutonnyMJ ফন্ট এই পিসিতে ইনস্টল করা আছে।",
        "bijoy_font_missing": (
            "সতর্কতা: এই পিসিতে 'SutonnyMJ' ফন্ট পাওয়া যায়নি। Bijoy মোডে বাংলা দেখতে পিসিতে "
            "SutonnyMJ ফন্ট ইনস্টল করতে হবে (লাইসেন্সের কারণে ফন্টটি অ্যাপের সাথে দেওয়া হয়নি)।"
        ),
        "btn_bijoy_test": "Bijoy টেস্ট",
        "bijoy_test_countdown": "{sec} সেকেন্ডের মধ্যে Word বা Notepad-এ (SutonnyMJ ফন্টসহ) ক্লিক করুন...",
        "bijoy_test_done": "'আমার সোনার বাংলা' কনভার্ট করে টাইপ করা হয়েছে।",
        "btn_copy_last_converted": "শেষ কনভার্ট কপি করুন",
        "msg_nothing_copied": "এখনও কোনো বিজয় টেক্সট কনভার্ট করা হয়নি।",
        "msg_copied_last": "শেষ কনভার্ট করা বিজয় টেক্সট ক্লিপবোর্ডে কপি হয়েছে।",
        "lbl_typing_method": "টাইপিং পদ্ধতি:",
        "method_unicode": "সরাসরি SendInput (KEYEVENTF_UNICODE — ক্লিপবোর্ড নিরাপদ)",
        "method_clipboard": "ক্লিপবোর্ড পেস্ট (Ctrl+V — বিকল্প পদ্ধতি)",
        "chk_live_word_typing": "কথা বলার সাথে সাথে শব্দ টাইপ করুন (শুধু দ্রুত মোড)",
        "chk_trailing_space": "প্রতিটি বাক্য বা শব্দের পর একটি স্পেস যোগ করুন",
        "chk_start_windows": "উইন্ডোজ চালুর সাথে সাথে স্বয়ংক্রিয়ভাবে চালু করুন",
        "lbl_whisper_model_choice": "Whisper মডেল (নির্ভুল মোড):",
        "whisper_none_installed": "কোনো Whisper মডেল ইনস্টল নেই — নিচের তালিকা থেকে ডাউনলোড করুন",
        "lbl_model_dir": "মডেল ফোল্ডার:",
        "lbl_model_url": "মডেল ডাউনলোড URL:",
        "btn_download_model": "সিলেক্টেড ডাউনলোড করুন",
        "btn_browse": "ব্রাউজ...",
        "lbl_threads": "CPU থ্রেড সংখ্যা:",
        "lbl_endpoint": "বাক্য শেষ শনাক্তকরণ (দ্রুত মোড):",
        "ep_realtime": "তৎক্ষণাৎ (কথা বলার সাথে সাথে)",
        "ep_fast": "দ্রুত (সুপারিশকৃত)",
        "ep_normal": "স্বাভাবিক (মাঝারি বিরতি)",
        "ep_patient": "ধীর (লম্বা বিরতি)",
        "lbl_vad_silence": "VAD নীরবতা (সে.):",
        "lbl_vad_min_speech": "ন্যূনতম কথা (সে.):",
        "lbl_vad_max_speech": "সর্বোচ্চ দৈর্ঘ্য (সে.):",
        "lbl_whisper_beam": "Beam Size:",
        "lbl_active_engine": "সক্রিয় মডেল / মোড:",
        "models_switch_guide": "টিপস: নিচের তালিকা থেকে মডেল ডাউনলোড করুন, আর উপরের (অথবা সিস্টেম ট্রে মেনু থেকে) 'সক্রিয় মডেল / মোড' বদলে দ্রুত (Zipformer) অথবা নির্ভুল (Whisper) ব্যবহার করে ট্রাই করুন।",
        "cat_col_name": "মডেলের নাম",
        "cat_col_size": "আকার",
        "cat_col_status": "অবস্থা",
        "cat_col_actions": "কাজ",
        "cat_status_installed": "ইনস্টল আছে",
        "cat_status_missing": "ইনস্টল নেই",
        "btn_download_short": "ডাউনলোড করুন",
        "btn_delete_short": "মুছুন",
        "btn_open_folder_short": "ফোল্ডার খুলুন",
        "confirm_delete_model": "আপনি কি '{name}' মডেলটি পিসি থেকে মুছে ফেলতে চান?",
        "btn_speed_test": "গতি পরীক্ষা",
        "speed_test_running": "পরীক্ষা চলছে...",
        "speed_test_result_fast": "সময়: {elapsed:.2f} সে. (অডিও {dur:.1f} সে., RTF {rtf:.2f}x) — ব্যবহারের জন্য যথেষ্ট দ্রুত।",
        "speed_test_result_slow": "সময়: {elapsed:.2f} সে. (অডিও {dur:.1f} সে., RTF {rtf:.2f}x) — পিসিতে কিছুটা ধীর হতে পারে; দ্রুত মোড ব্যবহার করুন।",
        "speed_test_failed": "গতি পরীক্ষা ব্যর্থ হয়েছে: {detail}",
        "corr_note": "এখানে মডেলের নিয়মিত পুনরাবৃত্তি হওয়া ভুল বানান (wrong → right) যোগ করুন। প্রতিটি চূড়ান্ত বাক্য টাইপের আগেই এটি প্রয়োগ হবে।",
        "corr_col_wrong": "মডেল যা ভুল লেখে",
        "corr_col_right": "সঠিক বানান",
        "corr_col_enabled": "সক্রিয়",
        "btn_add": "যোগ করুন",
        "btn_edit": "সম্পাদনা",
        "btn_delete": "মুছুন",
        "btn_import": "ইম্পোর্ট (JSON/CSV)",
        "btn_export": "এক্সপোর্ট (JSON/CSV)",
        "corr_dlg_wrong": "ভুল শব্দ বা বাক্যাংশ:",
        "corr_dlg_right": "সঠিক বাংলা রূপ:",
        "corr_dlg_enabled": "সক্রিয় রাখুন",
        "corr_import_ok": "{count}টি সংশোধন নিয়ম সফলভাবে যোগ হয়েছে।",
        "corr_export_ok": "সংশোধন তালিকা সংরক্ষিত হয়েছে:\n{path}",
        "chk_save_samples": "প্রশিক্ষণের জন্য নমুনা সংরক্ষণ করুন (অপশনাল)",
        "privacy_samples_note": "গোপনীয়তা: চালু থাকলে শেষ ৫০টি কথার অডিও শুধু আপনার এই পিসিতেই থাকবে; ইন্টারনেটে কিছুই আপলোড করা হবে না।",
        "btn_open_review": "রিভিউ ও প্রশিক্ষণ নমুনা খুলুন",
        "review_title": "রিভিউ ও প্রশিক্ষণ নমুনা",
        "review_privacy_note": "গোপনীয়তা: সব অডিও এবং টেক্সট শুধু আপনার এই পিসিতেই (%APPDATA%\\BanglaVoiceTyping\\dataset) সংরক্ষিত থাকে।",
        "review_lbl_model_text": "মডেলের মূল আউটপুট:",
        "review_lbl_corrected": "সঠিক বাংলা (প্রয়োজনে সংশোধন করুন):",
        "review_btn_play": "শুনুন",
        "review_btn_save": "নমুনা সংরক্ষণ",
        "review_btn_add_correction": "সংশোধন হিসেবে যোগ করুন",
        "review_btn_open_folder": "ডেটাসেট ফোল্ডার খুলুন",
        "review_btn_export_zip": "ZIP হিসেবে এক্সপোর্ট করুন",
        "review_btn_delete_all": "সব নমুনা মুছুন",
        "review_status_summary": "বাফারে সাম্প্রতিক কথা: {recent}টি | সেভ করা নমুনা: {saved}টি | নমুনা সংগ্রহ: {enabled}",
        "review_empty_list": "সাম্প্রতিক কোনো নমুনা এখনও বাফারে নেই।",
        "review_saved_ok": "নমুনা (WAV + manifest.jsonl) আপনার পিসিতে সংরক্ষণ করা হয়েছে।",
        "review_added_correction": "সংশোধন অভিধানে যোগ হয়েছে:\n\"{wrong}\" → \"{right}\"",
        "review_exported_ok": "ডেটাসেট ZIP সফলভাবে তৈরি হয়েছে:\n{path}",
        "review_confirm_delete": "আপনি কি সংরক্ষিত সব প্রশিক্ষণ নমুনা ও অডিও স্থায়ীভাবে মুছে ফেলতে চান?",
        "lbl_on": "চালু",
        "lbl_off": "বন্ধ",
        "btn_refresh": "রিফ্রেশ",
        "btn_close": "বন্ধ করুন",
        "btn_save": "সংরক্ষণ করুন",
        "btn_cancel": "বাতিল",
        "about_title": "সম্পর্কে — বাংলা ভয়েস টাইপিং",
        "about_body": (
            "বাংলা ভয়েস টাইপিং (সংস্করণ {version})\n\n"
            "উইন্ডোজ ১০ ও ১১-এর জন্য সম্পূর্ণ অফলাইন বাংলা ভয়েস টাইপিং অ্যাপ।\n"
            "• দ্রুত মোড: sherpa-onnx (CPU Zipformer2 স্ট্রিমিং)\n"
            "• নির্ভুল মোড: Silero VAD + faster-whisper (CPU int8)\n"
            "• আউটপুট: ইউনিকোড এবং বিজয় ক্লাসিক (SutonnyMJ) কনভার্টার\n"
            "• সংশোধন অভিধান ও লোকাল প্রশিক্ষণ নমুনা সংগ্রহ\n\n"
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
        "menu_mode_fast": "Engine: Fast Mode (Zipformer) ✓",
        "menu_mode_accurate": "Engine: Accurate Mode (Whisper) ✓",
        "menu_review": "Review & Training Samples",
        "menu_settings": "Settings",
        "menu_about": "About",
        "menu_quit": "Quit",
        "overlay_idle": "Ready — Click Start or press {hotkey}",
        "overlay_listening": "Listening... Speak in Bengali",
        "overlay_loading": "Loading model...",
        "overlay_processing": "Processing...",
        "overlay_btn_start": "Start",
        "overlay_btn_stop": "Stop",
        "overlay_tip_settings": "Settings",
        "overlay_tip_hide": "Hide to tray",
        "overlay_tip_encoding": "Toggle Unicode ↔ Bijoy (SutonnyMJ)",
        "mode_unicode": "Unicode",
        "mode_bijoy": "Bijoy (SutonnyMJ)",
        "notify_started": "Voice typing started. Speak in Bengali.",
        "notify_stopped": "Voice typing stopped.",
        "notify_loading_whisper": "Loading Whisper model in the background, please wait...",
        "notify_mode_fast": "Switched speech engine to Fast Mode (Zipformer).",
        "notify_mode_accurate": "Switched speech engine to Accurate Mode (Whisper).",
        "notify_already_running": "App is already running.",
        "err_model_missing_title": "Speech Model Missing",
        "err_model_missing_body": (
            "Bengali speech model files were not found at:\n{path}\n\n"
            "Would you like to download the model now? "
            "(Internet is needed only for this download; afterwards it runs 100% offline.)"
        ),
        "err_catalog_missing_body": (
            "Required model is missing: {name} (about {size} MB).\n\n"
            "Download it now? (Internet is used only for this download.)"
        ),
        "err_whisper_missing_body": (
            "Accurate Mode requires Silero VAD and a Whisper model.\n"
            "Missing: {items}\n\nDownload missing models now?"
        ),
        "btn_download_now": "Download Now",
        "btn_later": "Later",
        "dlg_dl_title": "Download Model",
        "dlg_dl_preparing": "Starting download...",
        "dlg_dl_downloading": "Downloading model... {downloaded:.1f} MB / {total:.1f} MB",
        "dlg_dl_downloading_unknown": "Downloading model... {downloaded:.1f} MB",
        "dlg_dl_downloading_speed": "Downloading... {downloaded:.1f} / {total:.1f} MB ({speed:.2f} MB/s)",
        "dlg_dl_downloading_unknown_speed": "Downloading... {downloaded:.1f} MB ({speed:.2f} MB/s)",
        "dlg_dl_retrying": "Connection interrupted, retrying ({attempt}/3)...",
        "dlg_dl_extracting": "Extracting archive, please wait...",
        "dlg_dl_verifying": "Verifying model files...",
        "dlg_dl_success": "Model downloaded and verified! The app works completely offline.",
        "dlg_dl_no_internet": (
            "No internet connection or unable to reach the server.\n\n"
            "Please check your connection and try again.\nDetails: {detail}"
        ),
        "dlg_dl_err_404": (
            "Model file was not found on the server (HTTP 404).\n"
            "Please verify the URL in Settings (for Whisper, run the Convert Whisper model workflow first).\n"
            "Details: {detail}"
        ),
        "dlg_dl_err_placeholder_url": (
            "The Whisper model URL is still set to the placeholder (YOUR_GITHUB_USERNAME/YOUR_REPO_NAME).\n\n"
            "How to fix:\n"
            "1) Open your GitHub repository → Actions → 'Convert Whisper model' → click 'Run workflow' once.\n"
            "2) Reinstall the latest GitHub build OR paste your Release asset URL in 'Model Download URL':\n"
            "   https://github.com/<username>/<repo>/releases/download/models/whisper-bn-ct2-int8.zip\n\n"
            "Note: Fast Mode (Zipformer) is already ready to use without Whisper."
        ),
        "dlg_dl_err_disk_full": "Insufficient disk space. Free some space and try again.\nDetails: {detail}",
        "dlg_dl_err_corrupt": "Downloaded archive failed checksum or file verification.\nDetails: {detail}",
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
        "err_oom": "Out of memory (RAM). Try reducing CPU threads or switching to Fast Mode.",
        "err_generic": "An error occurred: {detail}",
        "settings_title": "Settings — Bangla Voice Typing",
        "tab_voice_mode": "Voice & Mode",
        "tab_typing_bijoy": "Typing & Bijoy",
        "tab_models_speed": "Models & Speed",
        "tab_corrections_data": "Corrections & Data",
        "lbl_language": "Language:",
        "lang_bn": "বাংলা",
        "lang_en": "English",
        "lbl_recognition_mode": "Recognition Mode:",
        "mode_fast_label": "Fast Mode (Live while speaking — sherpa-onnx)",
        "mode_accurate_label": "Accurate Mode (After each phrase — Whisper + Silero VAD)",
        "mode_accurate_note": "In Accurate Mode, text is typed after you pause at the end of a phrase, not while speaking.",
        "whisper_ram_warning": "Warning: Detected ~{ram:.1f} GB RAM. Large Whisper models may run slowly on PCs with under 8 GB RAM.",
        "lbl_initial_prompt": "Hint Words (initial prompt):",
        "initial_prompt_placeholder": "Example: আসসালামু আলাইকুম ইনশাআল্লাহ",
        "initial_prompt_note": "Optional (Accurate Mode only): enter example spellings to gently nudge Whisper output.",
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
        "enc_bijoy": "Bijoy Classic / SutonnyMJ (SendInput UTF-16)",
        "bijoy_notice": "Before typing in Bijoy mode, select the SutonnyMJ font in Word or your target app.",
        "bijoy_font_ok": "SutonnyMJ font is installed on this PC.",
        "bijoy_font_missing": (
            "Warning: 'SutonnyMJ' font was not detected on this PC. Install SutonnyMJ separately "
            "(not bundled due to font licensing) to view Bijoy output properly."
        ),
        "btn_bijoy_test": "Bijoy Test",
        "bijoy_test_countdown": "Click into Word or Notepad (with SutonnyMJ font) within {sec} s...",
        "bijoy_test_done": "Typed converted sample for 'আমার সোনার বাংলা'.",
        "btn_copy_last_converted": "Copy Last Converted Text",
        "msg_nothing_copied": "No Bijoy text has been converted yet.",
        "msg_copied_last": "Last converted Bijoy text copied to clipboard.",
        "lbl_typing_method": "Typing Method:",
        "method_unicode": "Direct SendInput (KEYEVENTF_UNICODE — preserves clipboard)",
        "method_clipboard": "Clipboard Paste (Ctrl+V fallback)",
        "chk_live_word_typing": "Type completed words live while speaking (Fast Mode only)",
        "chk_trailing_space": "Add trailing space after each phrase/word",
        "chk_start_windows": "Start automatically with Windows",
        "lbl_whisper_model_choice": "Whisper Model (Accurate Mode):",
        "whisper_none_installed": "No Whisper model installed — download from the catalog below",
        "lbl_model_dir": "Model Folder:",
        "lbl_model_url": "Model Download URL:",
        "btn_download_model": "Download Selected",
        "btn_browse": "Browse...",
        "lbl_threads": "CPU Threads:",
        "lbl_endpoint": "Endpoint Sensitivity (Fast Mode):",
        "ep_realtime": "Instant (as you speak)",
        "ep_fast": "Fast (recommended)",
        "ep_normal": "Normal (moderate pauses)",
        "ep_patient": "Patient (longer pauses)",
        "lbl_vad_silence": "VAD Silence (s):",
        "lbl_vad_min_speech": "Min Speech (s):",
        "lbl_vad_max_speech": "Max Segment (s):",
        "lbl_whisper_beam": "Beam Size:",
        "lbl_active_engine": "Active Model / Mode:",
        "models_switch_guide": "Tip: Download models below, and switch between Fast (Zipformer) and Accurate (Whisper) above or from the System Tray menu.",
        "cat_col_name": "Model",
        "cat_col_size": "Size",
        "cat_col_status": "Status",
        "cat_col_actions": "Actions",
        "cat_status_installed": "Installed",
        "cat_status_missing": "Not Installed",
        "btn_download_short": "Download",
        "btn_delete_short": "Delete",
        "btn_open_folder_short": "Open Folder",
        "confirm_delete_model": "Delete '{name}' model files from this PC?",
        "btn_speed_test": "Speed Test",
        "speed_test_running": "Testing...",
        "speed_test_result_fast": "Elapsed: {elapsed:.2f}s (audio {dur:.1f}s, RTF {rtf:.2f}x) — fast enough for comfortable use.",
        "speed_test_result_slow": "Elapsed: {elapsed:.2f}s (audio {dur:.1f}s, RTF {rtf:.2f}x) — may feel slow on this CPU; consider Fast Mode.",
        "speed_test_failed": "Speed test failed: {detail}",
        "corr_note": "Add predictable model misspellings (wrong → right). Applied to finalized Bengali text before display and Bijoy conversion.",
        "corr_col_wrong": "Wrong Output",
        "corr_col_right": "Correct Text",
        "corr_col_enabled": "Enabled",
        "btn_add": "Add",
        "btn_edit": "Edit",
        "btn_delete": "Delete",
        "btn_import": "Import (JSON/CSV)",
        "btn_export": "Export (JSON/CSV)",
        "corr_dlg_wrong": "Wrong word or phrase:",
        "corr_dlg_right": "Correct replacement:",
        "corr_dlg_enabled": "Enabled",
        "corr_import_ok": "Imported {count} correction rule(s).",
        "corr_export_ok": "Saved corrections to:\n{path}",
        "chk_save_samples": "Save samples for training (opt-in)",
        "privacy_samples_note": "Privacy: audio stays on this PC only; nothing is ever uploaded.",
        "btn_open_review": "Open Review Window",
        "review_title": "Review & Training Samples",
        "review_privacy_note": "Privacy: all audio and text stay strictly on your PC (%APPDATA%\\BanglaVoiceTyping\\dataset).",
        "review_lbl_model_text": "Original model text:",
        "review_lbl_corrected": "Corrected Bengali text:",
        "review_btn_play": "Play",
        "review_btn_save": "Save Sample",
        "review_btn_add_correction": "Add as Correction",
        "review_btn_open_folder": "Open Dataset Folder",
        "review_btn_export_zip": "Export as ZIP",
        "review_btn_delete_all": "Delete All Samples",
        "review_status_summary": "Recent buffer: {recent} | Saved samples: {saved} | Sample collection: {enabled}",
        "review_empty_list": "No recent utterances buffered yet.",
        "review_saved_ok": "Saved sample (WAV + manifest.jsonl) locally.",
        "review_added_correction": "Added to Corrections dictionary:\n\"{wrong}\" → \"{right}\"",
        "review_exported_ok": "Exported dataset ZIP to:\n{path}",
        "review_confirm_delete": "Permanently delete all saved training samples and WAV files?",
        "lbl_on": "ON",
        "lbl_off": "OFF",
        "btn_refresh": "Refresh",
        "btn_close": "Close",
        "btn_save": "Save",
        "btn_cancel": "Cancel",
        "about_title": "About — Bangla Voice Typing",
        "about_body": (
            "Bangla Voice Typing (v{version})\n\n"
            "100% offline Bengali voice typing for Windows 10 & 11.\n"
            "• Fast Mode: sherpa-onnx (CPU Zipformer2 streaming)\n"
            "• Accurate Mode: Silero VAD + faster-whisper (CPU int8)\n"
            "• Output: Unicode and Bijoy Classic (SutonnyMJ) converter\n"
            "• Corrections dictionary & local-only training sample collector\n\n"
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
