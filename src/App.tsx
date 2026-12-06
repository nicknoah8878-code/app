import { useEffect, useMemo, useState } from 'react';
import {
  Check,
  Copy,
  Download,
  FileCode2,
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
}

const STEPS_BN = [
  {
    step: '১',
    title: 'সব ফাইল প্রজেক্টে প্রস্তুত আছে',
    body: 'Python সোর্স কোড, আইকন, Inno Setup স্ক্রিপ্ট ও GitHub Actions ওয়ার্কফ্লো (.github/workflows/build-windows.yml) ইতিমধ্যে প্রজেক্ট ফাইলের ভেতরে সেভ করা হয়েছে।',
  },
  {
    step: '২',
    title: 'GitHub-এ আপলোড বা Push করুন',
    body: 'উপরের বোতাম থেকে পরিচ্ছন্ন ZIP ডাউনলোড করে GitHub-এ আপলোড করুন অথবা সরাসরি git push করুন। .github ফোল্ডারটি অবশ্যই থাকতে হবে।',
  },
  {
    step: '৩',
    title: 'Actions থেকে ইনস্টলার ডাউনলোড করুন',
    body: 'GitHub রিপোজিটরির Actions ট্যাবে Build Windows App শেষ হলে Artifacts থেকে BanglaVoiceTyping-Setup.exe ডাউনলোড করে Windows 10/11-এ ইনস্টল করুন।',
  },
];

export default function App() {
  const [files, setFiles] = useState<RepoFileEntry[]>([]);
  const [selectedPath, setSelectedPath] = useState<string>('.github/workflows/build-windows.yml');
  const [query, setQuery] = useState<string>('');
  const [copiedPath, setCopiedPath] = useState<string | null>(null);
  const [copiedGit, setCopiedGit] = useState<boolean>(false);
  const [loadError, setLoadError] = useState<string>('');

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
git commit -m "Initial Bangla Voice Typing project"
git branch -M main
git remote add origin https://github.com/YOUR_USERNAME/bangla-voice-typing.git
git push -u origin main`;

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

  return (
    <div className="min-h-screen bg-slate-50 text-slate-900">
      <header className="border-b border-slate-200 bg-white">
        <div className="mx-auto flex max-w-6xl flex-col gap-5 px-4 py-6 sm:px-6 lg:flex-row lg:items-center lg:justify-between">
          <div className="flex items-start gap-4">
            <div className="flex h-12 w-12 shrink-0 items-center justify-center rounded-xl bg-emerald-600 text-white shadow-sm">
              <Mic className="h-6 w-6" />
            </div>
            <div>
              <h1 className="text-2xl font-bold tracking-tight text-slate-900">
                বাংলা ভয়েস টাইপিং (Bangla Voice Typing)
              </h1>
              <p className="mt-1 text-sm text-slate-600">
                Windows 10/11 (64-bit) অফলাইন বাংলা ভয়েস টাইপিং — ড্র্যাগযোগ্য ফ্লোটিং বার, লাইভ ওয়ার্ড টাইপিং ও Unicode → Bijoy (SutonnyMJ) কনভার্টারসহ GitHub Actions বিল্ডের জন্য প্রস্তুত।
              </p>
            </div>
          </div>

          <div className="flex flex-wrap items-center gap-3">
            <a
              href="/bangla-voice-typing.zip"
              download="bangla-voice-typing.zip"
              className="inline-flex items-center gap-2 rounded-lg bg-emerald-600 px-5 py-2.5 text-sm font-semibold text-white shadow-sm transition hover:bg-emerald-700 focus:outline-none focus:ring-2 focus:ring-emerald-500 focus:ring-offset-2"
            >
              <Download className="h-4 w-4" />
              GitHub-Ready ZIP ডাউনলোড করুন
            </a>
          </div>
        </div>
      </header>

      <main className="mx-auto max-w-6xl space-y-6 px-4 py-6 sm:px-6">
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
                <span className="flex h-7 w-7 items-center justify-center rounded-md bg-emerald-50 text-sm font-bold text-emerald-700">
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
                কমান্ড লাইন দিয়ে GitHub-এ Push করার কমান্ড (ZIP আনজিপ করার পর)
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
              <FolderGit2 className="h-5 w-5 text-emerald-700" />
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
                className="w-full rounded-lg border border-slate-300 bg-white py-1.5 pr-3 pl-9 text-sm text-slate-900 placeholder:text-slate-400 focus:border-emerald-500 focus:outline-none"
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
                              ? 'bg-emerald-600 font-medium text-white'
                              : 'text-slate-700 hover:bg-slate-100'
                          }`}
                        >
                          <span className="flex min-w-0 items-center gap-2">
                            <FileCode2 className="h-3.5 w-3.5 shrink-0 opacity-80" />
                            <span className="truncate font-mono">{file.path}</span>
                          </span>
                          <span
                            className={`ml-2 shrink-0 text-[11px] ${
                              isSelected ? 'text-emerald-100' : 'text-slate-400'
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
                        বাইনারি আইকন ফাইল ({activeFile.path}) — উপরের ZIP-এর ভেতরে অন্তর্ভুক্ত আছে।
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
    </div>
  );
}
