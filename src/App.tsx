import { useEffect, useMemo, useState } from 'react';
import {
  AlertTriangle,
  Check,
  Copy,
  Download,
  FileCode2,
  FolderDown,
  FolderGit2,
  Mic,
  Search,
  Terminal,
} from 'lucide-react';

interface RepoFileEntry {
  path: string;
  size: number;
  binary: boolean;
  content: string;
  contentBase64?: string;
}

interface DirectoryHandleLike {
  getDirectoryHandle(name: string, options?: { create?: boolean }): Promise<DirectoryHandleLike>;
  getFileHandle(name: string, options?: { create?: boolean }): Promise<{
    createWritable(): Promise<{
      write(data: Uint8Array | string): Promise<void>;
      close(): Promise<void>;
    }>;
  }>;
}

const STEPS_BN = [
  {
    step: '১',
    title: 'সব ফাইল সরাসরি সেভ বা ডাউনলোড করুন',
    body: 'Chrome যদি ZIP ব্লক করে, তাহলে "ফোল্ডারে সরাসরি সেভ করুন" বোতাম দিয়ে কোনো ZIP ছাড়াই সব ফাইল পিসির একটি খালি ফোল্ডারে সেভ করুন।',
  },
  {
    step: '২',
    title: 'GitHub-এ আপলোড বা Push করুন',
    body: 'সেভ করা ফোল্ডারের সব ফাইল (.github/workflows/build-windows.yml সহ) GitHub-এ আপলোড করুন বা নিচের কমান্ড দিয়ে git push করুন।',
  },
  {
    step: '৩',
    title: 'ইনস্টলার ডাউনলোড করুন (Setup-Windows-x64 বা Releases)',
    body: 'GitHub Actions-এ Build শেষ হলে দুটি ফাইলের মধ্যে শুধু BanglaVoiceTyping-Setup-Windows-x64 ডাউনলোড করুন (Portable-এর দরকার নেই), অথবা আপনার রিপোজিটরির Releases থেকে সরাসরি BanglaVoiceTyping-Setup.exe নামিয়ে ইনস্টল করুন।',
  },
];

function base64ToUint8Array(base64: string): Uint8Array {
  const binaryStr = atob(base64);
  const bytes = new Uint8Array(binaryStr.length);
  for (let i = 0; i < binaryStr.length; i += 1) {
    bytes[i] = binaryStr.charCodeAt(i);
  }
  return bytes;
}

const CRC_TABLE = (() => {
  const table = new Uint32Array(256);
  for (let n = 0; n < 256; n += 1) {
    let c = n;
    for (let k = 0; k < 8; k += 1) {
      c = c & 1 ? 0xedb88320 ^ (c >>> 1) : c >>> 1;
    }
    table[n] = c >>> 0;
  }
  return table;
})();

function crc32(data: Uint8Array): number {
  let crc = 0xffffffff;
  for (let i = 0; i < data.length; i += 1) {
    crc = CRC_TABLE[(crc ^ data[i]) & 0xff] ^ (crc >>> 8);
  }
  return (crc ^ 0xffffffff) >>> 0;
}

