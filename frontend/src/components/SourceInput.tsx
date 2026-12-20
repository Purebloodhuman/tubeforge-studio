import { useRef, useState } from 'react';
import {
  ArrowSquareOut,
  ClipboardText,
  FileAudio,
  FolderOpen,
  LinkSimple,
  MagnifyingGlass,
  SpinnerGap,
  UploadSimple,
  Warning,
  X,
} from '@phosphor-icons/react';
import type { LocalFileInfo, SourceTab, YouTubeInfo } from '../types/studio';
import { formatDuration, formatFileSize, formatViews, isLikelyYouTubeUrl } from '../utils/media';

interface SourceInputProps {
  sourceTab: SourceTab;
  onSourceTabChange: (tab: SourceTab) => void;
  youtubeUrl: string;
  onYoutubeUrlChange: (url: string) => void;
  youtubeInfo: YouTubeInfo | null;
  inspecting: boolean;
  inspectError: string | null;
  onInspect: (explicitUrl?: string, forceRefresh?: boolean) => void;
  localFile: LocalFileInfo | null;
  pickingLocal: boolean;
  pickError: string | null;
  onPickLocalFile: () => void;
  onClearLocalFile: () => void;
  uploadedFile: File | null;
  onUploadedFileChange: (file: File | null) => void;
  uploadDisabled: boolean;
}

