import re
import os
import gc
import json
import glob
import tempfile
import subprocess
from pathlib import Path
import numpy as np
from scipy.io import wavfile
from typing import Dict, Any, List, Tuple, Optional
from faster_whisper import WhisperModel
from config import settings, FFMPEG_BIN, FFPROBE_BIN


class AudioEnergyAnalyzer:
    """Computes RMS audio energy spikes to detect laughter, shouting, and high-action moments."""

    @staticmethod
    def analyze_energy_spikes(
        wav_path: str,
        window_sec: float = 1.0,
        hop_sec: float = 0.5
    ) -> List[Dict[str, Any]]:
        """
        Reads 16kHz WAV in chunks and calculates RMS energy and excitement z-scores.
        Returns a list of energy windows with timestamps and intensity scores (0-100).
        """
        sample_rate, data = wavfile.read(wav_path)
        if data.ndim > 1:
            data = data.mean(axis=1)

        if data.dtype == np.int16:
            data = data.astype(np.float32) / 32768.0
        elif data.dtype == np.int32:
            data = data.astype(np.float32) / 2147483648.0
        else:
            data = data.astype(np.float32)

        total_samples = len(data)
        window_size = int(window_sec * sample_rate)
        hop_size = int(hop_sec * sample_rate)

        energy_list = []
        timestamps = []

        for start_idx in range(0, total_samples - window_size + 1, hop_size):
            chunk = data[start_idx : start_idx + window_size]
            rms = np.sqrt(np.mean(chunk ** 2) + 1e-9)
            energy_list.append(rms)
            timestamps.append(start_idx / sample_rate)

        if not energy_list:
            return []

        energies = np.array(energy_list)
        median_energy = np.median(energies)
        std_energy = np.std(energies) if np.std(energies) > 1e-6 else 1e-6

        z_scores = (energies - median_energy) / std_energy
        min_z = np.percentile(z_scores, 5)
        max_z = np.percentile(z_scores, 95)
        range_z = max(max_z - min_z, 1e-5)
        scaled_scores = np.clip((z_scores - min_z) / range_z * 100.0, 0.0, 100.0)

        spike_windows = []
        for i in range(len(timestamps)):
            score = float(scaled_scores[i])
            if score >= 40.0:
                spike_windows.append({
                    "start": round(timestamps[i], 2),
                    "end": round(timestamps[i] + window_sec, 2),
                    "energy_score": round(score, 1)
                })

        return spike_windows