function buildZipBlob(entries: RepoFileEntry[]): Blob {
  const encoder = new TextEncoder();
  const localChunks: Uint8Array[] = [];
  const centralChunks: Uint8Array[] = [];
  let offset = 0;

  for (const entry of entries) {
    const nameBytes = encoder.encode(entry.path.replace(/^\/+/, ''));
    const data =
      entry.binary && entry.contentBase64 ? base64ToUint8Array(entry.contentBase64) : encoder.encode(entry.content);
    const crc = crc32(data);
    const size = data.length;

    const localHeader = new Uint8Array(30 + nameBytes.length);
    const lv = new DataView(localHeader.buffer);
    lv.setUint32(0, 0x04034b50, true);
    lv.setUint16(4, 20, true);
    lv.setUint16(6, 0x0800, true); // UTF-8 filename flag
    lv.setUint16(8, 0, true); // STORE (zero-dependency, instant & WinRAR-safe)
    lv.setUint16(10, 0, true);
    lv.setUint16(12, 0, true);
    lv.setUint32(14, crc, true);
    lv.setUint32(18, size, true);
    lv.setUint32(22, size, true);
    lv.setUint16(26, nameBytes.length, true);
    lv.setUint16(28, 0, true);
    localHeader.set(nameBytes, 30);

    localChunks.push(localHeader, data);

    const centralHeader = new Uint8Array(46 + nameBytes.length);
    const cv = new DataView(centralHeader.buffer);
    cv.setUint32(0, 0x02014b50, true);
    cv.setUint16(4, 20, true);
    cv.setUint16(6, 20, true);
    cv.setUint16(8, 0x0800, true);
    cv.setUint16(10, 0, true);
    cv.setUint16(12, 0, true);
    cv.setUint16(14, 0, true);
    cv.setUint32(16, crc, true);
    cv.setUint32(20, size, true);
    cv.setUint32(24, size, true);
    cv.setUint16(28, nameBytes.length, true);
    cv.setUint16(30, 0, true);
    cv.setUint16(32, 0, true);
    cv.setUint16(34, 0, true);
    cv.setUint16(36, 0, true);
    cv.setUint32(38, 0, true);
    cv.setUint32(42, offset, true);
    centralHeader.set(nameBytes, 46);

    centralChunks.push(centralHeader);
    offset += localHeader.length + size;
  }

  let centralSize = 0;
  for (const c of centralChunks) centralSize += c.length;

  const eocd = new Uint8Array(22);
  const ev = new DataView(eocd.buffer);
  ev.setUint32(0, 0x06054b50, true);
  ev.setUint16(4, 0, true);
  ev.setUint16(6, 0, true);
  ev.setUint16(8, entries.length, true);
  ev.setUint16(10, entries.length, true);
  ev.setUint32(12, centralSize, true);
  ev.setUint32(16, offset, true);
  ev.setUint16(20, 0, true);

  const blobParts: BlobPart[] = [...localChunks, ...centralChunks, eocd].map(
    (u8) => u8.buffer.slice(u8.byteOffset, u8.byteOffset + u8.byteLength) as ArrayBuffer
  );
  return new Blob(blobParts, { type: 'application/zip' });
}

