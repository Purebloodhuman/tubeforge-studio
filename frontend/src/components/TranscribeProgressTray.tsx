import { CheckCircle, Prohibit, SpinnerGap, Warning, WarningCircle } from '@phosphor-icons/react';
import type { TranscribeProgressState } from '../types/studio';
import { formatLanguageLabel } from '../utils/media';

interface TranscribeProgressTrayProps {
  progress: TranscribeProgressState;
  pinyinWarning?: string | null;
  onCancel: () => void;
  onSwitchToAudioGpu?: () => void;
}

export function TranscribeProgressTray({
  progress,
  pinyinWarning,
  onCancel,
  onSwitchToAudioGpu,
}: TranscribeProgressTrayProps) {
  if (progress.status === 'idle') return null;

  const isRunning = progress.status === 'running';
  const isDone = progress.status === 'completed';
  const isError = progress.status === 'error';
  const isCancelled = progress.status === 'cancelled';

  return (
    <section className="bento-glass rounded-2xl p-4 space-y-3" aria-live="polite">
      <div className="flex items-center justify-between gap-2 text-xs">
        <div className="flex items-center gap-2 min-w-0">
          {isRunning && <SpinnerGap size={16} className="animate-spin text-cyan-400 shrink-0" />}
          {isDone && <CheckCircle size={16} weight="fill" className="text-emerald-400 shrink-0" />}
          {isError && <WarningCircle size={16} weight="fill" className="text-red-400 shrink-0" />}
          {isCancelled && <Prohibit size={16} weight="bold" className="text-amber-400 shrink-0" />}
          <span className="font-semibold text-slate-100 truncate">
            {isRunning
              ? 'GPU Subtitle Pipeline'
              : isDone
                ? 'Subtitles Ready'
                : isCancelled
                  ? 'Transcription Cancelled'
                  : 'Transcription Error'}
          </span>
        </div>

        <div className="flex items-center gap-2 shrink-0">
          {progress.detectedLanguage && (
            <span className="px-2 py-0.5 rounded-md bg-cyan-500/15 border border-cyan-400/30 text-cyan-200 tech-mono text-[11px]">
              {formatLanguageLabel(progress.detectedLanguage)}
              {progress.languageProbability !== undefined
                ? ` • ${Math.round(progress.languageProbability * 100)}%`
                : ''}
            </span>
          )}
          <span className="tech-mono text-cyan-300 font-semibold">
            {Math.round(progress.percent)}%
          </span>
          {isRunning && (
            <button
              type="button"
              onClick={onCancel}
              className="px-2.5 py-0.5 rounded-md bg-red-500/15 hover:bg-red-500/25 border border-red-400/35 text-red-200 text-[11px] font-medium cursor-pointer"
            >
              Cancel
            </button>
          )}
        </div>
      </div>

      {/* Smooth Progress Bar */}
      <div className="w-full h-2 rounded-full bg-slate-900/90 border border-slate-700/40 overflow-hidden">
        <div
          className={`h-full rounded-full transition-all duration-300 ${
            isError
              ? 'bg-red-500'
              : isCancelled
                ? 'bg-amber-400'
                : isDone
                  ? 'bg-gradient-to-r from-emerald-400 to-cyan-400'
                  : 'bg-gradient-to-r from-cyan-400 to-blue-500'
          }`}
          style={{ width: `${Math.max(2, Math.min(100, progress.percent))}%` }}
        />
      </div>

      <p className={`text-xs break-words ${isError ? 'text-red-200' : 'text-slate-300'}`}>
        {progress.message}
      </p>

      {pinyinWarning && (
        <div className="p-3 rounded-xl bg-amber-500/12 border border-amber-400/35 text-xs text-amber-200 space-y-2">
          <div className="flex items-start gap-2">
            <Warning size={16} weight="fill" className="text-amber-400 shrink-0 mt-0.5" />
            <span>{pinyinWarning}</span>
          </div>
          {onSwitchToAudioGpu && (
            <button
              type="button"
              onClick={onSwitchToAudioGpu}
              className="px-3 py-1.5 rounded-lg bg-cyan-500/20 hover:bg-cyan-500/30 border border-cyan-400/45 text-cyan-100 font-medium cursor-pointer"
            >
              Switch to GPU Whisper Transcription
            </button>
          )}
        </div>
      )}
    </section>
  );
}
