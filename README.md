# বাংলা ভয়েস টাইপিং (Bangla Voice Typing)

Windows 10 ও Windows 11 (64-bit)-এর জন্য সম্পূর্ণ **অফলাইন বাংলা ভয়েস টাইপিং** অ্যাপ। এটি `sherpa-onnx` ও CPU-ভিত্তিক Zipformer2 স্ট্রিমিং মডেল ব্যবহার করে, তাই কোনো GPU ছাড়াই সাধারণ পিসিতেও (৪ GB RAM সহ) কাজ করে।

ইনস্টলারে মডেলটি আগে থেকেই যুক্ত থাকে, তাই প্রথমবার চালানো থেকেই এটি অফলাইনে কাজ করে। কোনো কারণে মডেল ফাইল না থাকলে বা আপনি ভবিষ্যতে নতুন মডেল ডাউনলোড করতে চাইলে অ্যাপের ভেতরের বিল্ট-ইন ডাউনলোডার (`model_manager.py`) শুধু ওই এক বার ইন্টারনেট ব্যবহার করে `%APPDATA%\BanglaVoiceTyping\models\` ফোল্ডারে মডেল নামিয়ে নেবে—এর বাইরে অ্যাপটি কোনো ধরনের নেটওয়ার্ক কল, আপডেট চেক বা টেলিমেট্রি করে না।

---

## ১. মূল সুবিধাসমূহ ও সীমাবদ্ধতা (সততা ও বাস্তবতা)

- **অ্যাপ চালুর সাথে সাথেই ভাসমান উইন্ডো (Floating Bar):** অ্যাপ চালু করলেই পর্দার নিচে একটি সুন্দর ছোট ভাসমান উইন্ডো আসবে। এটি মাউস দিয়ে টেনে পর্দার যেকোনো জায়গায় সরাতে পারবেন এবং অ্যাপ আপনার নির্বাচিত অবস্থান মনে রাখবে।
- **সরাসরি অন/অফ এবং মোড পরিবর্তন:** ভাসমান উইন্ডো থেকেই **শুরু / থামুন** বোতামে ক্লিক করে অথবা `Ctrl+Alt+B` চেপে ভয়েস টাইপিং অন/অফ করতে পারবেন—কোনো ফোকাস হারাবে না।
- **কথা বলার সাথে সাথেই টাইপ (Live Word Typing):** কথা বলার সময় সম্পন্ন হওয়া শব্দগুলো সাথে সাথেই আপনার কার্সরের জায়গায় উঠতে থাকে (কোনো Backspace ব্যবহার না করেই, যাতে বাংলা যুক্তাক্ষর ভেঙে না যায়)।
- **ইউনিকোড ও বিজয় কনভার্টার (Unicode + Bijoy SutonnyMJ):** ভাসমান বার বা সেটিংস থেকে এক ক্লিকেই **ইউনিকোড** (Notepad, Word, Chrome, WhatsApp) অথবা **বিজয় ক্লাসিক / SutonnyMJ** (Photoshop, Illustrator, পুরোনো Word ফরম্যাট) মোডে স্বয়ংক্রিয়ভাবে রূপান্তর করে টাইপ করতে পারবেন।
- **সততা ও সীমাবদ্ধতা:** এখানে `sherpa-onnx-streaming-zipformer-bn-vosk-2026-02-09` ("small") মডেল ব্যবহার করা হয়েছে। তাই এর নির্ভুলতা **১০০% নয়**—বিশেষ করে শোরগোলযুক্ত পরিবেশ, অস্পষ্ট উচ্চারণ বা জটিল শব্দে ভুল হতে পারে। বাস্তব বাংলা বক্তৃতায় এটি পরীক্ষা করে দেখা জরুরি।

---

## ২. অফলাইন কি না তা যাচাই করার উপায়

মডেল ইনস্টল বা ডাউনলোড করার পর আপনার পিসির **Wi-Fi / ইন্টারনেট বন্ধ করে দিন (বা Airplane Mode চালু করুন)** এবং তারপর অ্যাপটি চালিয়ে Notepad বা Word-এ বাংলায় কথা বলুন। অ্যাপটি কোনো ইন্টারনেট ছাড়াই সম্পূর্ণ স্বাভাবিক গতিতে কাজ করবে।

---

## ৩. GitHub রিপোজিটরি তৈরি ও ফাইল আপলোড করার ধাপ (নতুনদের জন্য)

### পদ্ধতি ক: ব্রাউজার দিয়ে সরাসরি আপলোড (Web Upload)
1. [github.com](https://github.com)-এ লগইন করে উপরের ডানদিকে `+` বোতামে ক্লিক করে **New repository** নির্বাচন করুন।
2. Repository name দিন `bangla-voice-typing`, **Public** বা **Private** নির্বাচন করে **Create repository** চাপুন।
3. প্রজেক্ট ফাইলগুলো (বিশেষ করে `.github/workflows/build-windows.yml` সহ) রিপোজিটরিতে আপলোড করুন। *(সতর্কতা: ওয়েবে ড্র্যাগ করলে কখনো কখনো `.github` ফোল্ডার বাদ পড়ে যায়; তাই `.github/workflows/build-windows.yml` না থাকলে "Add file -> Create new file" দিয়ে যোগ করে দিন।)*

### পদ্ধতি খ: Git কমান্ড লাইন দিয়ে আপলোড
```bash
git init
git add .
git commit -m "Initial Bangla Voice Typing project"
git branch -M main
git remote add origin https://github.com/<YOUR_USERNAME>/bangla-voice-typing.git
git push -u origin main
```

---

## ৪. স্বয়ংক্রিয় বিল্ড দেখা এবং ইনস্টলার ডাউনলোড করা

1. ফাইল আপলোডের পর আপনার GitHub রিপোজিটরির **Actions** ট্যাবে যান।
2. **Build Windows App** ওয়ার্কফ্লোটি চলতে দেখবেন (প্রথমবার ৫–১০ মিনিট লাগতে পারে)।
3. সবুজ টিক চিহ্ন এলে ওই বিল্ডের নামের ওপর ক্লিক করুন।
4. নিচে **Artifacts** অংশে `BanglaVoiceTyping-Windows-x64` পাবেন—সেখানে ক্লিক করে ডাউনলোড ও আনজিপ করলে `BanglaVoiceTyping-Setup.exe` এবং পোর্টেবল ZIP পেয়ে যাবেন।
5. `BanglaVoiceTyping-Setup.exe` ডাবল-ক্লিক করে ইনস্টল করুন (Administrator অনুমতির প্রয়োজন নেই)।

---

## ৫. বাংলা ফন্ট (Noto Sans Bengali) যুক্ত করা

উইন্ডোজের সব পিসিতে বাংলা লেখা সুন্দরভাবে দেখাতে Google Fonts থেকে **Noto Sans Bengali** ডাউনলোড করে `NotoSansBengali-Regular.ttf` ফাইলটি `assets/fonts/` ফোল্ডারে রাখুন।
- ফন্টের লাইসেন্স: **SIL Open Font License 1.1 (OFL-1.1)**।
- ফন্টটি না রাখলেও অ্যাপটি উইন্ডোজের বিল্ট-ইন বাংলা ফন্ট (`Nirmala UI` / `Vrinda`) দিয়ে চলবে।

---

## ৬. লোকাল পিসিতে ডেভেলপমেন্টের জন্য চালানো

Python 3.11 (64-bit) ইনস্টল থাকার পর PowerShell-এ চালান:

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
python scripts/download_model.py
python scripts/generate_icons.py
$env:PYTHONPATH = "src"
python -m bangla_voice.cli_test "models\sherpa-onnx-streaming-zipformer-bn-vosk-2026-02-09\test_wavs\0.wav"
python -m bangla_voice
```

