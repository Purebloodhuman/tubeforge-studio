import { useMemo, useState } from 'react';
import {
  ClosedCaptioning,
  Cpu,
  DownloadSimple,
  MagnifyingGlass,
  Microphone,
  PencilSimpleLine,
  Sparkle,
  Translate,
} from '@phosphor-icons/react';
import type {
  CaptionTrackInfo,
  ChineseScript,
  ComputeDevice,
  ModelSize,
  SourceTab,
  SubtitleFormat,
  SubtitleSource,
  SubtitleSubMode,
  YouTubeInfo,
} from '../types/studio';

interface SubtitleOptionsProps {
  sourceTab: SourceTab;
  youtubeInfo: YouTubeInfo | null;
  subMode: SubtitleSubMode;
  onSubModeChange: (mode: SubtitleSubMode) => void;
  // Whisper settings
  model: ModelSize;
  onModelChange: (m: ModelSize) => void;
  device: ComputeDevice;
  onDeviceChange: (d: ComputeDevice) => void;
  cudaAvailable: boolean;
  language: string;
  onLanguageChange: (l: string) => void;
  chineseScript: ChineseScript;
  onChineseScriptChange: (s: ChineseScript) => void;
  vadFilter: boolean;
  onVadFilterChange: (v: boolean) => void;
  // Existing YouTube caption settings
  selectedCaptionLang: string;
  selectedCaptionSource: SubtitleSource;
  onSelectCaption: (lang: string, source: SubtitleSource) => void;
  quickSubFormat: SubtitleFormat;
  onQuickSubFormatChange: (fmt: SubtitleFormat) => void;
  // Actions
  canRunWhisper: boolean;
  canOpenCaptionsInEditor: boolean;
  canQuickDownloadCaptions: boolean;
  isTranscribing: boolean;
  onStartWhisper: () => void;
  onOpenCaptionsInEditor: () => void;
  onQuickDownloadCaptions: () => void;
}

const LANGUAGES = [
  { value: 'auto', label: 'Auto-detect Audio Language' },
  { value: 'zh', label: 'Chinese — Mandarin (中文)' },
  { value: 'yue', label: 'Chinese — Cantonese (粤语)' },
  { value: 'en', label: 'English' },
  { value: 'ja', label: 'Japanese (日本語)' },
  { value: 'ko', label: 'Korean (한국어)' },
  { value: 'es', label: 'Spanish (Español)' },
  { value: 'fr', label: 'French (Français)' },
  { value: 'de', label: 'German (Deutsch)' },
  { value: 'vi', label: 'Vietnamese' },
  { value: 'th', label: 'Thai' },
  { value: 'id', label: 'Indonesian' },
  { value: 'ms', label: 'Malay' },
];