class YouTubeCaptionExtractor:
    """Fast-path subtitle extraction using yt-dlp JSON3 subtitles for YouTube videos."""

    @staticmethod
    def extract_from_url(youtube_url: str) -> Optional[Dict[str, Any]]:
        """Attempts to download YouTube subtitles as JSON3 with strict URL allowlisting against SSRF & flag injection."""
        from urllib.parse import urlparse
        raw_url = (youtube_url or "").strip()
        if not raw_url or raw_url.startswith("-") or len(raw_url) > 512:
            return None
        try:
            parsed = urlparse(raw_url)
        except Exception:
            return None
        allowed_hosts = {"youtube.com", "www.youtube.com", "m.youtube.com", "youtu.be"}
        if parsed.scheme != "https" or (parsed.hostname or "").lower() not in allowed_hosts:
            return None

        work_dir = tempfile.mkdtemp(prefix="yt_subs_")
        output_template = os.path.join(work_dir, "%(id)s")
        ytdlp_exe = os.path.join(os.path.dirname(os.path.dirname(__file__)), ".venv", "Scripts", "yt-dlp.exe")
        if not os.path.isfile(ytdlp_exe):
            ytdlp_exe = "yt-dlp"

        # Try auto-sub or manual sub ('--' prevents URL from ever being parsed as a CLI option)
        cmd = [
            ytdlp_exe,
            "--no-playlist",
            "--ignore-config",
            "--no-warnings",
            "--write-auto-sub",
            "--write-sub",
            "--skip-download",
            "--sub-format", "json3",
            "--sub-langs", "en.*,en",
            "--socket-timeout", "20",
            "-o", output_template,
            "--",
            raw_url
        ]

        try:
            res = subprocess.run(cmd, capture_output=True, text=True, timeout=30)
            if res.returncode != 0:
                return None

            json_files = glob.glob(os.path.join(work_dir, "*.json3"))
            if not json_files:
                return None

            return YouTubeCaptionExtractor._parse_json3(json_files[0])
        except Exception:
            return None
        finally:
            # Clean up temp dir
            try:
                for f in glob.glob(os.path.join(work_dir, "*")):
                    os.remove(f)
                os.rmdir(work_dir)
            except Exception:
                pass

    @staticmethod
    def _parse_json3(json_path: str) -> Dict[str, Any]:
        with open(json_path, "r", encoding="utf-8") as f:
            data = json.load(f)

        events = data.get("events", [])
        segments = []
        all_words = []
        seg_id = 0

        for event in events:
            if "segs" not in event:
                continue

            t_start_ms = event.get("tStartMs", 0)
            d_duration_ms = event.get("dDurationMs", 0)

            seg_words = []
            segs = event["segs"]
            for i, s in enumerate(segs):
                raw_word = str(s.get("utf8", ""))
                if not raw_word.strip() or raw_word == "\n":
                    continue

                offset_ms = float(s.get("tOffsetMs", 0))
                word_start = (t_start_ms + offset_ms) / 1000.0

                if i + 1 < len(segs) and "tOffsetMs" in segs[i + 1]:
                    word_end = (float(t_start_ms) + float(segs[i + 1]["tOffsetMs"])) / 1000.0
                else:
                    fallback_dur = max(float(d_duration_ms), offset_ms + 300.0)
                    word_end = (float(t_start_ms) + fallback_dur) / 1000.0

                w_item = {
                    "word": str(raw_word).strip(),
                    "start": round(word_start, 3),
                    "end": round(word_end, 3),
                    "probability": 1.0
                }
                seg_words.append(w_item)
                all_words.append(w_item)

            if seg_words:
                seg_text = " ".join([w["word"] for w in seg_words])
                segments.append({
                    "id": seg_id,
                    "start": seg_words[0]["start"],
                    "end": seg_words[-1]["end"],
                    "text": seg_text,
                    "words": seg_words
                })
                seg_id += 1

        full_text = " ".join([s["text"] for s in segments])
        duration = segments[-1]["end"] if segments else 0.0

        return {
            "language": "en",
            "language_probability": 1.0,
            "duration": round(duration, 2),
            "full_text": full_text,
            "segments": segments,
            "words": all_words,
            "energy_spikes": []
        }


