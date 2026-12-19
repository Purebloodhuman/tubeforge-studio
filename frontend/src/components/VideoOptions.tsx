import { DownloadSimple } from '@phosphor-icons/react';
import type { VideoFormat, VideoQualityOption } from '../types/studio';
import { formatFileSize } from '../utils/media';

interface VideoOptionsProps {
  hasInspected: boolean;
  qualities: VideoQualityOption[];
  selectedQuality: number | null;
  onQualityChange: (height: number | null) => void;
  videoFormat: VideoFormat;
  onVideoFormatChange: (fmt: VideoFormat) => void;
  canDownload: boolean;
  isLive: boolean;
  onStartDownload: () => void;
}

export function VideoOptions({
  hasInspected,
  qualities,
  selectedQuality,
  onQualityChange,
  videoFormat,
  onVideoFormatChange,
  canDownload,
  isLive,
  onStartDownload,
}: VideoOptionsProps) {
  const activeOption =
    selectedQuality !== null ? qualities.find((q) => q.height === selectedQuality) : undefined;
  const estBytes = activeOption
    ? videoFormat === 'webm'
      ? activeOption.approx_size_webm
      : activeOption.approx_size_mp4
    : null;

  const estLabel = estBytes
    ? `~${formatFileSize(estBytes)} (${videoFormat.toUpperCase()})`
    : qualities.length === 0
      ? `Best Available (${videoFormat.toUpperCase()})`
      : videoFormat.toUpperCase();

  return (
    <div className="space-y-4">
      <div className="space-y-2">
        <div className="flex items-center justify-between text-xs">
          <span className="font-medium text-slate-300">Resolution</span>
          <span className="tech-mono text-slate-400">
            Est. Output: <strong className="text-cyan-300">{estLabel}</strong>
          </span>
        </div>

        {qualities.length > 0 ? (
          <div className="grid grid-cols-2 sm:grid-cols-3 gap-2">
            {qualities.map((opt) => {
              const isSelected = opt.height === activeOption?.height;
              const size = videoFormat === 'webm' ? opt.approx_size_webm : opt.approx_size_mp4;
              return (
                <button
                  key={opt.height}
                  type="button"
                  onClick={() => onQualityChange(opt.height)}
                  className={`p-2.5 rounded-xl border text-left cursor-pointer transition-all ${
                    isSelected
                      ? 'bg-cyan-500/15 border-cyan-400/55 shadow-[0_0_16px_rgba(6,182,212,0.14)]'
                      : 'bento-subcard hover:border-slate-500/50'
                  }`}
                >
                  <div className="flex items-center justify-between gap-1">
                    <span className="text-xs font-semibold text-slate-100 tech-mono">
                      {opt.label}
                    </span>
                    <span className="text-[10px] px-1.5 py-0.5 rounded bg-slate-900/80 text-cyan-300 tech-mono font-medium">
                      {opt.tag}
                    </span>
                  </div>
                  <div className="mt-1 flex items-center justify-between text-[10px] text-slate-400 tech-mono">
                    <span>{opt.fps ? `${opt.fps}fps` : 'Auto fps'}</span>
                    <span>{size ? formatFileSize(size) : 'Auto'}</span>
                  </div>
                </button>
              );
            })}
          </div>
        ) : (
          <button
            type="button"
            onClick={() => onQualityChange(null)}
            className="w-full p-2.5 rounded-xl border bg-cyan-500/15 border-cyan-400/55 flex items-center justify-between text-left cursor-pointer"
          >
            <div className="flex items-center gap-2">
              <span className="text-xs font-semibold text-slate-100">Best Available</span>
              <span className="text-[10px] px-1.5 py-0.5 rounded bg-slate-900/80 text-cyan-300 tech-mono font-medium">
                AUTO
              </span>
            </div>
            <span className="text-[11px] text-slate-400 tech-mono">
              {hasInspected ? 'Adaptive stream' : 'Inspect for exact tiers'}
            </span>
          </button>
        )}
      </div>

      {/* Container Selector */}
      <div className="space-y-1.5">
        <span className="block text-xs font-medium text-slate-300">Container Format</span>
        <div className="grid grid-cols-2 gap-2">
          {(['mp4', 'webm'] as VideoFormat[]).map((fmt) => (
            <button
              key={fmt}
              type="button"
              onClick={() => onVideoFormatChange(fmt)}
              className={`py-2 px-3 rounded-xl border text-xs font-medium cursor-pointer transition-all ${
                videoFormat === fmt
                  ? 'bg-cyan-500/15 border-cyan-400/55 text-cyan-200'
                  : 'bento-subcard text-slate-400 hover:text-slate-200'
              }`}
            >
              <span className="uppercase tech-mono font-semibold">{fmt}</span>
              <span className="block text-[10px] text-slate-400 mt-0.5">
                {fmt === 'mp4' ? 'H.264 / Universal playback' : 'VP9 / AV1 native YouTube'}
              </span>
            </button>
          ))}
        </div>
      </div>

      <button
        type="button"
        disabled={!canDownload || isLive}
        onClick={onStartDownload}
        className="bento-primary-btn w-full py-3 px-4 rounded-xl text-xs sm:text-sm font-semibold flex items-center justify-center gap-2 cursor-pointer"
      >
        <DownloadSimple size={17} weight="bold" aria-hidden="true" />
        {isLive
          ? 'Active livestreams cannot be downloaded'
          : `Download ${activeOption ? activeOption.label : 'Best'} (${videoFormat.toUpperCase()})`}
      </button>
    </div>
  );
}
