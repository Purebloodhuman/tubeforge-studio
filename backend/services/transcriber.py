"""faster-whisper GPU/CPU engine with 6 GB VRAM safeguards, batched GPU inference, and auto CPU threading."""

from __future__ import annotations

import gc
import os
import threading
import wave
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional

import numpy as np

from ..config import MODEL_PRESETS
from .chinese import get_chinese_initial_prompt, is_chinese_lang
from .gpu_env import configure_cuda_dlls
from .srt import cues_to_srt, format_timestamp, postprocess_cues, split_segment_to_cues


def get_optimal_cpu_threads() -> int:
    """Use available CPU cores (clamped to 4..16) instead of CTranslate2's 4-thread default."""
    return min(16, max(4, os.cpu_count() or 4))


def is_model_cached_locally(model_name: str) -> bool:
    """Check offline whether a faster-whisper model exists in the local HuggingFace cache."""
    try:
        from faster_whisper.utils import download_model

        cached_dir = download_model(model_name, local_files_only=True)
        return bool(cached_dir and Path(cached_dir).is_dir())
    except Exception:
        return False


def _load_wav_float32(wav_path: Path) -> np.ndarray:
    """Read a 16 kHz mono 16-bit PCM WAV directly into a float32 numpy array."""
    with wave.open(str(wav_path), "rb") as wf:
        channels = wf.getnchannels()
        sampwidth = wf.getsampwidth()
        frames = wf.readframes(wf.getnframes())

    if sampwidth != 2:
        raise ValueError(f"Expected 16-bit PCM WAV (sampwidth=2), got sampwidth={sampwidth}")

    pcm = np.frombuffer(frames, dtype=np.int16).astype(np.float32) / 32768.0
    if channels > 1:
        pcm = pcm.reshape(-1, channels).mean(axis=1)
    return np.ascontiguousarray(pcm, dtype=np.float32)