class EmbeddedSubtitleExtractor:
    """Extracts embedded text subtitles (SRT/ASS/WebVTT/mov_text) from MKV/MP4 movies, web series & anime."""

    TEXT_CODECS = {"subrip", "srt", "ass", "ssa", "mov_text", "webvtt", "text"}
    LANG_ALIASES = {
        "en": {"eng", "en", "english"},
        "hi": {"hin", "hi", "hindi"},
        "zh": {"zho", "chi", "zh", "chinese", "mandarin", "chs", "cht"},
        "es": {"spa", "es", "spanish"},
        "fr": {"fre", "fra", "fr", "french"},
        "ar": {"ara", "ar", "arabic"},
        "bn": {"ben", "bn", "bengali", "bangla"},
        "pt": {"por", "pt", "portuguese"},
        "ru": {"rus", "ru", "russian"},
        "ur": {"urd", "ur", "urdu"},
        "id": {"ind", "id", "indonesian"},
        "de": {"ger", "deu", "de", "german"},
        "ja": {"jpn", "ja", "jap", "japanese"},
        "mr": {"mar", "mr", "marathi"},
        "te": {"tel", "te", "telugu"},
        "tr": {"tur", "tr", "turkish"},
        "ta": {"tam", "ta", "tamil"},
        "vi": {"vie", "vi", "vietnamese"},
        "ko": {"kor", "ko", "korean"},
        "fa": {"per", "fas", "fa", "persian", "farsi"},
        "it": {"ita", "it", "italian"},
        "th": {"tha", "th", "thai"},
        "gu": {"guj", "gu", "gujarati"},
        "kn": {"kan", "kn", "kannada"},
        "pl": {"pol", "pl", "polish"},
        "ml": {"mal", "ml", "malayalam"},
        "pa": {"pan", "pa", "punjabi"},
        "uk": {"ukr", "uk", "ukrainian"},
        "nl": {"dut", "nld", "nl", "dutch"},
        "tl": {"tgl", "fil", "tl", "tagalog", "filipino"},
        "ro": {"rum", "ron", "ro", "romanian"},
        "el": {"gre", "ell", "el", "greek"},
        "cs": {"cze", "ces", "cs", "czech"},
        "sv": {"swe", "sv", "swedish"},
        "hu": {"hun", "hu", "hungarian"},
        "he": {"heb", "he", "hebrew"},
        "ms": {"may", "msa", "ms", "malay"},
        "my": {"bur", "mya", "my", "burmese", "myanmar"},
        "ne": {"nep", "ne", "nepali"},
        "si": {"sin", "si", "sinhala", "sinhalese"},
        "as": {"asm", "as", "assamese"},
        "sw": {"swa", "sw", "swahili"},
        "ha": {"hau", "ha", "hausa"},
        "yo": {"yor", "yo", "yoruba"},
        "am": {"amh", "am", "amharic"},
        "fi": {"fin", "fi", "finnish"},
        "da": {"dan", "da", "danish"},
        "no": {"nor", "nob", "nno", "no", "norwegian"},
        "bg": {"bul", "bg", "bulgarian"},
        "sk": {"slo", "slk", "sk", "slovak"},
    }

    @classmethod
    def _pick_stream(cls, video_path: str, preferred_lang: str = "auto") -> Optional[Dict[str, Any]]:
        cmd = [
            FFPROBE_BIN,
            "-v", "quiet",
            "-print_format", "json",
            "-select_streams", "s",
            "-show_streams",
            video_path
        ]
        try:
            res = subprocess.run(cmd, capture_output=True, text=True, timeout=20)
            if res.returncode != 0:
                return None
            data = json.loads(res.stdout or "{}")
            streams = data.get("streams", [])
        except Exception:
            return None

        text_streams = [
            s for s in streams
            if (s.get("codec_name") or "").lower() in cls.TEXT_CODECS
        ]
        if not text_streams:
            return None

        def _lang_match(stream: Dict[str, Any], lang_key: str) -> bool:
            tags = stream.get("tags") or {}
            raw_lang = (tags.get("language") or "").lower().strip()
            aliases = cls.LANG_ALIASES.get(lang_key, {lang_key})
            return raw_lang in aliases

        def _is_full_sub(stream: Dict[str, Any]) -> bool:
            tags = stream.get("tags") or {}
            title = (tags.get("title") or "").lower()
            disp = stream.get("disposition") or {}
            if disp.get("forced") == 1:
                return False
            if any(k in title for k in ("sign", "song", "forced", "sdh only")):
                return False
            return True

        pref = (preferred_lang or "auto").lower().strip()
        # For anime/movies with non-English audio, English subtitles are usually desired if available
        if pref and pref != "auto":
            lang_candidates = [s for s in text_streams if _lang_match(s, pref) and _is_full_sub(s)]
            if lang_candidates:
                return lang_candidates[0]

        # Prefer full English subtitles next
        eng_candidates = [s for s in text_streams if _lang_match(s, "en") and _is_full_sub(s)]
        if eng_candidates:
            return eng_candidates[0]

        # Prefer default non-forced text subtitle stream
        full_candidates = [s for s in text_streams if _is_full_sub(s)]
        if full_candidates:
            return full_candidates[0]

        return text_streams[0]

    @classmethod
    def _parse_srt(cls, srt_path: str) -> Optional[Dict[str, Any]]:
        try:
            with open(srt_path, "r", encoding="utf-8", errors="ignore") as f:
                content = f.read()
        except Exception:
            return None

        time_re = re.compile(
            r"(\d{2}):(\d{2}):(\d{2})[,.](\d{3})\s*-->\s*(\d{2}):(\d{2}):(\d{2})[,.](\d{3})"
        )
        tag_re = re.compile(r"<[^>]+>|\{[^}]+\}")

        def _to_sec(h, m, s, ms):
            return int(h) * 3600 + int(m) * 60 + int(s) + int(ms) / 1000.0

        blocks = re.split(r"\r?\n\r?\n+", content.strip())
        segments = []
        all_words = []
        seg_id = 0

        for block in blocks:
            lines = [ln.strip() for ln in block.splitlines() if ln.strip()]
            if len(lines) < 2:
                continue
            tm = None
            text_start_idx = 1
            for idx, ln in enumerate(lines[:3]):
                m = time_re.search(ln)
                if m:
                    tm = m
                    text_start_idx = idx + 1
                    break
            if not tm:
                continue

            start_sec = _to_sec(*tm.groups()[:4])
            end_sec = _to_sec(*tm.groups()[4:])
            if end_sec <= start_sec:
                end_sec = start_sec + 1.0

            raw_text = " ".join(lines[text_start_idx:])
            clean_text = tag_re.sub("", raw_text)
            clean_text = re.sub(r"\s+", " ", clean_text).strip()
            # Skip pure sound-effect cues like "[music]" or "(sighs)"
            if not clean_text or re.fullmatch(r"[\[(].*[\])]", clean_text):
                continue

            tokens = clean_text.split()
            if not tokens:
                continue

            dur = max(0.15, end_sec - start_sec)
            step = dur / len(tokens)
            seg_words = []
            for wi, tok in enumerate(tokens):
                ws = start_sec + wi * step
                we = min(end_sec, ws + step)
                w_item = {
                    "word": tok,
                    "start": round(ws, 3),
                    "end": round(max(ws + 0.05, we), 3),
                    "probability": 1.0
                }
                seg_words.append(w_item)
                all_words.append(w_item)

            segments.append({
                "id": seg_id,
                "start": round(start_sec, 3),
                "end": round(end_sec, 3),
                "text": clean_text,
                "words": seg_words
            })
            seg_id += 1

        if not segments or len(all_words) < 10:
            return None

        return {
            "language": "sub",
            "language_probability": 1.0,
            "duration": round(segments[-1]["end"], 2),
            "full_text": " ".join(s["text"] for s in segments),
            "segments": segments,
            "words": all_words,
            "energy_spikes": [],
            "source": "embedded_subtitles"
        }

    @classmethod
    def extract_from_video(cls, video_path: str, preferred_lang: str = "auto") -> Optional[Dict[str, Any]]:
        if not video_path or not os.path.isfile(video_path):
            return None
        stream = cls._pick_stream(video_path, preferred_lang=preferred_lang)
        if not stream:
            return None

        stream_idx = stream.get("index")
        if stream_idx is None:
            return None

        work_dir = tempfile.mkdtemp(prefix="emb_subs_")
        srt_path = os.path.join(work_dir, "extracted.srt")
        try:
            cmd = [
                FFMPEG_BIN, "-y",
                "-i", video_path,
                "-map", f"0:{stream_idx}",
                "-c:s", "srt",
                srt_path
            ]
            res = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="ignore", timeout=60)
            if res.returncode != 0 or not os.path.isfile(srt_path):
                return None

            parsed = cls._parse_srt(srt_path)
            if parsed:
                tags = stream.get("tags") or {}
                parsed["language"] = (tags.get("language") or "en").lower()
                parsed["source"] = "embedded_subtitles"
            return parsed
        except Exception:
            return None
        finally:
            try:
                if os.path.isfile(srt_path):
                    os.remove(srt_path)
                os.rmdir(work_dir)
            except Exception:
                pass

    @classmethod
    def find_and_parse_sidecar(cls, video_path: str, explicit_sub_path: Optional[str] = None) -> Optional[Dict[str, Any]]:
        """Loads an explicit subtitle file or auto-discovers a matching sidecar .srt/.ass/.ssa/.vtt next to the video."""
        candidates = []
        if explicit_sub_path:
            ep = explicit_sub_path.strip().strip('"').strip("'")
            if os.path.isfile(ep):
                candidates.append(ep)
        if video_path:
            vp = video_path.strip().strip('"').strip("'")
            p = Path(vp)
            parent = p.parent
            stem_lower = p.stem.lower()
            if parent.is_dir():
                for ext in (".srt", ".ass", ".ssa", ".vtt"):
                    direct = parent / f"{p.stem}{ext}"
                    if direct.is_file():
                        candidates.append(str(direct))
                # Also match language-tagged sidecars like "Movie.en.srt" / "Movie.eng.ass"
                try:
                    for item in parent.iterdir():
                        if item.is_file() and item.suffix.lower() in (".srt", ".ass", ".ssa", ".vtt"):
                            if item.stem.lower().startswith(stem_lower) and str(item) not in candidates:
                                candidates.append(str(item))
                except Exception:
                    pass

        for sub_file in candidates:
            ext = Path(sub_file).suffix.lower()
            if ext == ".srt":
                parsed = cls._parse_srt(sub_file)
                if parsed and parsed.get("words"):
                    parsed["source"] = f"sidecar_subtitle ({Path(sub_file).name})"
                    return parsed
            else:
                work_dir = tempfile.mkdtemp(prefix="sidecar_sub_")
                srt_out = os.path.join(work_dir, "converted.srt")
                try:
                    res = subprocess.run(
                        [FFMPEG_BIN, "-y", "-i", sub_file, "-c:s", "srt", srt_out],
                        capture_output=True, text=True, encoding="utf-8", errors="ignore", timeout=30
                    )
                    if res.returncode == 0 and os.path.isfile(srt_out):
                        parsed = cls._parse_srt(srt_out)
                        if parsed and parsed.get("words"):
                            parsed["source"] = f"sidecar_subtitle ({Path(sub_file).name})"
                            return parsed
                except Exception:
                    pass
                finally:
                    try:
                        if os.path.isfile(srt_out):
                            os.remove(srt_out)
                        os.rmdir(work_dir)
                    except Exception:
                        pass
        return None


