import { useCallback, useEffect, useRef, useState } from 'react';
import {
  cancelDownloadJob,
  cancelTranscriptionJob,
  fetchHealth,
  getDownloadFileUrl,
  inspectYouTubeUrl,
  pickLocalMediaFile,
  startDownloadJob,
  startLocalPathTranscription,
  startUploadTranscription,
  startYouTubeTranscription,
  subscribeToDownload,
  subscribeToTranscription,
} from './api/client';
import { ActionPanel } from './components/ActionPanel';
import { AudioOptions } from './components/AudioOptions';
import {
  DownloadProgressTray,
  type ActiveDownloadItem,
} from './components/DownloadProgressTray';
import { Header } from './components/Header';
import { SourceInput } from './components/SourceInput';
import { SrtEditor } from './components/SrtEditor';
import { SubtitleOptions } from './components/SubtitleOptions';
import { TranscribeProgressTray } from './components/TranscribeProgressTray';
import { VideoOptions } from './components/VideoOptions';
import type {
  ActionTab,
  AudioBitrate,
  AudioFormat,
  ChineseScript,
  ComputeDevice,
  HealthInfo,
  LocalFileInfo,
  ModelSize,
  SourceTab,
  SrtCue,
  SubtitleFormat,
  SubtitleSource,
  SubtitleSubMode,
  TranscribeProgressState,
  TranscribeResult,
  VideoFormat,
  YouTubeInfo,
} from './types/studio';
import { isLikelyYouTubeUrl, triggerBrowserDownload } from './utils/media';

const INITIAL_TRANSCRIBE_PROGRESS: TranscribeProgressState = {
  status: 'idle',
  stage: '',
  percent: 0,
  message: '',
};