export default function App() {
  const [files, setFiles] = useState<RepoFileEntry[]>([]);
  const [selectedPath, setSelectedPath] = useState<string>('.github/workflows/build-windows.yml');
  const [query, setQuery] = useState<string>('');
  const [copiedPath, setCopiedPath] = useState<string | null>(null);
  const [copiedGit, setCopiedGit] = useState<boolean>(false);
  const [loadError, setLoadError] = useState<string>('');
  const [saveState, setSaveState] = useState<{
    status: 'idle' | 'saving' | 'done' | 'error';
    message: string;
  }>({ status: 'idle', message: '' });

  const supportsDirectoryPicker =
    typeof window !== 'undefined' &&
    'showDirectoryPicker' in window &&
    typeof (window as unknown as { showDirectoryPicker?: unknown }).showDirectoryPicker === 'function';

  useEffect(() => {
    fetch('/project-files.json')
      .then((res) => {
        if (!res.ok) {
          throw new Error(`HTTP ${res.status}`);
        }
        return res.json() as Promise<RepoFileEntry[]>;
      })
      .then((data) => {
        setFiles(data);
        if (data.length > 0 && !data.some((f) => f.path === '.github/workflows/build-windows.yml')) {
          setSelectedPath(data[0].path);
        }
      })
      .catch((err: unknown) => {
        setLoadError(err instanceof Error ? err.message : 'Failed to load file list');
      });
  }, []);

  const filteredFiles = useMemo(() => {
    const q = query.trim().toLowerCase();
    if (!q) return files;
    return files.filter((f) => f.path.toLowerCase().includes(q));
  }, [files, query]);

  const activeFile = useMemo(
    () => files.find((f) => f.path === selectedPath) ?? filteredFiles[0] ?? null,
    [files, filteredFiles, selectedPath]
  );

  const gitCommands = `git init
git add .
git commit -m "Universal Voice Typing release"
git branch -M main
git remote add origin https://github.com/YOUR_USERNAME/bangla-voice-typing.git
git push -u origin main`;

  const handleSaveToFolder = async () => {
    if (!supportsDirectoryPicker) {
      setSaveState({
        status: 'error',
        message: 'এই ব্রাউজারে সরাসরি ফোল্ডার সেভ সাপোর্ট নেই। অনুগ্রহ করে Chrome বা Edge ব্যবহার করুন অথবা ZIP ডাউনলোড করুন।',
      });
      return;
    }
    if (files.length === 0) return;

    try {
      const picker = (
        window as unknown as {
          showDirectoryPicker: (opts?: { mode?: 'read' | 'readwrite' }) => Promise<DirectoryHandleLike>;
        }
      ).showDirectoryPicker;

      const rootHandle = await picker({ mode: 'readwrite' });
      setSaveState({ status: 'saving', message: 'ফাইল সেভ হচ্ছে...' });

      let savedCount = 0;
      for (const file of files) {
        const parts = file.path.split('/').filter(Boolean);
        let dirHandle = rootHandle;
        for (let i = 0; i < parts.length - 1; i += 1) {
          dirHandle = await dirHandle.getDirectoryHandle(parts[i], { create: true });
        }
        const fileName = parts[parts.length - 1];
        const fileHandle = await dirHandle.getFileHandle(fileName, { create: true });
        const writable = await fileHandle.createWritable();
        if (file.binary && file.contentBase64) {
          await writable.write(base64ToUint8Array(file.contentBase64));
        } else {
          await writable.write(file.content);
        }
        await writable.close();
        savedCount += 1;
      }

      setSaveState({
        status: 'done',
        message: `সফলভাবে ${savedCount}টি ফাইল আপনার নির্বাচিত ফোল্ডারে সেভ হয়েছে (কোনো ZIP ডাউনলোড ছাড়াই)।`,
      });
    } catch (err: unknown) {
      if (err instanceof DOMException && err.name === 'AbortError') {
        setSaveState({ status: 'idle', message: '' });
        return;
      }
      if (err instanceof DOMException && err.name === 'SecurityError') {
        setSaveState({
          status: 'error',
          message:
            'প্রিভিউ ফ্রেমের (iframe) ভেতর ব্রাউজার ফোল্ডার অ্যাক্সেস ব্লক করে। অনুগ্রহ করে ডান-উপরের "Open in new tab" দিয়ে পেজটি নতুন ট্যাবে খুলে আবার ক্লিক করুন।',
        });
        return;
      }
      setSaveState({
        status: 'error',
        message: `ফোল্ডারে সেভ করতে সমস্যা হয়েছে: ${err instanceof Error ? err.message : 'অজানা ত্রুটি'}`,
      });
    }
  };

  const handleCopyFile = async () => {
    if (!activeFile || activeFile.binary) return;
    try {
      await navigator.clipboard.writeText(activeFile.content);
      setCopiedPath(activeFile.path);
      setTimeout(() => setCopiedPath(null), 2000);
    } catch {
      // Clipboard blocked in restricted context
    }
  };

  const handleCopyGit = async () => {
    try {
      await navigator.clipboard.writeText(gitCommands);
      setCopiedGit(true);
      setTimeout(() => setCopiedGit(false), 2000);
    } catch {
      // Clipboard blocked
    }
  };

  const handleDownloadZip = () => {
    if (files.length === 0) return;
    const blob = buildZipBlob(files);
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = 'bangla-voice-typing.zip';
    document.body.appendChild(a);
    a.click();
    a.remove();
    setTimeout(() => URL.revokeObjectURL(url), 5000);
  };

  return (
    <div className="min-h-screen bg-sky-50/40 text-slate-900">
      <header className="border-b border-sky-200/80 bg-white">
        <div className="mx-auto flex max-w-6xl flex-col gap-5 px-4 py-6 sm:px-6 lg:flex-row lg:items-center lg:justify-between">
          <div className="flex items-start gap-4">
            <div className="flex h-12 w-12 shrink-0 items-center justify-center rounded-full bg-gradient-to-br from-sky-500 to-blue-600 text-white shadow-sm">
              <Mic className="h-6 w-6" />
            </div>
            <div>
              <h1 className="text-2xl font-bold tracking-tight text-slate-900">
                Universal Voice Typing — বাংলা • English •{' '}
                <span dir="rtl" className="inline-block">العربية</span> •{' '}
                <span dir="rtl" className="inline-block">اردو</span>
              </h1>
              <p className="mt-1 text-sm text-slate-600">
                Windows 10/11 (64-bit) সম্পূর্ণ অফলাইন বহুভাষী ভয়েস টাইপিং — স্বাগত স্ক্রিন, আধুনিক Fluent ডিজাইন ও ভাসমান মিনি উইজেট, বাংলা Unicode ও বিজয় (SutonnyMJ), হালকা ইনস্টলার ও ১০০% ক্লিন আনইনস্টলার।
              </p>
            </div>
          </div>

          <div className="flex shrink-0 flex-wrap items-center gap-3 sm:flex-nowrap">
            <button
              type="button"
              onClick={handleSaveToFolder}
              disabled={files.length === 0 || saveState.status === 'saving'}
              className="inline-flex items-center gap-2 rounded-lg bg-blue-600 px-4 py-2.5 text-sm font-semibold text-white shadow-sm transition hover:bg-blue-700 focus:outline-none focus:ring-2 focus:ring-blue-500 focus:ring-offset-2 disabled:cursor-not-allowed disabled:opacity-60"
            >
              <FolderDown className="h-4 w-4" />
              {saveState.status === 'saving' ? 'সেভ হচ্ছে...' : 'ফোল্ডারে সরাসরি সেভ করুন'}
            </button>

            <button
              type="button"
              onClick={handleDownloadZip}
              disabled={files.length === 0}
              className="inline-flex items-center gap-2 rounded-lg border border-slate-300 bg-white px-4 py-2.5 text-sm font-semibold text-slate-800 shadow-xs transition hover:bg-slate-50 focus:outline-none focus:ring-2 focus:ring-blue-500 focus:ring-offset-2 disabled:cursor-not-allowed disabled:opacity-60"
            >
              <Download className="h-4 w-4" />
              ZIP ডাউনলোড করুন
            </button>
          </div>
        </div>

        {saveState.status !== 'idle' && saveState.message && (
          <div className="mx-auto max-w-6xl px-4 pb-4 sm:px-6">
            <div
              role="status"
              className={`rounded-lg border px-4 py-2.5 text-sm font-medium ${
                saveState.status === 'done'
                  ? 'border-emerald-200 bg-emerald-50 text-emerald-800'
                  : saveState.status === 'error'
                  ? 'border-rose-200 bg-rose-50 text-rose-800'
                  : 'border-slate-200 bg-slate-100 text-slate-700'
              }`}
            >
              {saveState.message}
            </div>
          </div>
        )}
      </header>

      <main className="mx-auto max-w-6xl space-y-6 px-4 py-6 sm:px-6">
        <section
          aria-labelledby="chrome-notice-heading"
          className="rounded-xl border border-amber-200 bg-amber-50/80 p-4 text-sm text-amber-950"
        >
          <div className="flex items-start gap-3">
            <AlertTriangle className="mt-0.5 h-5 w-5 shrink-0 text-amber-600" />
            <div className="space-y-1.5">
              <h2 id="chrome-notice-heading" className="font-semibold text-amber-950">
                Chrome ডাউনলোড "Dangerous" দেখালে কী করবেন?
              </h2>
              <p className="leading-relaxed text-amber-900">
                ১) এই পেজ থেকে ZIP ডাউনলোড Chrome ব্লক করলে নীল <strong>ফোল্ডারে সরাসরি সেভ করুন</strong> বোতামে ক্লিক করে পিসির একটি খালি ফোল্ডার বেছে নিন—তাহলে কোনো ZIP ডাউনলোড ছাড়াই সব ফাইল সেভ হবে। অথবা Chrome-এ <kbd className="rounded border border-amber-300 bg-white px-1.5 py-0.5 font-mono text-xs">Ctrl+J</kbd> চেপে <strong>Keep dangerous file</strong> দিন।
              </p>
              <p className="leading-relaxed text-amber-900">
                ২) GitHub Actions থেকে তৈরি <strong>BanglaVoiceTyping-Setup.exe</strong> ফাইলে পেইড ডিজিটাল কোড-সাইনিং সার্টিফিকেট না থাকায় প্রথমবার Chrome বা Windows SmartScreen সতর্কতা দেখাতে পারে। ফাইলটি নিজেই আপনার GitHub রিপোজিটরি থেকে বিল্ড করা—তাই নিশ্চিন্তে <kbd className="rounded border border-amber-300 bg-white px-1.5 py-0.5 font-mono text-xs">Ctrl+J</kbd> → <strong>Keep</strong> এবং Windows-এ <strong>More info → Run anyway</strong> ব্যবহার করতে পারেন, অথবা সরাসরি Python দিয়ে সোর্স থেকে চালাতে পারেন।
              </p>
            </div>
          </div>
        </section>

        <section aria-labelledby="steps-heading" className="grid gap-4 md:grid-cols-3">
          <h2 id="steps-heading" className="sr-only">
            GitHub আপলোড ও বিল্ড ধাপসমূহ
          </h2>
          {STEPS_BN.map((item) => (
            <article
              key={item.step}
              className="rounded-xl border border-slate-200 bg-white p-5 shadow-xs"
            >
              <div className="flex items-center gap-3">
                <span className="flex h-7 w-7 items-center justify-center rounded-md bg-blue-50 text-sm font-bold text-blue-700">
                  {item.step}
                </span>
                <h3 className="text-base font-semibold text-slate-900">{item.title}</h3>
              </div>
              <p className="mt-2.5 text-sm leading-relaxed text-slate-600">{item.body}</p>
            </article>
          ))}
        </section>

        <section
          aria-labelledby="git-push-heading"
          className="rounded-xl border border-slate-200 bg-white p-5 shadow-xs"
        >
          <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
            <div className="flex items-center gap-2.5">
              <Terminal className="h-5 w-5 text-slate-700" />
              <h2 id="git-push-heading" className="text-base font-semibold text-slate-900">
                কমান্ড লাইন দিয়ে GitHub-এ Push করার কমান্ড (ফোল্ডার সেভ বা আনজিপ করার পর)
              </h2>
            </div>
            <button
              type="button"
              onClick={handleCopyGit}
              className="inline-flex items-center gap-1.5 self-start rounded-md border border-slate-300 bg-slate-50 px-3 py-1.5 text-xs font-medium text-slate-700 transition hover:bg-slate-100"
            >
              {copiedGit ? <Check className="h-3.5 w-3.5 text-emerald-600" /> : <Copy className="h-3.5 w-3.5" />}
              {copiedGit ? 'কপি হয়েছে' : 'কমান্ড কপি করুন'}
            </button>
          </div>
          <pre className="mt-3 overflow-x-auto rounded-lg bg-slate-900 p-4 text-xs leading-relaxed text-slate-100">
            <code>{gitCommands}</code>
          </pre>
        </section>

        <section
          aria-labelledby="files-heading"
          className="overflow-hidden rounded-xl border border-slate-200 bg-white shadow-xs"
        >
          <div className="flex flex-col gap-3 border-b border-slate-200 bg-slate-50/70 px-5 py-3.5 sm:flex-row sm:items-center sm:justify-between">
            <div className="flex items-center gap-2">
              <FolderGit2 className="h-5 w-5 text-blue-700" />
              <h2 id="files-heading" className="text-base font-semibold text-slate-900">
                প্রজেক্ট ফাইলসমূহ ({files.length}টি ফাইল প্রস্তুত)
              </h2>
            </div>

            <div className="relative w-full sm:w-72">
              <label htmlFor="file-search" className="sr-only">
                ফাইল খুঁজুন
              </label>
              <Search className="pointer-events-none absolute top-2.5 left-3 h-4 w-4 text-slate-400" />
              <input
                id="file-search"
                type="text"
                value={query}
                onChange={(e) => setQuery(e.target.value)}
                placeholder="ফাইলের নাম লিখুন..."
                className="w-full rounded-lg border border-slate-300 bg-white py-1.5 pr-3 pl-9 text-sm text-slate-900 placeholder:text-slate-400 focus:border-blue-500 focus:outline-none"
              />
            </div>
          </div>

          {loadError ? (
            <div className="p-6 text-sm text-rose-700">ফাইল তালিকা লোড করতে সমস্যা হয়েছে: {loadError}</div>
          ) : (
            <div className="grid min-h-[420px] lg:grid-cols-12">
              <nav
                aria-label="প্রজেক্ট ফাইল তালিকা"
                className="max-h-[480px] overflow-y-auto border-b border-slate-200 bg-slate-50/40 p-2 lg:col-span-4 lg:border-r lg:border-b-0"
              >
                <ul className="space-y-1">
                  {filteredFiles.map((file) => {
                    const isSelected = activeFile?.path === file.path;
                    return (
                      <li key={file.path}>
                        <button
                          type="button"
                          onClick={() => setSelectedPath(file.path)}
                          className={`flex w-full items-center justify-between rounded-md px-3 py-2 text-left text-xs transition ${
                            isSelected
                              ? 'bg-blue-600 font-medium text-white'
                              : 'text-slate-700 hover:bg-slate-100'
                          }`}
                        >
                          <span className="flex min-w-0 items-center gap-2">
                            <FileCode2 className="h-3.5 w-3.5 shrink-0 opacity-80" />
                            <span className="truncate font-mono">{file.path}</span>
                          </span>
                          <span
                            className={`ml-2 shrink-0 text-[11px] ${
                              isSelected ? 'text-blue-100' : 'text-slate-400'
                            }`}
                          >
                            {Math.max(1, Math.round(file.size / 1024))} KB
                          </span>
                        </button>
                      </li>
                    );
                  })}
                </ul>
              </nav>

              <div className="flex flex-col lg:col-span-8">
                {activeFile ? (
                  <>
                    <div className="flex items-center justify-between border-b border-slate-200 px-4 py-2.5">
                      <span className="font-mono text-xs font-medium text-slate-700">
                        {activeFile.path}
                      </span>
                      {!activeFile.binary && (
                        <button
                          type="button"
                          onClick={handleCopyFile}
                          className="inline-flex items-center gap-1.5 rounded-md border border-slate-300 bg-white px-2.5 py-1 text-xs font-medium text-slate-700 transition hover:bg-slate-50"
                        >
                          {copiedPath === activeFile.path ? (
                            <Check className="h-3.5 w-3.5 text-emerald-600" />
                          ) : (
                            <Copy className="h-3.5 w-3.5" />
                          )}
                          {copiedPath === activeFile.path ? 'কপি হয়েছে' : 'কপি করুন'}
                        </button>
                      )}
                    </div>
                    {activeFile.binary ? (
                      <div className="flex flex-1 items-center justify-center p-8 text-sm text-slate-500">
                        বাইনারি ফাইল ({activeFile.path}) — ফোল্ডার সেভ ও ZIP-এ অন্তর্ভুক্ত আছে।
                      </div>
                    ) : (
                      <pre className="max-h-[430px] flex-1 overflow-auto bg-slate-950 p-4 text-xs leading-relaxed text-slate-100">
                        <code>{activeFile.content}</code>
                      </pre>
                    )}
                  </>
                ) : (
                  <div className="flex flex-1 items-center justify-center p-8 text-sm text-slate-500">
                    কোনো ফাইল পাওয়া যায়নি।
                  </div>
                )}
              </div>
            </div>
          )}
        </section>
      </main>

      <footer className="border-t border-sky-200/70 bg-white/80 py-4 text-center text-xs text-slate-500">
        © ২০২৬ মাওলানা মাহমুদুল হাসান আরমান (Maulana Mahmudul Hasan Arman) — সর্বস্বত্ব সংরক্ষিত।
      </footer>
    </div>
  );
}
