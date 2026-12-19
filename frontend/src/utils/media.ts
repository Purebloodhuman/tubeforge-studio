import type { SrtCue } from '../types/studio';

export function formatDuration(seconds: number | null | undefined): string {
  if (!seconds || seconds <= 0 || Number.isNaN(seconds)) return '--:--';
  const total = Math.floor(seconds);
  const h = Math.floor(total / 3600);
  const m = Math.floor((total % 3600) / 60);
  const s = total % 60;
  if (h > 0) {
    return `${h}:${String(m).padStart(2, '0')}:${String(s).padStart(2, '0')}`;
  }
  return `${String(m).padStart(2, '0')}:${String(s).padStart(2, '0')}`;
}

export function formatFileSize(bytes: number | null | undefined): string {
  if (bytes === null || bytes === undefined || bytes <= 0 || Number.isNaN(bytes)) return '—';
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  if (bytes < 1024 * 1024 * 1024) return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
  return `${(bytes / (1024 * 1024 * 1024)).toFixed(2)} GB`;
}

export function formatViews(views: number | null | undefined): string | null {
  if (views === null || views === undefined || views < 0) return null;
  if (views >= 1_000_000_000) return `${(views / 1_000_000_000).toFixed(1)}B views`;
  if (views >= 1_000_000) return `${(views / 1_000_000).toFixed(1)}M views`;
  if (views >= 1_000) return `${(views / 1_000).toFixed(1)}K views`;
  return `${views} views`;
}

export function cuesToSrt(cues: SrtCue[]): string {
  const valid = cues.filter((c) => c.text.trim().length > 0);
  return (
    valid
      .map((c, idx) => `${idx + 1}\n${c.start_tc.trim()} --> ${c.end_tc.trim()}\n${c.text.trim()}`)
      .join('\n\n') + (valid.length ? '\n' : '')
  );
}

export function cuesToVtt(cues: SrtCue[]): string {
  const valid = cues.filter((c) => c.text.trim().length > 0);
  if (!valid.length) return 'WEBVTT\n\n';
  const body = valid
    .map((c) => {
      const start = c.start_tc.trim().replace(',', '.');
      const end = c.end_tc.trim().replace(',', '.');
      return `${start} --> ${end}\n${c.text.trim()}`;
    })
    .join('\n\n');
  return `WEBVTT\n\n${body}\n`;
}

const TC_RE = /(\d{2}:\d{2}:\d{2}[,.]\d{3})\s*-->\s*(\d{2}:\d{2}:\d{2}[,.]\d{3})/;

function tcToSeconds(tc: string): number {
  const [hms, msStr] = tc.replace(',', '.').split('.');
  const [h, m, s] = hms.split(':').map(Number);
  return h * 3600 + m * 60 + s + Number(`0.${msStr || '0'}`);
}

export function parseRawSrtToCues(raw: string): SrtCue[] {
  const blocks = raw.replace(/\r\n/g, '\n').split(/\n\s*\n/);
  const cues: SrtCue[] = [];
  for (const block of blocks) {
    const lines = block
      .split('\n')
      .map((l) => l.trim())
      .filter(Boolean);
    if (!lines.length) continue;
    const tcIdx = lines.findIndex((l) => TC_RE.test(l));
    if (tcIdx === -1) continue;
    const match = lines[tcIdx].match(TC_RE);
    if (!match) continue;
    const startTc = match[1].replace('.', ',');
    const endTc = match[2].replace('.', ',');
    const text = lines.slice(tcIdx + 1).join('\n').trim();
    if (!text) continue;
    cues.push({
      index: cues.length + 1,
      start: tcToSeconds(startTc),
      end: tcToSeconds(endTc),
      start_tc: startTc,
      end_tc: endTc,
      text,
    });
  }
  return cues;
}

export function downloadTextFile(
  content: string,
  filename: string,
  mimeType: string,
  withBom: boolean
): void {
  const payload = withBom ? `\uFEFF${content}` : content;
  const blob = new Blob([payload], { type: `${mimeType};charset=utf-8` });
  const url = URL.createObjectURL(blob);
  const a = document.createElement('a');
  a.href = url;
  a.download = filename;
  document.body.appendChild(a);
  a.click();
  document.body.removeChild(a);
  URL.revokeObjectURL(url);
}

export function triggerBrowserDownload(url: string): void {
  const a = document.createElement('a');
  a.href = url;
  a.rel = 'noopener';
  document.body.appendChild(a);
  a.click();
  document.body.removeChild(a);
}

export function isLikelyYouTubeUrl(value: string): boolean {
  const v = value.trim();
  return /^(https?:\/\/)?(www\.|m\.|music\.)?(youtube\.com\/(watch\?v=|shorts\/|live\/|embed\/|v\/)|youtu\.be\/)/i.test(
    v
  );
}

const LANGUAGE_LABELS: Record<string, string> = {
  zh: 'Chinese (中文)',
  'zh-cn': 'Chinese Simplified',
  'zh-hans': 'Chinese Simplified',
  'zh-tw': 'Chinese Traditional',
  'zh-hant': 'Chinese Traditional',
  yue: 'Cantonese (粤语)',
  en: 'English',
  ja: 'Japanese (日本語)',
  ko: 'Korean (한국어)',
  es: 'Spanish',
  fr: 'French',
  de: 'German',
  ru: 'Russian',
  pt: 'Portuguese',
  vi: 'Vietnamese',
  th: 'Thai',
  id: 'Indonesian',
  ms: 'Malay',
};

export function formatLanguageLabel(code: string | undefined): string {
  if (!code) return 'Auto';
  const low = code.toLowerCase();
  return LANGUAGE_LABELS[low] || code.toUpperCase();
}