export function SubtitleOptions({
  sourceTab,
  youtubeInfo,
  subMode,
  onSubModeChange,
  model,
  onModelChange,
  device,
  onDeviceChange,
  cudaAvailable,
  language,
  onLanguageChange,
  chineseScript,
  onChineseScriptChange,
  vadFilter,
  onVadFilterChange,
  selectedCaptionLang,
  selectedCaptionSource,
  onSelectCaption,
  quickSubFormat,
  onQuickSubFormatChange,
  canRunWhisper,
  canOpenCaptionsInEditor,
  canQuickDownloadCaptions,
  isTranscribing,
  onStartWhisper,
  onOpenCaptionsInEditor,
  onQuickDownloadCaptions,
}: SubtitleOptionsProps) {
  const [trackFilter, setTrackFilter] = useState('');

  const manualTracks = youtubeInfo?.subtitles.manual || [];
  const autoTracks = youtubeInfo?.subtitles.auto || [];
  const totalTracks = manualTracks.length + autoTracks.length;

  const filterTracks = (tracks: CaptionTrackInfo[]) => {
    const q = trackFilter.trim().toLowerCase();
    if (!q) return tracks;
    return tracks.filter(
      (t) => t.name.toLowerCase().includes(q) || t.lang.toLowerCase().includes(q)
    );
  };

  const filteredManual = useMemo(() => filterTracks(manualTracks), [manualTracks, trackFilter]);
  const filteredAuto = useMemo(() => filterTracks(autoTracks), [autoTracks, trackFilter]);

  const effectiveMode: SubtitleSubMode = sourceTab === 'upload' ? 'whisper' : subMode;
  const effectiveIsGpu = device === 'cuda' || (device === 'auto' && cudaAvailable);
  const showWhisperHanziScript =
    language === 'auto' || language === 'zh' || language === 'yue';
  const showCaptionHanziScript =
    selectedCaptionLang === '' ||
    /^(zh|yue|cmn)/i.test(selectedCaptionLang.trim());

  return (
    <div className="space-y-4">
      {sourceTab === 'youtube' && (
        <div
          className="grid grid-cols-2 p-1 rounded-xl bg-slate-950/75 border border-slate-700/40 text-xs font-medium"
          role="tablist"
          aria-label="Subtitle source method"
        >
          <button
            type="button"
            role="tab"
            aria-selected={effectiveMode === 'whisper'}
            onClick={() => onSubModeChange('whisper')}
            className={`py-1.5 px-2.5 rounded-lg flex items-center justify-center gap-1.5 cursor-pointer transition-all ${
              effectiveMode === 'whisper'
                ? 'bg-slate-800/90 text-cyan-200 border border-cyan-400/30'
                : 'text-slate-400 hover:text-slate-200'
            }`}
          >
            <Microphone size={14} weight="bold" aria-hidden="true" />
            AI Whisper
          </button>

          <button
            type="button"
            role="tab"
            aria-selected={effectiveMode === 'captions'}
            onClick={() => onSubModeChange('captions')}
            className={`py-1.5 px-2.5 rounded-lg flex items-center justify-center gap-1.5 cursor-pointer transition-all ${
              effectiveMode === 'captions'
                ? 'bg-slate-800/90 text-cyan-200 border border-cyan-400/30'
                : 'text-slate-400 hover:text-slate-200'
            }`}
          >
            <ClosedCaptioning size={14} weight="bold" aria-hidden="true" />
            YouTube Captions {youtubeInfo ? `(${totalTracks})` : ''}
          </button>
        </div>
      )}

      {effectiveMode === 'whisper' ? (
        <div className="space-y-3.5">
          <div
            className={`grid grid-cols-1 gap-3 ${showWhisperHanziScript ? 'sm:grid-cols-2' : ''}`}
          >
            <div className="space-y-1.5">
              <label
                htmlFor="lang-select"
                className="flex items-center gap-1.5 text-xs font-medium text-slate-300"
              >
                <Translate size={14} weight="bold" className="text-cyan-400" aria-hidden="true" />
                Audio Language
              </label>
              <select
                id="lang-select"
                value={language}
                disabled={isTranscribing}
                onChange={(e) => onLanguageChange(e.target.value)}
                className="bento-input w-full px-2.5 py-2 rounded-xl text-xs cursor-pointer"
              >
                {LANGUAGES.map((l) => (
                  <option key={l.value} value={l.value}>
                    {l.label}
                  </option>
                ))}
              </select>
            </div>

            {showWhisperHanziScript && (
              <div className="space-y-1.5">
                <label htmlFor="zh-script-select" className="block text-xs font-medium text-slate-300">
                  Chinese Hanzi Script
                </label>
                <select
                  id="zh-script-select"
                  value={chineseScript}
                  disabled={isTranscribing}
                  onChange={(e) => onChineseScriptChange(e.target.value as ChineseScript)}
                  className="bento-input w-full px-2.5 py-2 rounded-xl text-xs cursor-pointer"
                >
                  <option value="simplified">Simplified (简体中文 • OpenCC)</option>
                  <option value="traditional">Traditional (繁體中文 • OpenCC)</option>
                  <option value="auto">Auto (Raw Whisper Output)</option>
                </select>
              </div>
            )}
          </div>

          <div className="space-y-1.5">
            <label
              htmlFor="model-select"
              className="flex items-center gap-1.5 text-xs font-medium text-slate-300"
            >
              <Sparkle size={14} weight="bold" className="text-cyan-400" aria-hidden="true" />
              {effectiveIsGpu ? 'Whisper Model (Local GPU)' : 'Whisper Model (Local CPU — int8)'}
            </label>
            <select
              id="model-select"
              value={model}
              disabled={isTranscribing}
              onChange={(e) => onModelChange(e.target.value as ModelSize)}
              className="bento-input w-full px-2.5 py-2 rounded-xl text-xs cursor-pointer"
            >
              <option value="small">
                {effectiveIsGpu
                  ? 'small — ~1.5 GB VRAM (Fastest draft)'
                  : 'small — int8 CPU (Recommended for CPU)'}
              </option>
              <option value="medium">
                {effectiveIsGpu
                  ? 'medium — ~1.8 GB VRAM int8_float16 (Balanced)'
                  : 'medium — int8 CPU (Balanced accuracy)'}
              </option>
              <option value="large-v3-turbo">
                {effectiveIsGpu
                  ? 'large-v3-turbo — ~1.0 GB VRAM int8_float16 (Recommended)'
                  : 'large-v3-turbo — int8 CPU (High accuracy, slower)'}
              </option>
              <option value="large-v3">
                {effectiveIsGpu
                  ? 'large-v3 — ~4.5 GB VRAM int8_float16 (Max accuracy)'
                  : 'large-v3 — int8 CPU (Max accuracy, slowest)'}
              </option>
            </select>
          </div>

          <div className="space-y-1.5">
            <span className="flex items-center gap-1.5 text-xs font-medium text-slate-300">
              <Cpu size={14} weight="bold" className="text-cyan-400" aria-hidden="true" />
              Compute Device
            </span>
            <div
              className="grid grid-cols-3 gap-1.5"
              role="radiogroup"
              aria-label="Whisper compute device"
            >
              {(
                [
                  { id: 'auto', label: cudaAvailable ? 'Auto (GPU)' : 'Auto (CPU)', disabled: false },
                  { id: 'cuda', label: 'GPU CUDA', disabled: !cudaAvailable },
                  { id: 'cpu', label: 'CPU (int8)', disabled: false },
                ] as const
              ).map((opt) => {
                const selected = device === opt.id;
                return (
                  <button
                    key={opt.id}
                    type="button"
                    role="radio"
                    aria-checked={selected}
                    disabled={isTranscribing || opt.disabled}
                    title={opt.disabled ? 'No NVIDIA CUDA GPU detected on this PC' : undefined}
                    onClick={() => onDeviceChange(opt.id)}
                    className={`py-1.5 px-2 rounded-xl border text-[11px] tech-mono font-semibold cursor-pointer transition-colors disabled:opacity-45 disabled:cursor-not-allowed ${
                      selected
                        ? 'bg-cyan-500/15 border-cyan-400/55 text-cyan-200'
                        : 'bento-subcard text-slate-400 hover:text-slate-200'
                    }`}
                  >
                    {opt.label}
                  </button>
                );
              })}
            </div>
          </div>

          <label className="flex items-center justify-between gap-2 text-xs cursor-pointer">
            <span className="text-slate-300">
              Silero VAD Silence Filter{' '}
              <span className="text-slate-400">(cleaner timing &amp; fewer loops)</span>
            </span>
            <input
              type="checkbox"
              checked={vadFilter}
              disabled={isTranscribing}
              onChange={(e) => onVadFilterChange(e.target.checked)}
              className="w-4 h-4 accent-cyan-500 cursor-pointer shrink-0"
            />
          </label>

          <button
            type="button"
            disabled={!canRunWhisper || isTranscribing}
            onClick={onStartWhisper}
            className="bento-primary-btn w-full py-3 px-4 rounded-xl text-xs sm:text-sm font-semibold flex items-center justify-center gap-2 cursor-pointer"
          >
            <Microphone size={17} weight="bold" aria-hidden="true" />
            {isTranscribing
              ? `${effectiveIsGpu ? 'GPU' : 'CPU'} Transcription Running...`
              : `Generate SRT from Audio on ${effectiveIsGpu ? 'GPU' : 'CPU'}`}
          </button>
        </div>
      ) : (
        <div className="space-y-3.5">
          {youtubeInfo && totalTracks === 0 ? (
            <div className="p-3 rounded-xl bg-amber-500/12 border border-amber-400/30 text-xs text-amber-200 space-y-2">
              <p>No YouTube captions are available for this video.</p>
              <button
                type="button"
                onClick={() => onSubModeChange('whisper')}
                className="px-3 py-1.5 rounded-lg bg-cyan-500/20 border border-cyan-400/40 text-cyan-200 font-medium cursor-pointer"
              >
                Switch to GPU Whisper Transcription
              </button>
            </div>
          ) : (
            <>
              {/* Track Picker: Auto-select works immediately even before inspect finishes */}
              {youtubeInfo ? (
                <div className="space-y-2">
                  <div className="bento-input rounded-xl flex items-center px-2.5">
                    <MagnifyingGlass
                      size={14}
                      className="text-slate-400 shrink-0"
                      aria-hidden="true"
                    />
                    <input
                      type="text"
                      value={trackFilter}
                      onChange={(e) => setTrackFilter(e.target.value)}
                      placeholder="Filter languages (e.g. English, Chinese, ja, zh)..."
                      className="bg-transparent w-full px-2 py-2 text-xs placeholder:text-slate-500 focus:outline-none"
                    />
                  </div>

                  <div className="max-h-44 overflow-y-auto rounded-xl bg-slate-950/65 border border-slate-700/45 divide-y divide-slate-800/70">
                    <div className="p-1.5">
                      <button
                        type="button"
                        onClick={() => onSelectCaption('', 'manual')}
                        className={`w-full px-2.5 py-1.5 rounded-lg text-left text-xs flex items-center justify-between gap-2 cursor-pointer transition-colors ${
                          selectedCaptionLang === ''
                            ? 'bg-cyan-500/20 border border-cyan-400/45 text-cyan-100'
                            : 'hover:bg-slate-800/70 text-slate-300'
                        }`}
                      >
                        <span>Auto-select best track</span>
                        <span className="text-[10px] text-slate-400 tech-mono">AUTO</span>
                      </button>
                    </div>

                    {filteredManual.length > 0 && (
                      <div className="p-1.5 space-y-1">
                        <div className="px-2 py-0.5 text-[10px] uppercase tracking-wider text-cyan-300/90 tech-mono font-semibold">
                          Official / Manual ({filteredManual.length})
                        </div>
                        {filteredManual.map((t) => {
                          const active =
                            selectedCaptionLang === t.lang && selectedCaptionSource === 'manual';
                          return (
                            <button
                              key={`manual-${t.lang}`}
                              type="button"
                              onClick={() => onSelectCaption(t.lang, 'manual')}
                              className={`w-full px-2.5 py-1.5 rounded-lg text-left text-xs flex items-center justify-between gap-2 cursor-pointer transition-colors ${
                                active
                                  ? 'bg-cyan-500/20 border border-cyan-400/45 text-cyan-100'
                                  : 'hover:bg-slate-800/70 text-slate-200'
                              }`}
                            >
                              <span className="truncate">
                                {t.name}{' '}
                                <span className="text-slate-400 tech-mono">({t.lang})</span>
                              </span>
                              {t.likely_pinyin && (
                                <span className="text-[10px] px-1.5 py-0.5 rounded bg-amber-500/20 text-amber-200 shrink-0">
                                  Likely Pinyin
                                </span>
                              )}
                            </button>
                          );
                        })}
                      </div>
                    )}

                    {filteredAuto.length > 0 && (
                      <div className="p-1.5 space-y-1">
                        <div className="px-2 py-0.5 text-[10px] uppercase tracking-wider text-slate-400 tech-mono font-semibold">
                          Auto-Generated ({filteredAuto.length})
                        </div>
                        {filteredAuto.map((t) => {
                          const active =
                            selectedCaptionLang === t.lang && selectedCaptionSource === 'auto';
                          return (
                            <button
                              key={`auto-${t.lang}`}
                              type="button"
                              onClick={() => onSelectCaption(t.lang, 'auto')}
                              className={`w-full px-2.5 py-1.5 rounded-lg text-left text-xs flex items-center justify-between gap-2 cursor-pointer transition-colors ${
                                active
                                  ? 'bg-cyan-500/20 border border-cyan-400/45 text-cyan-100'
                                  : 'hover:bg-slate-800/70 text-slate-300'
                              }`}
                            >
                              <span className="truncate">
                                {t.name}{' '}
                                <span className="text-slate-500 tech-mono">({t.lang})</span>
                              </span>
                              {t.likely_pinyin && (
                                <span className="text-[10px] px-1.5 py-0.5 rounded bg-amber-500/20 text-amber-200 shrink-0">
                                  Likely Pinyin
                                </span>
                              )}
                            </button>
                          );
                        })}
                      </div>
                    )}

                    {filteredManual.length === 0 && filteredAuto.length === 0 && (
                      <div className="p-3 text-center text-xs text-slate-400">
                        No subtitle tracks match &ldquo;{trackFilter}&rdquo;.
                      </div>
                    )}
                  </div>
                </div>
              ) : (
                <div className="p-3 rounded-xl bento-subcard text-xs text-slate-400">
                  Paste a YouTube link above to auto-select the best caption track immediately, or
                  wait for inspection to pick a specific Official/Auto language.
                </div>
              )}

              {/* Format & Chinese Script normalization */}
              <div className={`grid gap-3 ${showCaptionHanziScript ? 'grid-cols-2' : 'grid-cols-1'}`}>
                <div className="space-y-1.5">
                  <span className="block text-xs font-medium text-slate-300">
                    Quick Download Format
                  </span>
                  <div className="grid grid-cols-2 gap-1.5">
                    {(['srt', 'vtt'] as SubtitleFormat[]).map((fmt) => (
                      <button
                        key={fmt}
                        type="button"
                        onClick={() => onQuickSubFormatChange(fmt)}
                        className={`py-2 rounded-xl border text-xs tech-mono font-semibold uppercase cursor-pointer transition-colors ${
                          quickSubFormat === fmt
                            ? 'bg-cyan-500/15 border-cyan-400/55 text-cyan-200'
                            : 'bento-subcard text-slate-400 hover:text-slate-200'
                        }`}
                      >
                        .{fmt}
                      </button>
                    ))}
                  </div>
                </div>

                {showCaptionHanziScript && (
                  <div className="space-y-1.5">
                    <label htmlFor="cap-zh-script" className="block text-xs font-medium text-slate-300">
                      Chinese Script (OpenCC)
                    </label>
                    <select
                      id="cap-zh-script"
                      value={chineseScript}
                      onChange={(e) => onChineseScriptChange(e.target.value as ChineseScript)}
                      className="bento-input w-full px-2.5 py-2 rounded-xl text-xs cursor-pointer"
                    >
                      <option value="simplified">Simplified (简体)</option>
                      <option value="traditional">Traditional (繁體)</option>
                      <option value="auto">Original (No Convert)</option>
                    </select>
                  </div>
                )}
              </div>

              {/* Side-by-side CTAs: Open in Editor + Quick Download */}
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-2.5 pt-1">
                <button
                  type="button"
                  disabled={!canOpenCaptionsInEditor || isTranscribing}
                  onClick={onOpenCaptionsInEditor}
                  className="bento-primary-btn py-2.5 px-3 rounded-xl text-xs font-semibold flex items-center justify-center gap-1.5 cursor-pointer"
                >
                  <PencilSimpleLine size={15} weight="bold" aria-hidden="true" />
                  Open in Editor
                </button>

                <button
                  type="button"
                  disabled={!canQuickDownloadCaptions}
                  onClick={onQuickDownloadCaptions}
                  title={
                    !canQuickDownloadCaptions
                      ? 'Select a specific language track above to quick-download'
                      : undefined
                  }
                  className="py-2.5 px-3 rounded-xl bento-subcard hover:border-cyan-400/50 text-xs font-semibold text-cyan-200 flex items-center justify-center gap-1.5 cursor-pointer disabled:opacity-50 disabled:cursor-not-allowed transition-colors"
                >
                  <DownloadSimple size={15} weight="bold" aria-hidden="true" />
                  Download .{quickSubFormat.toUpperCase()}
                </button>
              </div>
            </>
          )}
        </div>
      )}
    </div>
  );
}