class WhisperTranscriber:
    """Transcribes audio with word-level timestamps, with fast-path YouTube/embedded subtitle extraction and GPU memory freeing."""

    @staticmethod
    def transcribe(
        wav_path: str,
        output_json_path: str,
        model_size: str = "medium",
        compute_type: str = "int8",
        device: str = "cuda",
        youtube_url: Optional[str] = None,
        video_path: Optional[str] = None,
        language: Optional[str] = None,
        use_embedded_subs: bool = False,
        progress_callback=None,
        translate_to: Optional[str] = None
    ) -> Dict[str, Any]:
        """
        Transcribes audio.
        1. If youtube_url is provided, checks YouTube auto/manual captions for instant speed.
        2. If use_embedded_subs is True and video_path is provided, tries embedded MKV/MP4 text subtitles first
           (ideal for movies, web series & anime with accurate dialogue/character names).
        3. Otherwise uses faster-whisper with INT8 quantization, optional language hint, and immediate VRAM cleanup.
        """
        lang_hint = None
        if language and language.strip().lower() not in ("", "auto"):
            lang_hint = language.strip().lower()

        target_tx_lang = (translate_to or "").lower().strip()
        if target_tx_lang in ("none", "same", "off"):
            target_tx_lang = ""

        def _maybe_apply_hinglish(data: Dict[str, Any]) -> Dict[str, Any]:
            if target_tx_lang == "hinglish":
                from pipeline.hinglish import transliterate_transcript_to_hinglish
                return transliterate_transcript_to_hinglish(data)
            return data

        # 1. Fast path: Check YouTube subtitles if URL provided
        if youtube_url and ("youtube.com" in youtube_url or "youtu.be" in youtube_url):
            yt_subs = YouTubeCaptionExtractor.extract_from_url(youtube_url)
            if yt_subs and yt_subs.get("words"):
                print("[WhisperTranscriber] Fast path: using YouTube JSON3 word timestamps.")
                yt_subs = _maybe_apply_hinglish(yt_subs)
                if os.path.exists(wav_path):
                    yt_subs["energy_spikes"] = AudioEnergyAnalyzer.analyze_energy_spikes(wav_path)
                os.makedirs(os.path.dirname(output_json_path), exist_ok=True)
                with open(output_json_path, "w", encoding="utf-8") as f:
                    json.dump(yt_subs, f, indent=2, ensure_ascii=False)
                return yt_subs

        # 1a. Fast path: Sidecar subtitle file (.srt/.ass/.vtt) next to video
        if video_path:
            sidecar = EmbeddedSubtitleExtractor.find_and_parse_sidecar(video_path)
            if sidecar and sidecar.get("words"):
                print(f"[WhisperTranscriber] Fast path: using {sidecar.get('source')}.")
                sidecar = _maybe_apply_hinglish(sidecar)
                if os.path.exists(wav_path):
                    sidecar["energy_spikes"] = AudioEnergyAnalyzer.analyze_energy_spikes(wav_path)
                os.makedirs(os.path.dirname(output_json_path), exist_ok=True)
                with open(output_json_path, "w", encoding="utf-8") as f:
                    json.dump(sidecar, f, indent=2, ensure_ascii=False)
                return sidecar

        # 1b. Fast path: Embedded MKV/MP4 subtitles (movies, web series, anime)
        if use_embedded_subs and video_path and not (target_tx_lang and target_tx_lang not in ("en", "hinglish")):
            emb_pref = "hi" if target_tx_lang == "hinglish" else ("en" if target_tx_lang == "en" else (lang_hint or "en"))
            emb_subs = EmbeddedSubtitleExtractor.extract_from_video(video_path, preferred_lang=emb_pref)
            emb_lang = (emb_subs.get("language") or "").lower() if emb_subs else ""
            emb_ok = bool(emb_subs and emb_subs.get("words")) and (
                not target_tx_lang
                or (target_tx_lang == "hinglish" and emb_lang.startswith("hi"))
                or (target_tx_lang == "en" and emb_lang.startswith("en"))
            )
            if emb_ok:
                print(f"[WhisperTranscriber] Fast path: using embedded subtitles ({emb_subs.get('language')}).")
                emb_subs = _maybe_apply_hinglish(emb_subs)
                if os.path.exists(wav_path):
                    emb_subs["energy_spikes"] = AudioEnergyAnalyzer.analyze_energy_spikes(wav_path)
                os.makedirs(os.path.dirname(output_json_path), exist_ok=True)
                with open(output_json_path, "w", encoding="utf-8") as f:
                    json.dump(emb_subs, f, indent=2, ensure_ascii=False)
                return emb_subs

        # 2. Local Whisper GPU/CPU transcription with offline cached-model & energy-only fallback
        try:
            import ctranslate2
            has_cuda = ctranslate2.get_cuda_device_count() > 0
        except Exception:
            has_cuda = False

        target_device = "cuda" if (device in ("cuda", "auto") and has_cuda) else "cpu"
        target_compute = compute_type if target_device == "cuda" else "int8"

        transcribe_kwargs = dict(
            beam_size=1,
            condition_on_previous_text=False,
            word_timestamps=True,
            vad_filter=True,
            vad_parameters=dict(min_silence_duration_ms=500)
        )
        if lang_hint:
            transcribe_kwargs["language"] = lang_hint
        if target_tx_lang == "en":
            # Built-in local offline Whisper translation to English (works from Hindi & all 50 languages)
            transcribe_kwargs["task"] = "translate"

        def _load_whisper_model(preferred_size: str):
            """Prefer already-cached local Whisper models first to avoid network stalls, then fall back online."""
            last_err = None
            candidate_sizes = []
            for sz in [preferred_size, "small", "base", "tiny", "medium"]:
                if sz not in candidate_sizes:
                    candidate_sizes.append(sz)

            # 1. Instant local cache check (zero network wait)
            for sz in candidate_sizes:
                for dev in ([target_device, "cpu"] if target_device == "cuda" else ["cpu"]):
                    try:
                        comp = compute_type if dev == "cuda" else "int8"
                        m = WhisperModel(sz, device=dev, compute_type=comp, local_files_only=True)
                        print(f"[WhisperTranscriber] Using locally cached Whisper model '{sz}' on {dev}.")
                        return m, dev
                    except Exception as err:
                        last_err = err

            # 2. Online download fallback only if nothing is cached locally
            try:
                return WhisperModel(preferred_size, device=target_device, compute_type=target_compute), target_device
            except Exception as err:
                last_err = err
                if target_device == "cuda":
                    try:
                        return WhisperModel(preferred_size, device="cpu", compute_type="int8"), "cpu"
                    except Exception as cpu_err:
                        last_err = cpu_err
            raise last_err if last_err else RuntimeError("No Whisper model available locally or online.")

        def _energy_only_fallback(reason: str) -> Dict[str, Any]:
            print(f"[WhisperTranscriber] Graceful energy-only fallback: {reason}")
            spikes = AudioEnergyAnalyzer.analyze_energy_spikes(wav_path) if os.path.exists(wav_path) else []
            dur_val = 0.0
            try:
                sr, data = wavfile.read(wav_path)
                dur_val = round(len(data) / float(sr), 2) if sr else 0.0
            except Exception:
                pass
            fallback_data = {
                "language": lang_hint or "unknown",
                "language_probability": 0.0,
                "duration": dur_val,
                "full_text": "",
                "segments": [],
                "words": [],
                "energy_spikes": spikes,
                "source": f"audio_energy_only ({reason[:120]})"
            }
            os.makedirs(os.path.dirname(output_json_path), exist_ok=True)
            with open(output_json_path, "w", encoding="utf-8") as f:
                json.dump(fallback_data, f, indent=2, ensure_ascii=False)
            return fallback_data

        model = None
        try:
            try:
                model, active_dev = _load_whisper_model(model_size)
            except Exception as load_err:
                return _energy_only_fallback(str(load_err))

            def _collect_segments(seg_iter, total_dur: float):
                collected = []
                last_pct = -1
                for seg in seg_iter:
                    collected.append(seg)
                    if progress_callback and total_dur and total_dur > 0:
                        pct = int(min(99, max(0, (float(seg.end) / float(total_dur)) * 100)))
                        if pct >= last_pct + 4:
                            last_pct = pct
                            try:
                                progress_callback(pct, float(seg.end), float(total_dur))
                            except Exception:
                                pass
                return collected

            try:
                segments, info = model.transcribe(wav_path, **transcribe_kwargs)
                segment_list_raw = _collect_segments(segments, float(getattr(info, "duration", 0.0) or 0.0))
            except Exception as cuda_err:
                if active_dev == "cuda":
                    print(f"[WhisperTranscriber] CUDA transcription error: {cuda_err}. Falling back to CPU INT8...")
                    if model is not None:
                        del model
                        model = None
                    gc.collect()
                    try:
                        model = WhisperModel(model_size, device="cpu", compute_type="int8")
                        segments, info = model.transcribe(wav_path, **transcribe_kwargs)
                        segment_list_raw = _collect_segments(segments, float(getattr(info, "duration", 0.0) or 0.0))
                    except Exception as cpu_err:
                        return _energy_only_fallback(str(cpu_err))
                else:
                    return _energy_only_fallback(str(cuda_err))

            segment_list = []
            word_list = []

            for seg in segment_list_raw:
                seg_words = []
                if seg.words:
                    for w in seg.words:
                        w_item = {
                            "word": w.word.strip(),
                            "start": round(w.start, 3),
                            "end": round(w.end, 3),
                            "probability": round(w.probability, 3)
                        }
                        seg_words.append(w_item)
                        word_list.append(w_item)

                segment_list.append({
                    "id": seg.id,
                    "start": round(seg.start, 3),
                    "end": round(seg.end, 3),
                    "text": seg.text.strip(),
                    "words": seg_words
                })

            full_transcript_text = " ".join([s["text"] for s in segment_list])
            energy_spikes = AudioEnergyAnalyzer.analyze_energy_spikes(wav_path)

            transcript_data = {
                "language": "en" if target_tx_lang == "en" else info.language,
                "source_language": info.language,
                "translated_to": target_tx_lang or "",
                "language_probability": round(info.language_probability, 3),
                "duration": round(info.duration, 2),
                "full_text": full_transcript_text,
                "segments": segment_list,
                "words": word_list,
                "energy_spikes": energy_spikes
            }

            # 100% offline Hindi Devanagari -> Romanized Hinglish transliteration (no internet)
            if target_tx_lang == "hinglish":
                transcript_data = _maybe_apply_hinglish(transcript_data)

            # Optional Gemini translation for non-English target languages when API key is configured
            if (
                target_tx_lang
                and target_tx_lang in EmbeddedSubtitleExtractor.LANG_ALIASES
                and target_tx_lang not in ("en", "hinglish")
                and target_tx_lang != (info.language or "").lower()
            ):
                gemini_key = (settings.GEMINI_API_KEY or "").strip()
                if gemini_key and segment_list:
                    try:
                        from google import genai
                        client = genai.Client(api_key=gemini_key)
                        translated_words = []
                        batch_size = 30
                        for b_start in range(0, len(segment_list), batch_size):
                            batch = segment_list[b_start : b_start + batch_size]
                            lines = [f"{idx}: {s['text']}" for idx, s in enumerate(batch)]
                            prompt = (
                                f"Translate each numbered dialogue line below into language code '{target_tx_lang}'. "
                                f"Return ONLY valid JSON array of strings in exact same order and count ({len(batch)} items).\n"
                                + "\n".join(lines)
                            )
                            resp = client.models.generate_content(model="gemini-2.5-flash", contents=prompt)
                            raw_txt = (resp.text or "").strip()
                            m_json = re.search(r"\[.*\]", raw_txt, re.S)
                            if m_json:
                                arr = json.loads(m_json.group(0))
                                if isinstance(arr, list) and len(arr) == len(batch):
                                    for seg_obj, tx_text in zip(batch, arr):
                                        tx_clean = str(tx_text).strip()
                                        seg_obj["text"] = tx_clean
                                        toks = [t for t in tx_clean.split() if t]
                                        if toks:
                                            dur_s = max(0.2, float(seg_obj["end"]) - float(seg_obj["start"]))
                                            step = dur_s / len(toks)
                                            seg_w = [
                                                {
                                                    "word": tok,
                                                    "start": round(seg_obj["start"] + ti * step, 3),
                                                    "end": round(seg_obj["start"] + (ti + 1) * step, 3),
                                                    "probability": 1.0
                                                }
                                                for ti, tok in enumerate(toks)
                                            ]
                                            seg_obj["words"] = seg_w
                                            translated_words.extend(seg_w)
                        if translated_words:
                            transcript_data["words"] = translated_words
                            transcript_data["full_text"] = " ".join(s["text"] for s in segment_list)
                            transcript_data["language"] = target_tx_lang
                            transcript_data["source"] = f"whisper+gemini_translate_{target_tx_lang}"
                    except Exception as tx_err:
                        print(f"[WhisperTranscriber] Non-English translation skipped ({tx_err}); keeping original transcript.")

            os.makedirs(os.path.dirname(output_json_path), exist_ok=True)
            with open(output_json_path, "w", encoding="utf-8") as f:
                json.dump(transcript_data, f, indent=2, ensure_ascii=False)

            return transcript_data

        finally:
            if model is not None:
                del model
            gc.collect()
            try:
                import torch
                if torch.cuda.is_available():
                    torch.cuda.empty_cache()
            except ImportError:
                pass