সেটিংস এবং লগ ফাইল সংরক্ষিত হয় `%APPDATA%\BanglaVoiceTyping\` ফোল্ডারে (`config.json` ও `bangla_voice.log`)।

---

## ৭. ভবিষ্যতে অন্য মডেল ব্যবহার করার নিয়ম

1. **অ্যাপের ভেতর থেকে:** ট্রে আইকন বা ভাসমান বারের `⚙` বোতামে ক্লিক করে **সেটিংস** খুলুন, নতুন মডেলের `.tar.bz2` লিংক **মডেল ডাউনলোড URL** ঘরে দিন এবং **মডেল ডাউনলোড করুন** বোতামে চাপুন।
2. **ম্যানুয়ালি:** নতুন `sherpa-onnx` স্ট্রিমিং ট্রান্সডিউসার মডেল (`encoder.onnx`, `decoder.onnx`, `joiner.onnx`, `tokens.txt`) কোনো ফোল্ডারে রেখে সেটিংস থেকে **মডেল ফোল্ডার** দেখিয়ে দিন (অথবা `%APPDATA%\BanglaVoiceTyping\config.json` ফাইলে `model_dir`, `model_download_url`, `encoder_file`, `decoder_file`, `joiner_file`, `tokens_file` আপডেট করুন)। কোনো কোড বদলাতে হবে না।

---

## ৮. পরিচিত সমস্যা ও সমাধান (Known Issues)

- **Chrome "Dangerous" বা Windows SmartScreen সতর্কবার্তা:** PyInstaller ও Inno Setup দিয়ে তৈরি নতুন `.exe` ফাইলে পেইড Code Signing Certificate না থাকলে Chrome Safe Browsing সেটিকে "Dangerous" দেখাতে পারে বা Windows Defender SmartScreen সতর্কতা দিতে পারে। এটি আপনার নিজের GitHub রিপোজিটরি থেকে বিল্ড করা ফাইল—তাই প্রয়োজনে Chrome-এ `Ctrl+J` → *Keep dangerous file* এবং Windows-এ *More info -> Run anyway* ব্যবহার করুন, অথবা সরাসরি সোর্স থেকে `python -m bangla_voice` চালান।
- **সম্পূর্ণ আনইনস্টল (Clean Uninstall):** অ্যাপটি আনইনস্টল করলে চলমান `BanglaVoiceTyping.exe` স্বয়ংক্রিয়ভাবে বন্ধ হয়ে যায় এবং প্রোগ্রাম ফোল্ডার, `%APPDATA%\BanglaVoiceTyping\` (সেটিংস, লগ, ডাউনলোড করা মডেল), শর্টকাট ও Windows স্টার্টআপ রেজিস্ট্রি কী সম্পূর্ণ মুছে যায়।
- **Administrator মোডের অ্যাপ:** কোনো প্রোগ্রাম (যেমন: Admin PowerShell, Task Manager, বা কিছু এডিটর) *Run as administrator* হিসেবে চললে সাধারণ অ্যাপ সেখানে টাইপ করতে পারে না। অ্যাপটি এমন ক্ষেত্রে একটি সতর্কবার্তা দেখাবে; প্রয়োজনে `BanglaVoiceTyping.exe`-তে ডান-ক্লিক করে **Run as administrator** দিন।
- **বিজয় (SutonnyMJ) ও Microsoft Word ব্যবহারের নিয়ম:** অ্যাপের ভাসমান বার থেকে **বিজয় (SutonnyMJ)** মোড অন করে কথা বললে অ্যাপটি নিজেই ইউনিকোড থেকে বিজয়ে রূপান্তর করে `SutonnyMJ` RTF ফরম্যাটে Word-এ পেস্ট করে (Windows-এর আলাদা Bijoy Bayanno কিবোর্ড অন করার প্রয়োজন নেই)। Word-এ স্বয়ংক্রিয়ভাবে `SutonnyMJ` ফন্টে বাংলা চলে আসবে; Photoshop বা Illustrator-এ বিজয় টেক্সট লেয়ারে `SutonnyMJ` ফন্ট সিলেক্ট করে নেবেন। (Bijoy Bayanno-র `Ctrl+Alt+B` হটকির সাথে কনফ্লিক্ট হলে সেটিংস থেকে অ্যাপের হটকি বদলে নিতে পারেন।)
- **গেমস ও Remote Desktop:** ফুল-স্ক্রিন ডাইরেক্টএক্স গেমস বা কিছু Remote Desktop (RDP/AnyDesk) সফটওয়্যার `SendInput` Unicode ইভেন্ট ব্লক করতে পারে। সেক্ষেত্রে সেটিংস থেকে **ক্লিপবোর্ড পেস্ট (Ctrl+V)** পদ্ধতি ব্যবহার করে দেখতে পারেন।

---

# Bangla Voice Typing (English Summary)

An offline Bengali voice typing desktop app for Windows 10/11 (64-bit) powered by `sherpa-onnx` streaming Zipformer2 on CPU, `sounddevice`, and `PySide6`.

- **Always-ready draggable control bar:** Appears on launch, can be dragged anywhere on any monitor (position saved), includes Start/Stop toggle, live audio meter, 1-click **Unicode ↔ Bijoy (SutonnyMJ)** switch, Settings, and Hide-to-tray without stealing focus (`WS_EX_NOACTIVATE`).
- **Live word-by-word typing:** Completed words type forward while speaking (zero Backspace, preserving Bengali conjuncts).
- **Automatic Unicode → Bijoy converter:** Converts Bengali Unicode to legacy `SutonnyMJ` ANSI encoding on the fly when Bijoy mode is active.
- **Offline guarantee:** The installer bundles the Bengali model so the app works offline out of the box. A built-in stdlib (`urllib`) downloader (`model_manager.py`) runs **only** if the model is missing/incomplete or when you click **Download Model** in Settings. Turn off your internet / enable Airplane Mode after setup to verify zero runtime network calls.
- **Model:** Uses `sherpa-onnx-streaming-zipformer-bn-vosk-2026-02-09` (small model; accuracy is not 100% and should be tested on real Bengali speech).
