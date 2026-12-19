import { DownloadSimple } from '@phosphor-icons/react';
import type { AudioBitrate, AudioFormat } from '../types/studio';
import { formatFileSize } from '../utils/media';

interface AudioOptionsProps {
  duration: number | null;
  audioFormat: AudioFormat;
  onAudioFormatChange: (fmt: AudioFormat) => void;
  audioBitrate: AudioBitrate;
  onAudioBitrateChange: (br: AudioBitrate) => void;
  canDownload: boolean;
  isLive: boolean;
  onStartDownload: () => void;
}

const BITRATES: { value: AudioBitrate; label: string; desc: string }[] = [
  { value: 'best', label: 'Best', desc: 'Source VBR' },
  { value: '320', label: '320k', desc: 'Studio' },
  { value: '192', label: '192k', desc: 'Balanced' },
  { value: '128', label: '128k', desc: 'Compact' },
];

export function AudioOptions({
  duration,
  audioFormat,
  onAudioFormatChange,
  audioBitrate,
  onAudioBitrateChange,
  canDownload,
  isLive,
  onStartDownload,
}: AudioOptionsProps) {
  let estOutputLabel = `Best Quality (${audioFormat.toUpperCase()})`;
  if (duration && duration > 0 && audioBitrate !== 'best') {
    const approxBytes = ((Number(audioBitrate) * 1000) / 8) * duration;
    estOutputLabel = `~${formatFileSize(approxBytes)} (${audioFormat.toUpperCase()})`;
  }

  return (
    <div className="space-y-4">
      <div className="space-y-1.5">
        <div className="flex items-center justify-between text-xs">
          <span className="font-medium text-slate-300">Audio Format</span>
          <span className="tech-mono text-slate-400">
            Est. Output: <strong className="text-cyan-300">{estOutputLabel}</strong>
          </span>
        </div>
        <div className="grid grid-cols-2 gap-2">
          {(['mp3', 'm4a'] as AudioFormat[]).map((fmt) => (
            <button
              key={fmt}
              type="button"
              onClick={() => onAudioFormatChange(fmt)}
              className={`py-2 px-3 rounded-xl border text-xs font-medium cursor-pointer transition-all ${
                audioFormat === fmt
                  ? 'bg-cyan-500/15 border-cyan-400/55 text-cyan-200'
                  : 'bento-subcard text-slate-400 hover:text-slate-200'
              }`}
            >
              <span className="uppercase tech-mono font-semibold">{fmt}</span>
              <span className="block text-[10px] text-slate-400 mt-0.5">
                {fmt === 'mp3' ? 'Universal MP3 audio' : 'AAC in M4A container'}
              </span>
            </button>
          ))}
        </div>
      </div>

      <div className="space-y-1.5">
        <span className="block text-xs font-medium text-slate-300">Bitrate</span>
        <div className="grid grid-cols-4 gap-2">
          {BITRATES.map((br) => (
            <button
              key={br.value}
              type="button"
              onClick={() => onAudioBitrateChange(br.value)}
              className={`py-2 px-2 rounded-xl border text-center cursor-pointer transition-all ${
                audioBitrate === br.value
                  ? 'bg-cyan-500/15 border-cyan-400/55 text-cyan-200'
                  : 'bento-subcard text-slate-400 hover:text-slate-200'
              }`}
            >
              <div className="text-xs tech-mono font-semibold">{br.label}</div>
              <div className="text-[10px] text-slate-400">{br.desc}</div>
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
          : `Extract Audio (${audioFormat.toUpperCase()} • ${
              audioBitrate === 'best' ? 'Best' : `${audioBitrate} kbps`
            })`}
      </button>
    </div>
  );
}
