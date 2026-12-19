import { CheckCircle, DownloadSimple, Prohibit, WarningCircle, X } from '@phosphor-icons/react';
import type { DownloadStatusEvent } from '../types/studio';

export interface ActiveDownloadItem {
  jobId: string;
  label: string;
  event: DownloadStatusEvent;
  savedToBrowser: boolean;
}

interface DownloadProgressTrayProps {
  downloads: ActiveDownloadItem[];
  onAbort: (jobId: string) => void;
  onDismiss: (jobId: string) => void;
}

const SEGMENTS = Array.from({ length: 24 }, (_, idx) => idx);

export function DownloadProgressTray({
  downloads,
  onAbort,
  onDismiss,
}: DownloadProgressTrayProps) {
  if (downloads.length === 0) return null;

  return (
    <section className="bento-glass rounded-2xl p-4 space-y-3" aria-label="Media downloads">
      <div className="flex items-center justify-between text-xs">
        <span className="font-semibold text-slate-200 flex items-center gap-1.5">
          <DownloadSimple size={15} weight="bold" className="text-cyan-400" aria-hidden="true" />
          Media Downloads ({downloads.length})
        </span>
        <span className="text-[11px] text-slate-400 tech-mono">AUTO-CLEANUP ON TRANSFER</span>
      </div>

      <div className="space-y-3">
        {downloads.map(({ jobId, label, event, savedToBrowser }) => {
          const isMerging = event.status === 'merging';
          const isRunning =
            event.status === 'queued' ||
            event.status === 'preparing' ||
            event.status === 'downloading' ||
            isMerging;
          const isReady = event.status === 'ready';
          const isError = event.status === 'error';
          const isCancelled = event.status === 'cancelled';

          const litCount = Math.round((Math.max(0, Math.min(100, event.percent)) / 100) * 24);

          return (
            <div key={jobId} className="p-3 rounded-xl bento-subcard space-y-2">
              <div className="flex items-center justify-between gap-2 text-xs">
                <div className="flex items-center gap-2 min-w-0">
                  {isReady ? (
                    <CheckCircle size={15} weight="fill" className="text-emerald-400 shrink-0" />
                  ) : isError ? (
                    <WarningCircle size={15} weight="fill" className="text-red-400 shrink-0" />
                  ) : isCancelled ? (
                    <Prohibit size={15} weight="bold" className="text-red-400 shrink-0" />
                  ) : isMerging ? (
                    <span className="w-2 h-2 rounded-full bg-amber-400 shadow-[0_0_8px_#fbbf24] animate-pulse shrink-0" />
                  ) : (
                    <span className="w-2 h-2 rounded-full bg-cyan-400 shadow-[0_0_8px_#22d3ee] animate-pulse shrink-0" />
                  )}
                  <span className="font-medium text-slate-100 truncate" title={event.filename || label}>
                    {event.filename || label}
                  </span>
                </div>

                <div className="flex items-center gap-2 shrink-0">
                  <span
                    className={`tech-mono font-semibold ${
                      isMerging
                        ? 'text-amber-300'
                        : isReady
                          ? 'text-emerald-300'
                          : isError || isCancelled
                            ? 'text-red-300'
                            : 'text-cyan-300'
                    }`}
                  >
                    {Math.round(event.percent)}%
                  </span>
                  {isRunning ? (
                    <button
                      type="button"
                      onClick={() => onAbort(jobId)}
                      className="px-2 py-0.5 rounded-md bg-red-500/15 hover:bg-red-500/25 border border-red-400/35 text-red-200 text-[11px] tech-mono font-semibold cursor-pointer"
                    >
                      ABORT
                    </button>
                  ) : (
                    <button
                      type="button"
                      onClick={() => onDismiss(jobId)}
                      aria-label="Dismiss download item"
                      className="p-0.5 rounded text-slate-400 hover:text-slate-100 cursor-pointer"
                    >
                      <X size={14} weight="bold" />
                    </button>
                  )}
                </div>
              </div>

              {/* 24-Segment LED Progress Meter (cyan download -> amber FFmpeg merge -> emerald ready -> red error/cancel) */}
              <div
                className="led-meter"
                role="progressbar"
                aria-valuenow={Math.round(event.percent)}
                aria-valuemin={0}
                aria-valuemax={100}
                aria-label={`Download progress for ${label}`}
              >
                {SEGMENTS.map((idx) => {
                  const isLit = idx < litCount || (isReady && idx < 24);
                  let cls = 'led-seg';
                  if (isLit) {
                    if (isError || isCancelled) cls += ' led-seg-error';
                    else if (isMerging) cls += ' led-seg-warn';
                    else if (isReady) cls += ' led-seg-complete';
                    else cls += ' led-seg-active';
                  }
                  return <span key={idx} className={cls} />;
                })}
              </div>

              <div className="flex flex-wrap items-center justify-between gap-2 text-[11px] tech-mono text-slate-400">
                <span className="truncate max-w-[240px]">
                  {isError
                    ? event.error || 'Download failed.'
                    : isReady && savedToBrowser
                      ? 'Saved to browser Downloads (temp purged)'
                      : event.stage || 'Preparing...'}
                </span>
                <div className="flex items-center gap-3 shrink-0">
                  <span>SPD {event.speed || '—'}</span>
                  <span>ETA {event.eta || '—'}</span>
                </div>
              </div>
            </div>
          );
        })}
      </div>
    </section>
  );
}