export function SourceInput({
  sourceTab,
  onSourceTabChange,
  youtubeUrl,
  onYoutubeUrlChange,
  youtubeInfo,
  inspecting,
  inspectError,
  onInspect,
  localFile,
  pickingLocal,
  pickError,
  onPickLocalFile,
  onClearLocalFile,
  uploadedFile,
  onUploadedFileChange,
  uploadDisabled,
}: SourceInputProps) {
  const fileInputRef = useRef<HTMLInputElement | null>(null);
  const urlInputRef = useRef<HTMLInputElement | null>(null);
  const sourceTabRefs = useRef<Array<HTMLButtonElement | null>>([]);
  const [dragActive, setDragActive] = useState(false);
  const [pasteError, setPasteError] = useState<string | null>(null);

  const handlePaste = async () => {
    setPasteError(null);
    try {
      const text = (await navigator.clipboard.readText()).trim();
      if (text) {
        onYoutubeUrlChange(text);
        if (isLikelyYouTubeUrl(text)) {
          onInspect(text, false);
        }
      } else {
        urlInputRef.current?.focus();
        setPasteError('Clipboard is empty — paste a YouTube URL with Ctrl+V.');
      }
    } catch {
      urlInputRef.current?.focus();
      setPasteError('Clipboard access was blocked — press Ctrl+V to paste.');
    }
  };

  const handleSourceTabKeyDown = (e: React.KeyboardEvent, idx: number) => {
    if (e.key !== 'ArrowLeft' && e.key !== 'ArrowRight') return;
    e.preventDefault();
    const nextIdx = idx === 0 ? 1 : 0;
    onSourceTabChange(nextIdx === 0 ? 'youtube' : 'upload');
    sourceTabRefs.current[nextIdx]?.focus();
  };

  const handleDrop = (e: React.DragEvent) => {
    e.preventDefault();
    setDragActive(false);
    if (uploadDisabled) return;
    const file = e.dataTransfer.files?.[0];
    if (file) onUploadedFileChange(file);
  };

  const viewsLabel = formatViews(youtubeInfo?.view_count);

  return (
    <div className="space-y-4">
      {/* Segmented Source Tabs */}
      <div
        className="grid grid-cols-2 p-1 rounded-xl bg-slate-950/75 border border-slate-700/40 text-xs font-medium"
        role="tablist"
        aria-label="Input source"
      >
        <button
          ref={(el) => {
            sourceTabRefs.current[0] = el;
          }}
          type="button"
          role="tab"
          aria-selected={sourceTab === 'youtube'}
          tabIndex={sourceTab === 'youtube' ? 0 : -1}
          onClick={() => onSourceTabChange('youtube')}
          onKeyDown={(e) => handleSourceTabKeyDown(e, 0)}
          className={`py-2 px-3 rounded-lg flex items-center justify-center gap-2 cursor-pointer transition-all ${
            sourceTab === 'youtube'
              ? 'bg-slate-800/90 text-slate-100 shadow-sm border border-cyan-400/25'
              : 'text-slate-400 hover:text-slate-200'
          }`}
        >
          <LinkSimple size={15} weight="bold" aria-hidden="true" />
          YouTube Link
        </button>

        <button
          ref={(el) => {
            sourceTabRefs.current[1] = el;
          }}
          type="button"
          role="tab"
          aria-selected={sourceTab === 'upload'}
          tabIndex={sourceTab === 'upload' ? 0 : -1}
          onClick={() => onSourceTabChange('upload')}
          onKeyDown={(e) => handleSourceTabKeyDown(e, 1)}
          className={`py-2 px-3 rounded-lg flex items-center justify-center gap-2 cursor-pointer transition-all ${
            sourceTab === 'upload'
              ? 'bg-slate-800/90 text-slate-100 shadow-sm border border-cyan-400/25'
              : 'text-slate-400 hover:text-slate-200'
          }`}
        >
          <UploadSimple size={15} weight="bold" aria-hidden="true" />
          Local Media File
        </button>
      </div>

      {sourceTab === 'youtube' ? (
        <div className="space-y-3">
          <div className="space-y-1.5">
            <label htmlFor="yt-url-input" className="block text-xs font-medium text-slate-300">
              YouTube Video URL
            </label>
            <div className="flex gap-2">
              <div className="bento-input flex-1 min-w-0 rounded-xl flex items-center pr-1.5">
                <input
                  ref={urlInputRef}
                  id="yt-url-input"
                  type="url"
                  value={youtubeUrl}
                  onChange={(e) => {
                    setPasteError(null);
                    onYoutubeUrlChange(e.target.value);
                  }}
                  onPaste={(e) => {
                    const pasted = e.clipboardData?.getData('text')?.trim();
                    if (pasted && isLikelyYouTubeUrl(pasted)) {
                      e.preventDefault();
                      setPasteError(null);
                      onYoutubeUrlChange(pasted);
                      onInspect(pasted, false);
                    }
                  }}
                  onKeyDown={(e) => {
                    if (e.key === 'Enter' && youtubeUrl.trim() && !inspecting) {
                      e.preventDefault();
                      onInspect(undefined, false);
                    }
                  }}
                  placeholder="https://www.youtube.com/watch?v=... or youtu.be/..."
                  className="bg-transparent flex-1 min-w-0 px-3 py-2.5 text-xs tech-mono placeholder:text-slate-500 focus:outline-none"
                />
                {youtubeUrl && (
                  <button
                    type="button"
                    onClick={() => {
                      setPasteError(null);
                      onYoutubeUrlChange('');
                      urlInputRef.current?.focus();
                    }}
                    title="Clear URL"
                    aria-label="Clear URL"
                    className="p-1.5 rounded-lg text-slate-400 hover:text-slate-100 hover:bg-slate-700/50 cursor-pointer"
                  >
                    <X size={14} weight="bold" aria-hidden="true" />
                  </button>
                )}
                <button
                  type="button"
                  onClick={handlePaste}
                  title="Paste from clipboard"
                  aria-label="Paste URL from clipboard"
                  className="p-1.5 rounded-lg text-slate-400 hover:text-cyan-300 hover:bg-slate-700/50 cursor-pointer"
                >
                  <ClipboardText size={15} weight="bold" aria-hidden="true" />
                </button>
              </div>

              <button
                type="button"
                onClick={() => onInspect(undefined, true)}
                disabled={inspecting || !youtubeUrl.trim()}
                className="px-3.5 py-2.5 rounded-xl bento-subcard hover:border-cyan-400/45 text-xs font-medium text-cyan-300 flex items-center gap-1.5 cursor-pointer disabled:opacity-50 disabled:cursor-not-allowed shrink-0 transition-colors"
                title="Refresh resolutions, audio streams, and caption tracks"
              >
                {inspecting ? (
                  <SpinnerGap size={15} className="animate-spin" aria-hidden="true" />
                ) : (
                  <MagnifyingGlass size={15} weight="bold" aria-hidden="true" />
                )}
                Inspect
              </button>
            </div>
            {pasteError && (
              <p className="text-[11px] text-amber-300" role="alert">
                {pasteError}
              </p>
            )}
          </div>

          {inspectError && (
            <div className="p-3 rounded-xl bg-red-500/12 border border-red-400/30 text-xs text-red-200 flex items-start gap-2">
              <Warning size={16} weight="fill" className="text-red-400 shrink-0 mt-0.5" aria-hidden="true" />
              <span className="break-words">{inspectError}</span>
            </div>
          )}

          {/* Skeleton Loading Card */}
          {inspecting && !youtubeInfo && (
            <div className="p-3 rounded-xl bento-subcard flex items-start gap-3 animate-pulse">
              <div className="w-28 h-16 rounded-lg bg-slate-800/90 shrink-0" />
              <div className="flex-1 space-y-2 py-0.5">
                <div className="h-3.5 bg-slate-800/90 rounded w-5/6" />
                <div className="h-3 bg-slate-800/80 rounded w-3/5" />
                <div className="h-2.5 bg-slate-800/70 rounded w-2/5" />
              </div>
            </div>
          )}

          {/* Inspected Video Preview Card */}
          {youtubeInfo && (
            <div className="p-3 rounded-xl bento-subcard flex items-start gap-3">
              <div className="relative shrink-0">
                {youtubeInfo.thumbnail ? (
                  <img
                    src={youtubeInfo.thumbnail}
                    alt={youtubeInfo.title}
                    className="w-28 h-16 rounded-lg object-cover border border-slate-600/40 bg-slate-900"
                  />
                ) : (
                  <div className="w-28 h-16 rounded-lg bg-cyan-500/10 border border-cyan-400/25 flex items-center justify-center tech-mono text-xs text-cyan-300">
                    {youtubeInfo.duration_string || formatDuration(youtubeInfo.duration)}
                  </div>
                )}
                <span className="absolute bottom-1 right-1 px-1.5 py-0.5 rounded bg-slate-950/85 text-[10px] tech-mono text-slate-100 border border-slate-700/60">
                  {youtubeInfo.is_live
                    ? 'LIVE'
                    : youtubeInfo.duration_string || formatDuration(youtubeInfo.duration)}
                </span>
              </div>

              <div className="min-w-0 flex-1 space-y-1">
                <div className="flex items-start justify-between gap-2">
                  <div className="text-xs font-semibold text-slate-100 line-clamp-2 leading-snug">
                    {youtubeInfo.title}
                  </div>
                  <a
                    href={youtubeInfo.webpage_url}
                    target="_blank"
                    rel="noopener noreferrer"
                    title="Open on YouTube"
                    className="p-1 rounded-md text-slate-400 hover:text-cyan-300 shrink-0"
                  >
                    <ArrowSquareOut size={14} weight="bold" aria-hidden="true" />
                  </a>
                </div>

                <div className="flex flex-wrap items-center gap-x-2 gap-y-0.5 text-[11px] text-slate-400">
                  <span className="truncate max-w-[150px] text-slate-300">{youtubeInfo.channel}</span>
                  {viewsLabel && <span>• {viewsLabel}</span>}
                  {youtubeInfo.upload_date && <span className="tech-mono">• {youtubeInfo.upload_date}</span>}
                </div>

                <div className="flex flex-wrap items-center gap-1.5 pt-0.5 text-[10px] tech-mono">
                  <span className="px-1.5 py-0.5 rounded bg-cyan-500/12 border border-cyan-400/25 text-cyan-300">
                    {youtubeInfo.video_qualities.length} video tiers
                  </span>
                  <span className="px-1.5 py-0.5 rounded bg-slate-800/80 border border-slate-600/35 text-slate-300">
                    {youtubeInfo.subtitles.manual.length} manual • {youtubeInfo.subtitles.auto.length} auto subs
                  </span>
                </div>
              </div>
            </div>
          )}

          {youtubeInfo?.chinese_caption_warning && (
            <div className="p-3 rounded-xl bg-amber-500/12 border border-amber-400/35 text-xs text-amber-200 flex items-start gap-2">
              <Warning size={16} weight="fill" className="text-amber-400 shrink-0 mt-0.5" aria-hidden="true" />
              <span>{youtubeInfo.chinese_caption_warning}</span>
            </div>
          )}
        </div>
      ) : (
        <div className="space-y-3">
          {/* Native Windows Zero-Copy File Picker */}
          <button
            type="button"
            disabled={uploadDisabled || pickingLocal}
            onClick={onPickLocalFile}
            className="w-full py-3 px-4 rounded-xl bento-primary-btn text-xs font-semibold flex items-center justify-center gap-2 cursor-pointer disabled:opacity-55 disabled:cursor-not-allowed transition-all"
          >
            {pickingLocal ? (
              <SpinnerGap size={16} className="animate-spin" aria-hidden="true" />
            ) : (
              <FolderOpen size={16} weight="bold" aria-hidden="true" />
            )}
            <span>
              {pickingLocal
                ? 'Waiting for Windows file picker...'
                : 'Browse Local File (Instant — Zero Upload)'}
            </span>
          </button>

          {pickError && (
            <div className="p-2.5 rounded-xl bg-red-500/12 border border-red-400/30 text-xs text-red-200 flex items-start gap-2">
              <Warning size={15} weight="fill" className="text-red-400 shrink-0 mt-0.5" aria-hidden="true" />
              <span className="break-words">{pickError}</span>
            </div>
          )}

          {localFile && (
            <div
              className="p-3 rounded-xl bento-subcard border-emerald-400/35 flex items-center justify-between gap-3"
              title={localFile.path}
            >
              <div className="flex items-center gap-2.5 min-w-0">
                <FileAudio size={20} weight="duotone" className="text-emerald-400 shrink-0" aria-hidden="true" />
                <div className="min-w-0 space-y-0.5">
                  <div className="flex items-center gap-1.5 min-w-0">
                    <span className="text-xs font-medium text-slate-100 truncate">{localFile.name}</span>
                    <span className="px-1.5 py-0.5 rounded bg-emerald-500/15 border border-emerald-400/35 text-[10px] tech-mono text-emerald-300 shrink-0">
                      ZERO-COPY
                    </span>
                  </div>
                  <div className="text-[11px] text-slate-400 tech-mono truncate">
                    {formatFileSize(localFile.size)} • {localFile.path}
                  </div>
                </div>
              </div>
              <button
                type="button"
                disabled={uploadDisabled}
                onClick={onClearLocalFile}
                aria-label="Remove linked local file"
                className="p-1.5 rounded-lg hover:bg-slate-700/60 text-slate-400 hover:text-slate-100 cursor-pointer shrink-0"
              >
                <X size={15} weight="bold" aria-hidden="true" />
              </button>
            </div>
          )}

          <input
            ref={fileInputRef}
            type="file"
            accept=".mp4,.mkv,.mov,.webm,.avi,.m4v,.flv,.ts,.mp3,.wav,.m4a,.flac,.ogg,.opus,.aac,.wma,video/*,audio/*"
            disabled={uploadDisabled}
            onChange={(e) => {
              const f = e.target.files?.[0];
              if (f) onUploadedFileChange(f);
            }}
            className="hidden"
          />

          <div
            onDragOver={(e) => {
              e.preventDefault();
              if (!uploadDisabled) setDragActive(true);
            }}
            onDragLeave={() => setDragActive(false)}
            onDrop={handleDrop}
            onClick={() => !uploadDisabled && fileInputRef.current?.click()}
            role="button"
            tabIndex={0}
            onKeyDown={(e) => {
              if ((e.key === 'Enter' || e.key === ' ') && !uploadDisabled) {
                e.preventDefault();
                fileInputRef.current?.click();
              }
            }}
            className={`p-4 rounded-xl border-2 border-dashed text-center space-y-1.5 transition-all cursor-pointer ${
              dragActive
                ? 'border-cyan-400 bg-cyan-500/12'
                : 'border-slate-600/60 bg-slate-950/55 hover:border-cyan-400/50'
            } ${uploadDisabled ? 'opacity-50 cursor-not-allowed' : ''}`}
          >
            <UploadSimple size={22} weight="duotone" className="mx-auto text-cyan-400" aria-hidden="true" />
            <div className="text-xs font-medium text-slate-300">
              Or drag &amp; drop a file here (browser upload fallback)
            </div>
            <div className="text-[11px] text-slate-400 tech-mono">
              MP4, MKV, MOV, WEBM, MP3, WAV, M4A, FLAC (up to 2 GB)
            </div>
          </div>

          {uploadedFile && (
            <div className="p-3 rounded-xl bento-subcard flex items-center justify-between gap-3">
              <div className="flex items-center gap-2.5 min-w-0">
                <FileAudio size={20} weight="duotone" className="text-cyan-400 shrink-0" aria-hidden="true" />
                <div className="min-w-0">
                  <div className="text-xs font-medium text-slate-100 truncate">{uploadedFile.name}</div>
                  <div className="text-xs text-slate-400 tech-mono">{formatFileSize(uploadedFile.size)}</div>
                </div>
              </div>
              <button
                type="button"
                disabled={uploadDisabled}
                onClick={() => {
                  onUploadedFileChange(null);
                  if (fileInputRef.current) fileInputRef.current.value = '';
                }}
                aria-label="Remove selected file"
                className="p-1.5 rounded-lg hover:bg-slate-700/60 text-slate-400 hover:text-slate-100 cursor-pointer"
              >
                <X size={15} weight="bold" aria-hidden="true" />
              </button>
            </div>
          )}
        </div>
      )}
    </div>
  );
}