class TranscriberEngine:
    """Manages faster-whisper model lifecycle safely within 6 GB VRAM."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._model = None
        self._batched_pipeline = None
        self._loaded_model_name: Optional[str] = None
        self._device: str = "cpu"
        self._compute_type: str = "int8"
        self._preload_started: bool = False

    @property
    def loaded_model_name(self) -> Optional[str]:
        return self._loaded_model_name

    def preload_default_model_if_cached(self, model_name: str = "large-v3-turbo") -> bool:
        """Warm up the default Whisper model on GPU in the background if already cached locally.

        Never triggers a network download and skips under pytest / explicit opt-out.
        """
        if os.environ.get("PYTEST_CURRENT_TEST") or os.environ.get("TUBEFORGE_DISABLE_PRELOAD") == "1":
            return False
        if self._preload_started or self._loaded_model_name is not None:
            return False

        try:
            configure_cuda_dlls()
            import ctranslate2

            if ctranslate2.get_cuda_device_count() <= 0:
                return False
        except Exception:
            return False

        if not is_model_cached_locally(model_name):
            return False

        self._preload_started = True

        def _bg_preload() -> None:
            try:
                self.ensure_model(model_name)
            except Exception:
                pass

        threading.Thread(
            target=_bg_preload,
            name="tubeforge-model-preload",
            daemon=True,
        ).start()
        return True

    def _unload_current(self) -> None:
        if self._batched_pipeline is not None:
            del self._batched_pipeline
            self._batched_pipeline = None
        if self._model is not None:
            del self._model
            self._model = None
            self._loaded_model_name = None
            gc.collect()

    def ensure_model(
        self,
        model_name: str,
        device_preference: str = "auto",
        progress_cb: Optional[Callable[[str], None]] = None,
    ):
        configure_cuda_dlls()
        import ctranslate2
        from faster_whisper import BatchedInferencePipeline, WhisperModel

        preset = MODEL_PRESETS.get(model_name, MODEL_PRESETS["large-v3-turbo"])
        pref = (device_preference or "auto").lower()
        cuda_available = ctranslate2.get_cuda_device_count() > 0
        if pref == "cpu":
            use_cuda = False
        elif pref == "cuda":
            use_cuda = cuda_available
            if not use_cuda and progress_cb:
                progress_cb("GPU CUDA requested but no CUDA device detected; falling back to CPU (int8)...")
        else:
            use_cuda = cuda_available
        target_device = "cuda" if use_cuda else "cpu"
        target_compute = preset["cuda_compute"] if use_cuda else preset["cpu_compute"]

        with self._lock:
            if (
                self._model is not None
                and self._loaded_model_name == model_name
                and self._device == target_device
                and self._compute_type == target_compute
            ):
                return self._model, self._batched_pipeline, self._device, self._compute_type

            if self._model is not None:
                if progress_cb:
                    progress_cb(f"Unloading previous model ({self._loaded_model_name}) to free VRAM...")
                self._unload_current()

            if progress_cb:
                dev_label = f"GPU ({target_compute})" if target_device == "cuda" else "CPU (int8)"
                progress_cb(f"Loading Whisper '{model_name}' on {dev_label} (first download may take a minute)...")

            cpu_threads = get_optimal_cpu_threads()
            try:
                model_kwargs: Dict[str, Any] = {
                    "device": target_device,
                    "compute_type": target_compute,
                }
                if target_device == "cpu":
                    model_kwargs["cpu_threads"] = cpu_threads
                self._model = WhisperModel(model_name, **model_kwargs)
                self._batched_pipeline = (
                    BatchedInferencePipeline(model=self._model) if target_device == "cuda" else None
                )
                self._loaded_model_name = model_name
                self._device = target_device
                self._compute_type = target_compute
            except Exception as cuda_err:
                if target_device == "cuda":
                    self._unload_current()
                    if progress_cb:
                        progress_cb(f"CUDA init failed ({cuda_err}); falling back to CPU (int8)...")
                    self._model = WhisperModel(
                        model_name,
                        device="cpu",
                        compute_type=preset["cpu_compute"],
                        cpu_threads=cpu_threads,
                    )
                    self._batched_pipeline = None
                    self._loaded_model_name = model_name
                    self._device = "cpu"
                    self._compute_type = preset["cpu_compute"]
                else:
                    raise

            return self._model, self._batched_pipeline, self._device, self._compute_type

    def _quick_detect_language(self, model, audio_np: np.ndarray) -> Optional[tuple[str, float]]:
        try:
            if audio_np is None or len(audio_np) == 0:
                return None
            sample = audio_np[: 30 * 16000]
            if hasattr(model, "detect_language"):
                lang, prob, _ = model.detect_language(sample)
                return str(lang), float(prob)
        except Exception:
            return None
        return None

    def transcribe(
        self,
        wav_path: Path,
        model_name: str = "large-v3-turbo",
        device_preference: str = "auto",
        language: str = "auto",
        chinese_script: str = "simplified",
        vad_filter: bool = True,
        duration: Optional[float] = None,
        stage_cb: Optional[Callable[[str, int, str], None]] = None,
        language_cb: Optional[Callable[[str, float], None]] = None,
        cues_cb: Optional[Callable[[List[Dict[str, Any]]], None]] = None,
        cancel_event: Optional[threading.Event] = None,
    ) -> Dict[str, Any]:
        if cancel_event and cancel_event.is_set():
            raise InterruptedError("Cancelled by user")

        def model_status(msg: str) -> None:
            if stage_cb:
                stage_cb("loading_model", 35, msg)

        model, batched_pipe, device, compute_type = self.ensure_model(
            model_name,
            device_preference=device_preference,
            progress_cb=model_status,
        )

        if cancel_event and cancel_event.is_set():
            raise InterruptedError("Cancelled by user")

        audio_np = _load_wav_float32(wav_path)
        computed_duration = len(audio_np) / 16000.0 if len(audio_np) > 0 else (duration or 0.0)

        lang_arg: Optional[str] = None if language == "auto" else language
        initial_prompt: Optional[str] = None
        detected_hint: Optional[str] = lang_arg
        quick_det_prob: Optional[float] = None

        if lang_arg is None:
            if stage_cb:
                stage_cb("detecting_language", 42, "Detecting spoken audio language...")
            detected = self._quick_detect_language(model, audio_np)
            if detected:
                det_lang, det_prob = detected
                detected_hint = det_lang
                if language_cb:
                    language_cb(det_lang, det_prob)
                if is_chinese_lang(det_lang) and det_prob >= 0.45:
                    lang_arg = "zh"
                    quick_det_prob = det_prob
                    initial_prompt = get_chinese_initial_prompt(chinese_script)
                elif det_prob >= 0.70:
                    # Skip duplicate language detection inside Whisper for confident non-Chinese audio
                    lang_arg = det_lang
                    quick_det_prob = det_prob
        else:
            if is_chinese_lang(lang_arg):
                initial_prompt = get_chinese_initial_prompt(chinese_script)

        # Language-safe fast path (verified via factorial + Chinese A/B benchmarks):
        # - Non-Chinese GPU + VAD: BatchedInferencePipeline (batch_size=16, beam=5) -> ~3x faster (~75x RT)
        # - Chinese/CJK (or no VAD / CPU): Sequential model.transcribe (beam=2, condition_on_previous_text=False)
        #   -> ~2.9x-4.5x faster than baseline while avoiding BatchedInferencePipeline's CJK dropped-intro bug.
        is_cjk_hint = is_chinese_lang(detected_hint) or (
            (detected_hint or "").lower() in {"ja", "ko"}
        )
        use_batched = bool(
            device == "cuda"
            and vad_filter
            and batched_pipe is not None
            and not is_cjk_hint
        )

        if stage_cb:
            if device == "cuda":
                dev_tag = "GPU CUDA (Batched)" if use_batched else "GPU CUDA"
            else:
                dev_tag = f"CPU ({get_optimal_cpu_threads()} threads)"
            stage_cb("transcribing", 45, f"Transcribing audio on {dev_tag} ({model_name})...")

        if use_batched:
            batched_kwargs: Dict[str, Any] = {
                "language": lang_arg,
                "task": "transcribe",
                "beam_size": 5,
                "batch_size": 16,
                "vad_filter": True,
                "word_timestamps": True,
            }
            if initial_prompt:
                batched_kwargs["initial_prompt"] = initial_prompt
            segments_iter, info = batched_pipe.transcribe(audio_np, **batched_kwargs)
        else:
            transcribe_kwargs: Dict[str, Any] = {
                "language": lang_arg,
                "task": "transcribe",
                "beam_size": 2,
                "vad_filter": vad_filter,
                "word_timestamps": True,
                "condition_on_previous_text": False,
            }
            if vad_filter:
                transcribe_kwargs["vad_parameters"] = {
                    "min_silence_duration_ms": 280,
                    "speech_pad_ms": 200,
                    "max_speech_duration_s": 8.0,
                }
            if initial_prompt:
                transcribe_kwargs["initial_prompt"] = initial_prompt
            segments_iter, info = model.transcribe(audio_np, **transcribe_kwargs)

        detected_lang = getattr(info, "language", None) or lang_arg or "unknown"
        info_lang_prob = float(getattr(info, "language_probability", 1.0) or 0.0)
        lang_prob = quick_det_prob if quick_det_prob is not None else info_lang_prob
        total_duration = float(getattr(info, "duration", 0.0) or computed_duration or duration or 0.0)

        if language_cb:
            language_cb(detected_lang, lang_prob)

        is_zh = is_chinese_lang(detected_lang)

        cues: List[Dict[str, Any]] = []
        for seg in segments_iter:
            if cancel_event and cancel_event.is_set():
                raise InterruptedError("Transcription cancelled by user")

            seg_cues = split_segment_to_cues(
                segment=seg,
                language=detected_lang,
                is_chinese=is_zh,
                chinese_script=chinese_script,
                start_index=len(cues) + 1,
                word_aware_cjk_split=True,
            )

            emitted_seg_cues: List[Dict[str, Any]] = []
            for cue in seg_cues:
                if cues and cue["start"] < cues[-1]["end"]:
                    cue["start"] = cues[-1]["end"]
                    if cue["end"] <= cue["start"]:
                        cue["end"] = round(cue["start"] + 0.25, 3)
                    cue["start_tc"] = format_timestamp(cue["start"])
                    cue["end_tc"] = format_timestamp(cue["end"])
                cue["index"] = len(cues) + 1
                cues.append(cue)
                emitted_seg_cues.append(dict(cue))

            if cues_cb and emitted_seg_cues:
                cues_cb(emitted_seg_cues)

            if stage_cb:
                if total_duration > 0:
                    ratio = min(1.0, max(0.0, seg.end / total_duration))
                    overall_pct = 45 + int(ratio * 52)
                else:
                    overall_pct = min(96, 45 + len(cues))
                stage_cb(
                    "transcribing",
                    overall_pct,
                    f"Transcribing ({len(cues)} cues • {int(seg.end)}s"
                    + (f" / {int(total_duration)}s)" if total_duration > 0 else ")"),
                )

        if stage_cb:
            stage_cb("finalizing", 99, "Refining cue boundaries & formatting SRT...")

        cues = postprocess_cues(cues, is_chinese=is_zh)

        return {
            "detected_language": detected_lang,
            "language_probability": round(lang_prob, 4),
            "duration": round(total_duration, 2) if total_duration else None,
            "device": device,
            "compute_type": compute_type,
            "model": model_name,
            "chinese_script": chinese_script,
            "cues": cues,
            "srt": cues_to_srt(cues),
        }


transcriber_engine = TranscriberEngine()