export default function App() {
  const [health, setHealth] = useState<HealthInfo | null>(null);

  // Shared Source & YouTube Inspection State
  const [sourceTab, setSourceTab] = useState<SourceTab>('youtube');
  const [actionTab, setActionTab] = useState<ActionTab>('video');
  const [youtubeUrl, setYoutubeUrl] = useState('');
  const [youtubeInfo, setYoutubeInfo] = useState<YouTubeInfo | null>(null);
  const [inspecting, setInspecting] = useState(false);
  const [inspectError, setInspectError] = useState<string | null>(null);
  const [localFile, setLocalFile] = useState<LocalFileInfo | null>(null);
  const [pickingLocal, setPickingLocal] = useState(false);
  const [pickError, setPickError] = useState<string | null>(null);
  const [uploadedFile, setUploadedFile] = useState<File | null>(null);

  // Video & Audio Download Settings
  const [selectedQuality, setSelectedQuality] = useState<number | null>(null);
  const [videoFormat, setVideoFormat] = useState<VideoFormat>('mp4');
  const [audioFormat, setAudioFormat] = useState<AudioFormat>('mp3');
  const [audioBitrate, setAudioBitrate] = useState<AudioBitrate>('192');

  // Subtitle / Whisper Settings
  const [subtitleSubMode, setSubtitleSubMode] = useState<SubtitleSubMode>('whisper');
  const [model, setModel] = useState<ModelSize>('large-v3-turbo');
  const [device, setDevice] = useState<ComputeDevice>('auto');
  const [language, setLanguage] = useState('auto');
  const [chineseScript, setChineseScript] = useState<ChineseScript>('simplified');
  const [vadFilter, setVadFilter] = useState(true);
  const userChangedModelRef = useRef(false);
  const appliedDefaultModelRef = useRef(false);
  const [selectedCaptionLang, setSelectedCaptionLang] = useState('');
  const [selectedCaptionSource, setSelectedCaptionSource] = useState<SubtitleSource>('manual');
  const [quickSubFormat, setQuickSubFormat] = useState<SubtitleFormat>('srt');

  // Independent Downloads State (multiple concurrent downloads allowed)
  const [downloads, setDownloads] = useState<ActiveDownloadItem[]>([]);
  const downloadUnsubMapRef = useRef<Map<string, () => void>>(new Map());
  const downloadedTriggeredRef = useRef<Set<string>>(new Set());

  // Independent GPU Transcription State (single GPU queue)
  const [activeTranscribeJobId, setActiveTranscribeJobId] = useState<string | null>(null);
  const [transcribeProgress, setTranscribeProgress] = useState<TranscribeProgressState>(
    INITIAL_TRANSCRIBE_PROGRESS
  );
  const [pinyinWarning, setPinyinWarning] = useState<string | null>(null);
  const [resultMeta, setResultMeta] = useState<TranscribeResult | null>(null);
  const [cues, setCues] = useState<SrtCue[]>([]);
  const transcribeUnsubRef = useRef<(() => void) | null>(null);

  const lastInspectedUrlRef = useRef<string>('');

  const refreshHealth = useCallback(async () => {
    try {
      const data = await fetchHealth();
      setHealth(data);
      // Smart default model: pick 'small' automatically on CPU-only PCs unless the user already chose a model
      if (!appliedDefaultModelRef.current) {
        appliedDefaultModelRef.current = true;
        if (!data.cuda_available && !userChangedModelRef.current) {
          setModel('small');
        }
      }
    } catch {
      // ignore initial startup hiccup
    }
  }, []);

  useEffect(() => {
    refreshHealth();
    const timer = setInterval(refreshHealth, 15000);
    return () => {
      clearInterval(timer);
      transcribeUnsubRef.current?.();
      downloadUnsubMapRef.current.forEach((unsub) => unsub());
      downloadUnsubMapRef.current.clear();
    };
  }, [refreshHealth]);

  const handleInspect = useCallback(
    async (explicitUrl?: string, forceRefresh = false) => {
      const target = (explicitUrl ?? youtubeUrl).trim();
      if (!target) return;
      lastInspectedUrlRef.current = target;
      setInspecting(true);
      setInspectError(null);
      setPinyinWarning(null);
      try {
        const info = await inspectYouTubeUrl(target, forceRefresh);
        lastInspectedUrlRef.current = target;
        setYoutubeInfo(info);

        // Pick best default resolution (1080p if present, else highest available, else Best/null)
        if (info.video_qualities.length > 0) {
          const has1080 = info.video_qualities.find((q) => q.height === 1080);
          setSelectedQuality(has1080 ? 1080 : info.video_qualities[0].height);
        } else {
          setSelectedQuality(null);
        }

        // Pre-select best default caption track (prefer manual over auto)
        if (info.subtitles.manual.length > 0) {
          setSelectedCaptionLang(info.subtitles.manual[0].lang);
          setSelectedCaptionSource('manual');
        } else if (info.subtitles.auto.length > 0) {
          setSelectedCaptionLang(info.subtitles.auto[0].lang);
          setSelectedCaptionSource('auto');
        } else {
          setSelectedCaptionLang('');
          setSelectedCaptionSource('manual');
        }
      } catch (err) {
        lastInspectedUrlRef.current = '';
        setYoutubeInfo(null);
        setSelectedQuality(null);
        setInspectError(err instanceof Error ? err.message : String(err));
      } finally {
        setInspecting(false);
      }
    },
    [youtubeUrl]
  );

  const handlePickLocalFile = async () => {
    setPickError(null);
    setPickingLocal(true);
    try {
      const res = await pickLocalMediaFile();
      if (!res.cancelled && res.path && res.name) {
        setLocalFile({
          path: res.path,
          name: res.name,
          size: res.size ?? 0,
        });
        setUploadedFile(null);
      }
    } catch (err) {
      setPickError(err instanceof Error ? err.message : String(err));
    } finally {
      setPickingLocal(false);
    }
  };

  const handleUploadedFileChange = (file: File | null) => {
    setUploadedFile(file);
    if (file) {
      setLocalFile(null);
      setPickError(null);
    }
  };

  // Auto-inspect when user pastes a valid YouTube URL & clear stale Pinyin warning on URL change
  useEffect(() => {
    const trimmed = youtubeUrl.trim();
    if (trimmed !== lastInspectedUrlRef.current) {
      setPinyinWarning(null);
    }
    if (!trimmed) {
      setYoutubeInfo(null);
      setSelectedQuality(null);
      setSelectedCaptionLang('');
      setInspectError(null);
      lastInspectedUrlRef.current = '';
      return;
    }
    if (!isLikelyYouTubeUrl(trimmed) || trimmed === lastInspectedUrlRef.current) {
      return;
    }
    const t = setTimeout(() => {
      handleInspect(trimmed);
    }, 550);
    return () => clearTimeout(t);
  }, [youtubeUrl, handleInspect]);

  // -------------------------------------------------------------------------
  // Download Handlers (Video, Audio, Quick Subtitle)
  // -------------------------------------------------------------------------

  const launchDownload = async (mode: 'video' | 'audio' | 'subtitle') => {
    const url = youtubeUrl.trim();
    if (!url) return;

    const titleStub = youtubeInfo?.title || 'YouTube Media';
    const qualityTag = selectedQuality ? `${selectedQuality}p` : 'Best';
    const label =
      mode === 'video'
        ? `${titleStub} [${qualityTag} ${videoFormat.toUpperCase()}]`
        : mode === 'audio'
          ? `${titleStub} [${audioFormat.toUpperCase()} ${audioBitrate === 'best' ? 'Best' : `${audioBitrate}k`}]`
          : `${titleStub} [${selectedCaptionLang}.${quickSubFormat}]`;

    try {
      const { job_id } = await startDownloadJob({
        url,
        mode,
        quality: mode === 'video' ? selectedQuality : null,
        video_format: videoFormat,
        audio_format: audioFormat,
        audio_bitrate: audioBitrate,
        subtitle_lang: mode === 'subtitle' ? selectedCaptionLang : null,
        subtitle_source: selectedCaptionSource,
        subtitle_format: quickSubFormat,
        chinese_script: mode === 'subtitle' ? chineseScript : 'auto',
      });

      const initialItem: ActiveDownloadItem = {
        jobId: job_id,
        label,
        savedToBrowser: false,
        event: {
          job_id,
          mode,
          status: 'queued',
          percent: 2,
          speed: '—',
          eta: '—',
          stage: 'Queued...',
          filename: null,
          error: null,
        },
      };

      setDownloads((prev) => [initialItem, ...prev.slice(0, 5)]);

      const unsub = subscribeToDownload(
        job_id,
        (ev) => {
          let triggeredNow = false;
          if (ev.status === 'ready' && !downloadedTriggeredRef.current.has(job_id)) {
            downloadedTriggeredRef.current.add(job_id);
            triggeredNow = true;
            triggerBrowserDownload(getDownloadFileUrl(job_id));
            refreshHealth();
          }

          setDownloads((prev) =>
            prev.map((item) =>
              item.jobId === job_id
                ? {
                    ...item,
                    event: ev,
                    savedToBrowser: item.savedToBrowser || triggeredNow,
                  }
                : item
            )
          );

          if (ev.status === 'ready' || ev.status === 'cancelled' || ev.status === 'error') {
            downloadUnsubMapRef.current.delete(job_id);
          }
        },
        (msg) => {
          downloadUnsubMapRef.current.delete(job_id);
          setDownloads((prev) =>
            prev.map((item) =>
              item.jobId === job_id
                ? {
                    ...item,
                    event: {
                      ...item.event,
                      status: 'error',
                      error: msg,
                      stage: 'Stream disconnected.',
                    },
                  }
                : item
            )
          );
        }
      );

      downloadUnsubMapRef.current.set(job_id, unsub);
    } catch (err) {
      const msg = err instanceof Error ? err.message : String(err);
      const errId = `err-${Date.now()}`;
      setDownloads((prev) => [
        {
          jobId: errId,
          label,
          savedToBrowser: false,
          event: {
            job_id: errId,
            mode,
            status: 'error',
            percent: 0,
            speed: '—',
            eta: '—',
            stage: 'Download failed.',
            filename: null,
            error: msg,
          },
        },
        ...prev.slice(0, 5),
      ]);
    }
  };

  const handleAbortDownload = async (jobId: string) => {
    try {
      await cancelDownloadJob(jobId);
    } catch {
      // ignore
    }
  };

  const handleDismissDownload = (jobId: string) => {
    const unsub = downloadUnsubMapRef.current.get(jobId);
    if (unsub) {
      unsub();
      downloadUnsubMapRef.current.delete(jobId);
    }
    setDownloads((prev) => prev.filter((item) => item.jobId !== jobId));
  };

  // -------------------------------------------------------------------------
  // Transcription & Editor Captions Handlers (Independent Single-GPU Queue)
  // -------------------------------------------------------------------------

  const attachTranscribeStream = (jobId: string) => {
    transcribeUnsubRef.current?.();
    setActiveTranscribeJobId(jobId);
    transcribeUnsubRef.current = subscribeToTranscription(jobId, {
      onProgress: ({ stage, percent, message }) => {
        setTranscribeProgress((prev) => ({
          ...prev,
          status: 'running',
          stage,
          percent,
          message,
        }));
      },
      onLanguage: ({ language: detLang, probability }) => {
        setTranscribeProgress((prev) => ({
          ...prev,
          detectedLanguage: detLang,
          languageProbability: probability,
        }));
      },
      onCues: ({ cues: batchCues }) => {
        if (batchCues && batchCues.length > 0) {
          setCues((prev) => [...prev, ...batchCues]);
        }
      },
      onComplete: (result) => {
        setActiveTranscribeJobId(null);
        setResultMeta(result);
        setCues(result.cues);
        setPinyinWarning(result.pinyin_warning ?? null);
        setTranscribeProgress((prev) => ({
          ...prev,
          status: 'completed',
          stage: 'completed',
          percent: 100,
          message: `Completed in ${result.elapsed_seconds}s (${result.cues.length} cues)`,
          detectedLanguage: result.detected_language,
          languageProbability: result.language_probability,
        }));
        refreshHealth();
      },
      onCancelled: ({ message }) => {
        setActiveTranscribeJobId(null);
        setTranscribeProgress((prev) => ({
          ...prev,
          status: 'cancelled',
          message: message || 'Transcription cancelled.',
        }));
      },
      onError: ({ message }) => {
        setActiveTranscribeJobId(null);
        setTranscribeProgress((prev) => ({
          ...prev,
          status: 'error',
          error: message,
          message,
        }));
      },
    });
  };

  const runTranscription = async (mode: 'audio' | 'captions') => {
    setPinyinWarning(null);
    setResultMeta(null);
    setCues([]);
    setTranscribeProgress({
      status: 'running',
      stage: 'starting',
      percent: 3,
      message:
        sourceTab === 'youtube'
          ? mode === 'captions'
            ? 'Fetching existing YouTube captions for editor...'
            : 'Starting GPU Whisper transcription...'
          : localFile
            ? 'Opening local media directly from disk (zero-copy)...'
            : 'Uploading local media file to backend...',
    });

    try {
      if (sourceTab === 'youtube') {
        const { job_id } = await startYouTubeTranscription({
          url: youtubeUrl.trim(),
          mode,
          model,
          device,
          language,
          chinese_script: chineseScript,
          vad_filter: vadFilter,
          caption_lang: mode === 'captions' ? selectedCaptionLang || null : null,
          caption_source:
            mode === 'captions' && selectedCaptionLang ? selectedCaptionSource : null,
        });
        attachTranscribeStream(job_id);
      } else if (localFile) {
        const { job_id } = await startLocalPathTranscription({
          path: localFile.path,
          model,
          device,
          language,
          chinese_script: chineseScript,
          vad_filter: vadFilter,
        });
        attachTranscribeStream(job_id);
      } else if (uploadedFile) {
        const { job_id } = await startUploadTranscription({
          file: uploadedFile,
          model,
          device,
          language,
          chinese_script: chineseScript,
          vad_filter: vadFilter,
        });
        attachTranscribeStream(job_id);
      }
    } catch (err) {
      const msg = err instanceof Error ? err.message : String(err);
      setTranscribeProgress({
        status: 'error',
        stage: 'error',
        percent: 0,
        message: msg,
        error: msg,
      });
    }
  };

  const handleCancelTranscription = async () => {
    if (!activeTranscribeJobId) return;
    try {
      await cancelTranscriptionJob(activeTranscribeJobId);
    } catch {
      // ignore
    }
  };

  const isTranscribing = transcribeProgress.status === 'running';
  const hasYouTubeUrl = youtubeUrl.trim().length > 5;
  const canDownloadMedia = sourceTab === 'youtube' && hasYouTubeUrl && !inspecting;
  const canRunWhisper =
    sourceTab === 'youtube' ? hasYouTubeUrl : localFile !== null || uploadedFile !== null;
  const canOpenCaptionsInEditor = sourceTab === 'youtube' && hasYouTubeUrl;
  const canQuickDownloadCaptions =
    sourceTab === 'youtube' && hasYouTubeUrl && selectedCaptionLang.trim().length > 0;

  return (
    <div className="min-h-screen px-4 sm:px-6 lg:px-8 py-5 sm:py-6 flex flex-col">
      <div className="max-w-7xl mx-auto w-full flex-1 flex flex-col space-y-5">
        <Header health={health} selectedModel={model} />

        <main className="grid grid-cols-1 lg:grid-cols-12 gap-5 items-start flex-1">
          {/* Left Bento Column: Unified Source + Action Tabs + Independent Progress Trays */}
          <div className="lg:col-span-5 space-y-5">
            <section className="bento-glass rounded-2xl p-4 sm:p-5 space-y-4">
              <SourceInput
                sourceTab={sourceTab}
                onSourceTabChange={setSourceTab}
                youtubeUrl={youtubeUrl}
                onYoutubeUrlChange={setYoutubeUrl}
                youtubeInfo={youtubeInfo}
                inspecting={inspecting}
                inspectError={inspectError}
                onInspect={handleInspect}
                localFile={localFile}
                pickingLocal={pickingLocal}
                pickError={pickError}
                onPickLocalFile={handlePickLocalFile}
                onClearLocalFile={() => {
                  setLocalFile(null);
                  setPickError(null);
                }}
                uploadedFile={uploadedFile}
                onUploadedFileChange={handleUploadedFileChange}
                uploadDisabled={isTranscribing}
              />

              <ActionPanel
                sourceTab={sourceTab}
                actionTab={actionTab}
                onActionTabChange={setActionTab}
              >
                {sourceTab === 'youtube' && actionTab === 'video' && (
                  <VideoOptions
                    hasInspected={youtubeInfo !== null}
                    qualities={youtubeInfo?.video_qualities || []}
                    selectedQuality={selectedQuality}
                    onQualityChange={setSelectedQuality}
                    videoFormat={videoFormat}
                    onVideoFormatChange={setVideoFormat}
                    canDownload={canDownloadMedia}
                    isLive={Boolean(youtubeInfo?.is_live)}
                    onStartDownload={() => launchDownload('video')}
                  />
                )}

                {sourceTab === 'youtube' && actionTab === 'audio' && (
                  <AudioOptions
                    duration={youtubeInfo?.duration ?? null}
                    audioFormat={audioFormat}
                    onAudioFormatChange={setAudioFormat}
                    audioBitrate={audioBitrate}
                    onAudioBitrateChange={setAudioBitrate}
                    canDownload={canDownloadMedia}
                    isLive={Boolean(youtubeInfo?.is_live)}
                    onStartDownload={() => launchDownload('audio')}
                  />
                )}

                {(sourceTab === 'upload' || actionTab === 'subtitles') && (
                  <SubtitleOptions
                    sourceTab={sourceTab}
                    youtubeInfo={youtubeInfo}
                    subMode={subtitleSubMode}
                    onSubModeChange={setSubtitleSubMode}
                    model={model}
                    onModelChange={(nextModel) => {
                      userChangedModelRef.current = true;
                      setModel(nextModel);
                    }}
                    device={device}
                    onDeviceChange={setDevice}
                    cudaAvailable={Boolean(health?.cuda_available)}
                    language={language}
                    onLanguageChange={setLanguage}
                    chineseScript={chineseScript}
                    onChineseScriptChange={setChineseScript}
                    vadFilter={vadFilter}
                    onVadFilterChange={setVadFilter}
                    selectedCaptionLang={selectedCaptionLang}
                    selectedCaptionSource={selectedCaptionSource}
                    onSelectCaption={(lang, src) => {
                      setSelectedCaptionLang(lang);
                      setSelectedCaptionSource(src);
                    }}
                    quickSubFormat={quickSubFormat}
                    onQuickSubFormatChange={setQuickSubFormat}
                    canRunWhisper={canRunWhisper}
                    canOpenCaptionsInEditor={canOpenCaptionsInEditor}
                    canQuickDownloadCaptions={canQuickDownloadCaptions}
                    isTranscribing={isTranscribing}
                    onStartWhisper={() => runTranscription('audio')}
                    onOpenCaptionsInEditor={() => runTranscription('captions')}
                    onQuickDownloadCaptions={() => launchDownload('subtitle')}
                  />
                )}
              </ActionPanel>
            </section>

            {/* Independent Live Download Tray (24-segment LED meter, Speed, ETA, Abort) */}
            <DownloadProgressTray
              downloads={downloads}
              onAbort={handleAbortDownload}
              onDismiss={handleDismissDownload}
            />

            {/* Independent GPU Transcription Tray */}
            <TranscribeProgressTray
              progress={transcribeProgress}
              pinyinWarning={pinyinWarning}
              onCancel={handleCancelTranscription}
              onSwitchToAudioGpu={
                pinyinWarning && sourceTab === 'youtube'
                  ? () => {
                      setActionTab('subtitles');
                      setSubtitleSubMode('whisper');
                      runTranscription('audio');
                    }
                  : undefined
              }
            />
          </div>

          {/* Right Bento Column: Interactive SRT / VTT Editor */}
          <div className="lg:col-span-7">
            <SrtEditor
              cues={cues}
              onCuesChange={setCues}
              resultMeta={resultMeta}
              isStreaming={isTranscribing}
            />
          </div>
        </main>

        {/* Subtle Maintenance Footer */}
        <footer className="bento-glass rounded-xl px-4 py-2.5 flex flex-wrap items-center justify-between gap-2 text-[11px] tech-mono text-slate-400">
          <span>LOCALHOST ONLY • TEMP FILES PURGED AFTER TRANSFER</span>
          <span>
            TIP: <code className="text-cyan-300">pip install -U yt-dlp</code> IF YOUTUBE CHANGES
          </span>
        </footer>
      </div>
    </div>
  );
}
