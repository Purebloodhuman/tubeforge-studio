import { useMemo, useState } from 'react';
import {
  Check,
  Code,
  Copy,
  DownloadSimple,
  ListBullets,
  MagnifyingGlass,
  Plus,
  Trash,
} from '@phosphor-icons/react';
import type { SrtCue, TranscribeResult } from '../types/studio';
import {
  cuesToSrt,
  cuesToVtt,
  downloadTextFile,
  formatLanguageLabel,
  parseRawSrtToCues,
} from '../utils/media';

interface SrtEditorProps {
  cues: SrtCue[];
  onCuesChange: (nextCues: SrtCue[]) => void;
  resultMeta: TranscribeResult | null;
  isStreaming?: boolean;
}

export function SrtEditor({ cues, onCuesChange, resultMeta, isStreaming = false }: SrtEditorProps) {
  const [viewMode, setViewMode] = useState<'cues' | 'raw'>('cues');
  const effectiveViewMode: 'cues' | 'raw' = isStreaming ? 'cues' : viewMode;
  const [rawDraft, setRawDraft] = useState<string>('');
  const [rawDirty, setRawDirty] = useState(false);
  const [copied, setCopied] = useState(false);
  const [withBom, setWithBom] = useState(true);
  const [showFind, setShowFind] = useState(false);
  const [findText, setFindText] = useState('');
  const [replaceText, setReplaceText] = useState('');
  const [replaceNotice, setReplaceNotice] = useState<string | null>(null);

  const generatedSrt = useMemo(() => cuesToSrt(cues), [cues]);

  const switchToRaw = () => {
    setRawDraft(generatedSrt);
    setRawDirty(false);
    setViewMode('raw');
  };

  const switchToCues = () => {
    if (rawDirty) {
      const parsed = parseRawSrtToCues(rawDraft);
      if (parsed.length > 0) {
        onCuesChange(parsed);
      }
      setRawDirty(false);
    }
    setViewMode('cues');
  };

  const activeCues = useMemo(() => {
    if (effectiveViewMode === 'raw' && rawDirty) {
      const parsed = parseRawSrtToCues(rawDraft);
      return parsed.length > 0 ? parsed : cues;
    }
    return cues;
  }, [effectiveViewMode, rawDirty, rawDraft, cues]);

  const activeSrtText = effectiveViewMode === 'raw' ? rawDraft : generatedSrt;

  const updateCueField = (idx: number, field: 'start_tc' | 'end_tc' | 'text', value: string) => {
    const next = cues.map((cue, i) => (i === idx ? { ...cue, [field]: value } : cue));
    onCuesChange(next);
  };

  const deleteCue = (idx: number) => {
    const next = cues
      .filter((_, i) => i !== idx)
      .map((cue, i) => ({ ...cue, index: i + 1 }));
    onCuesChange(next);
  };

  const insertCueAfter = (idx: number) => {
    const prev = cues[idx];
    const newCue: SrtCue = {
      index: idx + 2,
      start: prev ? prev.end : 0,
      end: prev ? prev.end + 2 : 2,
      start_tc: prev ? prev.end_tc : '00:00:00,000',
      end_tc: prev ? prev.end_tc : '00:00:02,000',
      text: '',
    };
    const next = [
      ...cues.slice(0, idx + 1),
      newCue,
      ...cues.slice(idx + 1),
    ].map((c, i) => ({ ...c, index: i + 1 }));
    onCuesChange(next);
  };

  const handleReplaceAll = () => {
    if (!findText) return;
    let count = 0;
    const next = cues.map((cue) => {
      if (!cue.text.includes(findText)) return cue;
      const occurrences = cue.text.split(findText).length - 1;
      count += occurrences;
      return { ...cue, text: cue.text.split(findText).join(replaceText) };
    });
    if (count > 0) {
      onCuesChange(next);
      if (viewMode === 'raw') {
        setRawDraft(cuesToSrt(next));
        setRawDirty(false);
      }
      setReplaceNotice(`Replaced ${count} match${count === 1 ? '' : 'es'}.`);
    } else {
      setReplaceNotice('No matches found.');
    }
    setTimeout(() => setReplaceNotice(null), 2500);
  };

  const handleCopy = async () => {
    if (!activeSrtText) return;
    try {
      await navigator.clipboard.writeText(activeSrtText);
      setCopied(true);
      setTimeout(() => setCopied(false), 1800);
    } catch {
      // ignore clipboard errors
    }
  };

  const baseFilename = (resultMeta?.filename || 'subtitles.srt').replace(/\.(srt|vtt)$/i, '');

  const handleDownloadSrt = () => {
    if (!activeSrtText) return;
    downloadTextFile(activeSrtText, `${baseFilename}.srt`, 'application/x-subrip', withBom);
  };

  const handleDownloadVtt = () => {
    const vttText = cuesToVtt(activeCues);
    downloadTextFile(vttText, `${baseFilename}.vtt`, 'text/vtt', withBom);
  };

  if (cues.length === 0) {
    return (
      <section className="bento-glass rounded-2xl p-6 min-h-[520px] flex flex-col items-center justify-center text-center space-y-3">
        <div className="w-12 h-12 rounded-2xl bg-cyan-500/12 border border-cyan-400/25 flex items-center justify-center text-cyan-300">
          <ListBullets size={24} weight="duotone" aria-hidden="true" />
        </div>
        <div className="space-y-1.5 max-w-md">
          <h2 className="text-sm font-semibold text-slate-100">
            Interactive SRT / VTT Subtitle Studio
          </h2>
          <p className="text-xs text-slate-400 leading-relaxed">
            Paste a YouTube link on the left to download video/audio, fetch existing captions, or
            transcribe speech on your local RTX GPU. Chinese audio is normalized into crisp
            Simplified or Traditional Hanzi with word-aware timing.
          </p>
        </div>
        <div className="grid grid-cols-3 gap-2.5 pt-2 max-w-md w-full text-[11px]">
          <div className="p-2.5 rounded-xl bento-subcard">
            <div className="font-semibold text-cyan-300 tech-mono">VIDEO MUX</div>
            <div className="text-slate-400 mt-0.5">Up to 4K • MP4 / WebM</div>
          </div>
          <div className="p-2.5 rounded-xl bento-subcard">
            <div className="font-semibold text-cyan-300 tech-mono">AUDIO RIP</div>
            <div className="text-slate-400 mt-0.5">MP3 / M4A • up to 320k</div>
          </div>
          <div className="p-2.5 rounded-xl bento-subcard">
            <div className="font-semibold text-cyan-300 tech-mono">GPU WHISPER</div>
            <div className="text-slate-400 mt-0.5">SRT / VTT • OpenCC</div>
          </div>
        </div>
      </section>
    );
  }

  return (
    <section className="bento-glass rounded-2xl p-4 sm:p-5 flex flex-col space-y-3.5 min-h-[540px]">
      {isStreaming && !resultMeta && (
        <div className="flex flex-wrap items-center justify-between gap-2 text-xs pb-3 border-b border-cyan-500/25">
          <div className="flex items-center gap-2 min-w-0">
            <span className="inline-flex items-center gap-1.5 px-2 py-0.5 rounded-full bg-cyan-500/15 border border-cyan-400/35 text-[11px] font-semibold text-cyan-300 tech-mono">
              <span className="w-2 h-2 rounded-full bg-cyan-400 animate-pulse" />
              STREAMING LIVE • {cues.length} {cues.length === 1 ? 'cue' : 'cues'}
            </span>
            <span className="text-slate-400 truncate">
              Cues appear in real time — final timing polishes on completion
            </span>
          </div>
        </div>
      )}

      {resultMeta && (
        <div className="flex flex-wrap items-center justify-between gap-2 text-xs pb-3 border-b border-slate-700/50">
          <div className="min-w-0">
            <h2 className="text-sm font-semibold text-slate-100 truncate">{resultMeta.title}</h2>
            <div className="flex flex-wrap items-center gap-2 text-slate-400 mt-0.5">
              <span className="text-cyan-300 font-medium">
                {formatLanguageLabel(resultMeta.detected_language)}
              </span>
              <span>•</span>
              <span className="tech-mono">{cues.length} cues</span>
              <span>•</span>
              <span className="tech-mono">{resultMeta.elapsed_seconds}s</span>
              {resultMeta.device && (
                <>
                  <span>•</span>
                  <span className="tech-mono uppercase">{resultMeta.device}</span>
                </>
              )}
            </div>
          </div>

          <label className="inline-flex items-center gap-1.5 text-slate-400 cursor-pointer shrink-0">
            <input
              type="checkbox"
              checked={withBom}
              onChange={(e) => setWithBom(e.target.checked)}
              className="w-3.5 h-3.5 accent-cyan-500 cursor-pointer"
            />
            <span>UTF-8 BOM (Windows players)</span>
          </label>
        </div>
      )}

      {/* Editor Toolbar */}
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex items-center gap-2">
          <div
            className="inline-flex p-0.5 rounded-xl bg-slate-950/75 border border-slate-700/45 text-xs font-medium"
            role="tablist"
          >
            <button
              type="button"
              role="tab"
              aria-selected={effectiveViewMode === 'cues'}
              onClick={switchToCues}
              className={`px-3 py-1.5 rounded-lg inline-flex items-center gap-1.5 cursor-pointer transition-colors ${
                effectiveViewMode === 'cues'
                  ? 'bg-slate-800/90 text-slate-100 border border-cyan-400/25'
                  : 'text-slate-400 hover:text-slate-200'
              }`}
            >
              <ListBullets size={14} weight="bold" aria-hidden="true" />
              Cue Editor ({cues.length})
            </button>
            <button
              type="button"
              role="tab"
              aria-selected={effectiveViewMode === 'raw'}
              disabled={isStreaming}
              onClick={switchToRaw}
              className={`px-3 py-1.5 rounded-lg inline-flex items-center gap-1.5 cursor-pointer transition-colors disabled:opacity-45 disabled:cursor-not-allowed ${
                effectiveViewMode === 'raw'
                  ? 'bg-slate-800/90 text-slate-100 border border-cyan-400/25'
                  : 'text-slate-400 hover:text-slate-200'
              }`}
            >
              <Code size={14} weight="bold" aria-hidden="true" />
              Raw .srt
            </button>
          </div>

          <button
            type="button"
            onClick={() => setShowFind((v) => !v)}
            className={`px-2.5 py-1.5 rounded-xl text-xs font-medium inline-flex items-center gap-1.5 cursor-pointer border transition-colors ${
              showFind
                ? 'bg-cyan-500/15 border-cyan-400/40 text-cyan-200'
                : 'bento-subcard text-slate-300 hover:text-slate-100'
            }`}
          >
            <MagnifyingGlass size={14} weight="bold" aria-hidden="true" />
            Find &amp; Replace
          </button>
        </div>

        <div className="flex flex-wrap items-center gap-2 text-xs">
          <button
            type="button"
            onClick={handleCopy}
            className="px-2.5 py-1.5 rounded-xl bento-subcard hover:border-cyan-400/40 text-slate-200 font-medium inline-flex items-center gap-1.5 cursor-pointer transition-colors"
          >
            {copied ? (
              <>
                <Check size={14} weight="bold" className="text-emerald-400" aria-hidden="true" />
                Copied
              </>
            ) : (
              <>
                <Copy size={14} weight="bold" aria-hidden="true" />
                Copy
              </>
            )}
          </button>

          <button
            type="button"
            onClick={handleDownloadVtt}
            className="px-2.5 py-1.5 rounded-xl bento-subcard hover:border-cyan-400/45 text-cyan-200 font-medium inline-flex items-center gap-1.5 cursor-pointer transition-colors"
          >
            <DownloadSimple size={14} weight="bold" aria-hidden="true" />
            .vtt
          </button>

          <button
            type="button"
            onClick={handleDownloadSrt}
            className="bento-primary-btn px-3.5 py-1.5 rounded-xl font-semibold inline-flex items-center gap-1.5 cursor-pointer"
          >
            <DownloadSimple size={15} weight="bold" aria-hidden="true" />
            Download .srt
          </button>
        </div>
      </div>

      {/* Find & Replace Drawer */}
      {showFind && (
        <div className="p-3 rounded-xl bento-subcard flex flex-wrap items-center gap-2 text-xs">
          <input
            type="text"
            value={findText}
            onChange={(e) => setFindText(e.target.value)}
            placeholder="Find text (e.g. a name)..."
            className="bento-input flex-1 min-w-[140px] px-2.5 py-1.5 rounded-lg text-xs"
          />
          <input
            type="text"
            value={replaceText}
            onChange={(e) => setReplaceText(e.target.value)}
            placeholder="Replace with..."
            className="bento-input flex-1 min-w-[140px] px-2.5 py-1.5 rounded-lg text-xs"
          />
          <button
            type="button"
            onClick={handleReplaceAll}
            disabled={!findText}
            className="px-3 py-1.5 rounded-lg bg-cyan-500/20 hover:bg-cyan-500/30 border border-cyan-400/35 text-cyan-200 font-medium cursor-pointer disabled:opacity-50"
          >
            Replace All
          </button>
          {replaceNotice && <span className="text-emerald-300">{replaceNotice}</span>}
        </div>
      )}

      {/* Main Editor Body */}
      {effectiveViewMode === 'cues' ? (
        <div className="space-y-2.5 max-h-[640px] overflow-y-auto pr-1">
          {cues.map((cue, idx) => (
            <div
              key={`${cue.index}-${idx}`}
              className="p-3 rounded-xl bento-subcard hover:border-cyan-400/30 transition-colors space-y-2"
            >
              <div className="flex flex-wrap items-center justify-between gap-2 text-xs">
                <div className="flex flex-wrap items-center gap-2 tech-mono">
                  <span className="px-2 py-0.5 rounded-md bg-cyan-500/15 border border-cyan-400/30 text-cyan-300 font-semibold">
                    #{idx + 1}
                  </span>
                  <input
                    type="text"
                    value={cue.start_tc}
                    aria-label={`Cue ${idx + 1} start timestamp`}
                    onChange={(e) => updateCueField(idx, 'start_tc', e.target.value)}
                    className="bento-input w-[112px] px-2 py-0.5 rounded-md text-xs text-slate-200"
                  />
                  <span className="text-slate-500">→</span>
                  <input
                    type="text"
                    value={cue.end_tc}
                    aria-label={`Cue ${idx + 1} end timestamp`}
                    onChange={(e) => updateCueField(idx, 'end_tc', e.target.value)}
                    className="bento-input w-[112px] px-2 py-0.5 rounded-md text-xs text-slate-200"
                  />
                </div>

                <div className="flex items-center gap-1.5">
                  <span className="tech-mono text-slate-400 mr-1">{cue.text.length} chars</span>
                  <button
                    type="button"
                    onClick={() => insertCueAfter(idx)}
                    title="Insert cue below"
                    aria-label={`Insert cue after ${idx + 1}`}
                    className="p-1 rounded-md hover:bg-slate-700/60 text-slate-400 hover:text-cyan-300 cursor-pointer"
                  >
                    <Plus size={14} weight="bold" aria-hidden="true" />
                  </button>
                  <button
                    type="button"
                    onClick={() => deleteCue(idx)}
                    title="Delete cue"
                    aria-label={`Delete cue ${idx + 1}`}
                    className="p-1 rounded-md hover:bg-red-500/20 text-slate-400 hover:text-red-300 cursor-pointer"
                  >
                    <Trash size={14} weight="bold" aria-hidden="true" />
                  </button>
                </div>
              </div>

              <textarea
                rows={cue.text.includes('\n') ? 2 : 1}
                value={cue.text}
                aria-label={`Cue ${idx + 1} subtitle text`}
                onChange={(e) => updateCueField(idx, 'text', e.target.value)}
                className="bento-input w-full px-3 py-2 rounded-lg text-sm leading-relaxed text-slate-100 resize-y"
              />
            </div>
          ))}
        </div>
      ) : (
        <textarea
          value={rawDraft}
          onChange={(e) => {
            setRawDraft(e.target.value);
            setRawDirty(true);
          }}
          rows={24}
          spellCheck={false}
          aria-label="Raw SRT content"
          className="bento-input w-full flex-1 p-3.5 rounded-xl text-xs sm:text-sm tech-mono leading-relaxed text-slate-100 resize-y"
        />
      )}
    </section>
  );
}
