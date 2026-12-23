import os
import math
import cv2
import numpy as np
from scipy.io import wavfile
from scipy.signal import butter, sosfilt
from typing import Dict, Any, List, Optional
import mediapipe as mp
from mediapipe.tasks import python
from mediapipe.tasks.python import vision

MODELS_DIR = os.path.join(os.path.dirname(__file__), "models")
LANDMARKER_MODEL_PATH = os.path.join(MODELS_DIR, "face_landmarker.task")

_behavior_landmarker = None


def _get_behavior_landmarker():
    global _behavior_landmarker
    if _behavior_landmarker is None:
        if not os.path.exists(LANDMARKER_MODEL_PATH):
            return None
        base_options = python.BaseOptions(model_asset_path=LANDMARKER_MODEL_PATH)
        options = vision.FaceLandmarkerOptions(
            base_options=base_options,
            output_face_blendshapes=True,
            num_faces=4
        )
        _behavior_landmarker = vision.FaceLandmarker.create_from_options(options)
    return _behavior_landmarker


def _bs(bs_map: Dict[str, float], *names: str) -> float:
    if not names:
        return 0.0
    vals = [bs_map.get(n, 0.0) for n in names]
    return float(max(vals)) if vals else 0.0


def _hybrid_0_100(
    arr: List[float],
    abs_lo: float,
    abs_hi: float,
    rel_weight: float = 0.45,
    lo_pct: float = 8.0,
    hi_pct: float = 94.0
) -> List[float]:
    """
    Combines absolute calibrated scaling with video-relative percentile scaling
    so quiet videos never get fake 100/100 action scores and real peaks stand out cleanly.
    """
    if not arr:
        return []
    a = np.asarray(arr, dtype=np.float32)

    abs_span = max(1e-5, abs_hi - abs_lo)
    abs_scaled = np.clip((a - abs_lo) / abs_span * 100.0, 0.0, 100.0)

    r_lo = float(np.percentile(a, lo_pct))
    r_hi = float(np.percentile(a, hi_pct))
    if r_hi - r_lo < 1e-5:
        rel_scaled = np.where(a > abs_lo, 50.0, 0.0).astype(np.float32)
    else:
        rel_scaled = np.clip((a - r_lo) / (r_hi - r_lo) * 100.0, 0.0, 100.0)

    blended = (1.0 - rel_weight) * abs_scaled + rel_weight * rel_scaled
    return [round(float(x), 1) for x in np.clip(blended, 0.0, 100.0)]


class SceneBehaviorAnalyzer:
    """
    100% local, offline, zero-VRAM multimodal scene & human-emotion detector.
    Distinguishes 5 distinct emotional/scene categories across BOTH live-action & anime:
      - action_score  (localized fights, chases, gunfire, explosions, impact flashes — rejects camera pans & OP/EDs)
      - thrill_score  (suspense risers, sub-bass tension, dark contrast, shock/wide-eyed reactions, sudden stingers)
      - sad_score     (warm harmonic music, gentle pace, cool/desaturated mood, sorrowful/frown/inner-brow expressions)
      - intense_score (shouting, fierce anger/determination, high contrast, emotional vocal climaxes)
      - talking_score (clear speech-band dialogue, conversational cadence, active speaker faces, calm pacing)
    """

    @staticmethod
    def _bandpass(data: np.ndarray, sr: int, lo_hz: float, hi_hz: float) -> np.ndarray:
        try:
            nyq = 0.5 * sr
            lo_cut = max(lo_hz / nyq, 0.004)
            hi_cut = min(hi_hz / nyq, 0.96)
            if lo_cut >= hi_cut:
                return data
            sos = butter(3, [lo_cut, hi_cut], btype="bandpass", output="sos")
            return sosfilt(sos, data).astype(np.float32)
        except Exception:
            return data

    @classmethod
    def analyze_audio_dynamics(cls, wav_path: str, window_sec: float = 2.0, hop_sec: float = 1.0) -> List[Dict[str, Any]]:
        if not wav_path or not os.path.isfile(wav_path):
            return []
        try:
            sr, data = wavfile.read(wav_path)
        except Exception:
            return []

        if data.size == 0 or sr <= 0:
            return []
        if data.ndim > 1:
            data = data.mean(axis=1)
        if data.dtype == np.int16:
            data = data.astype(np.float32) / 32768.0
        elif data.dtype == np.int32:
            data = data.astype(np.float32) / 2147483648.0
        else:
            data = data.astype(np.float32)

        # Frequency bands tailored for scene & emotion separation
        sub_bass = cls._bandpass(data, sr, 40.0, 180.0)        # Suspense drones, explosions, ominous rumble
        speech_band = cls._bandpass(data, sr, 300.0, 3400.0)   # Clear human voice
        vocal_high = cls._bandpass(data, sr, 1100.0, 3600.0)   # Shouting, screaming, intense emotional voice
        crunch_band = cls._bandpass(data, sr, 2500.0, 7000.0)  # Sword clashes, punches, gunfire, glass, blasts

        win = max(1, int(window_sec * sr))
        hop = max(1, int(hop_sec * sr))
        sub = max(1, int(0.05 * sr))  # 50ms sub-frames for impact/onset detection

        # Precompute Hann window for fast FFT spectral features (centroid, flatness, flux)
        fft_len = min(win, max(256, 1 << int(math.floor(math.log2(max(256, sub * 2))))))
        hann = np.hanning(fft_len).astype(np.float32)
        freqs = np.fft.rfftfreq(fft_len, d=1.0 / float(sr)).astype(np.float32)
        freq_norm = freqs / max(1.0, float(freqs[-1]))

        timestamps = []
        raw_rms = []
        raw_sub_bass = []
        raw_speech = []
        raw_vocal_high = []
        raw_crunch = []
        raw_impact = []
        raw_centroid = []
        raw_flatness = []
        raw_flux = []
        raw_sad_audio = []

        prev_mag = None
        total = len(data)
        for start in range(0, max(1, total - win + 1), hop):
            chunk = data[start : start + win]
            if len(chunk) < sub * 2:
                continue

            sub_c = sub_bass[start : start + win]
            sp_c = speech_band[start : start + win]
            vh_c = vocal_high[start : start + win]
            cr_c = crunch_band[start : start + win]

            rms = float(np.sqrt(np.mean(chunk ** 2) + 1e-10))
            sb_rms = float(np.sqrt(np.mean(sub_c ** 2) + 1e-10))
            sp_rms = float(np.sqrt(np.mean(sp_c ** 2) + 1e-10))
            vh_rms = float(np.sqrt(np.mean(vh_c ** 2) + 1e-10))
            cr_rms = float(np.sqrt(np.mean(cr_c ** 2) + 1e-10))

            active = 1.0 if rms > 0.008 else (rms / 0.008)
            speech_ratio = (sp_rms / (rms + 1e-6)) * active
            sub_ratio = (sb_rms / (rms + 1e-6)) * active
            vocal_hi_val = vh_rms * (vh_rms / (rms + 1e-6))
            crunch_val = cr_rms * (0.5 + 0.5 * (cr_rms / (rms + 1e-6)))

            # Percussive impact burst: 50ms positive RMS jumps
            n_sub = len(chunk) // sub
            sub_rms = np.sqrt(np.mean(chunk[: n_sub * sub].reshape(n_sub, sub) ** 2, axis=1) + 1e-10)
            diffs = np.diff(sub_rms)
            pos_diffs = diffs[diffs > 0]
            impact_val = float(np.percentile(pos_diffs, 90)) if pos_diffs.size > 0 else 0.0

            # Spectral features on center FFT slice
            mid = max(0, (len(chunk) - fft_len) // 2)
            seg = chunk[mid : mid + fft_len]
            if len(seg) == fft_len:
                mag = np.abs(np.fft.rfft(seg * hann)) + 1e-8
                mag_sum = float(np.sum(mag))
                centroid = float(np.sum(mag * freq_norm) / max(1e-8, mag_sum))
                geo_mean = float(np.exp(np.mean(np.log(mag))))
                arith_mean = float(np.mean(mag))
                flatness = float(geo_mean / max(1e-8, arith_mean))
                if prev_mag is not None and len(prev_mag) == len(mag):
                    flux_diff = (mag / max(1e-8, mag_sum)) - (prev_mag / max(1e-8, float(np.sum(prev_mag))))
                    flux = float(np.sum(np.maximum(0.0, flux_diff)))
                else:
                    flux = 0.0
                prev_mag = mag
            else:
                centroid, flatness, flux = 0.25, 0.2, 0.0

            # Quiet-to-moderate, warm (low centroid), tonal/harmonic (low flatness), gentle dynamics = sad/emotional audio
            is_audible = 1.0 if rms >= 0.006 else 0.0
            gentle_lvl = math.exp(-((rms - 0.045) ** 2) / (2.0 * (0.045 ** 2))) if is_audible else 0.0
            warmth = max(0.0, min(1.0, 1.0 - (centroid / 0.42)))
            tonality = max(0.0, min(1.0, 1.0 - (flatness / 0.45)))
            calm_impact = max(0.0, min(1.0, 1.0 - (impact_val / 0.045)))
            sad_audio_raw = is_audible * (0.34 * gentle_lvl + 0.28 * warmth + 0.22 * tonality + 0.16 * calm_impact)

            timestamps.append(start / float(sr))
            raw_rms.append(rms)
            raw_sub_bass.append(sub_ratio * min(1.0, rms * 14.0))
            raw_speech.append(speech_ratio * min(1.0, rms * 16.0))
            raw_vocal_high.append(vocal_hi_val)
            raw_crunch.append(crunch_val)
            raw_impact.append(impact_val + flux * 0.025)
            raw_centroid.append(centroid)
            raw_flatness.append(flatness)
            raw_flux.append(flux)
            raw_sad_audio.append(sad_audio_raw)

        if not timestamps:
            return []

        med_rms = float(np.median(raw_rms))
        # Suspense / Thrill tension: quiet-to-rising ramp over previous 8s + sub-bass drone + stinger jump
        raw_tension = []
        raw_riser = []
        for i in range(len(raw_rms)):
            prev_slice = raw_rms[max(0, i - 8) : i]
            if len(prev_slice) >= 2:
                prev_avg = float(np.mean(prev_slice))
                jump = max(0.0, raw_rms[i] - prev_avg)
                # Linear slope across preceding 6 seconds for creeping suspense risers
                slope_win = raw_rms[max(0, i - 6) : i + 1]
                slope = (slope_win[-1] - slope_win[0]) / float(max(1, len(slope_win) - 1))
                riser = max(0.0, slope) * 2.5
                quiet_bonus = 1.45 if prev_avg < med_rms * 0.85 else 1.0
                stinger = raw_flux[i] * 0.06 if prev_avg < med_rms else raw_flux[i] * 0.02
                raw_tension.append((jump * quiet_bonus) + riser + stinger + raw_sub_bass[i] * 0.05)
                raw_riser.append(riser)
            else:
                raw_tension.append(0.0)
                raw_riser.append(0.0)

        e_scores = _hybrid_0_100(raw_rms, 0.008, 0.16, rel_weight=0.40)
        sb_scores = _hybrid_0_100(raw_sub_bass, 0.05, 0.55, rel_weight=0.45)
        sp_scores = _hybrid_0_100(raw_speech, 0.12, 0.72, rel_weight=0.45)
        vh_scores = _hybrid_0_100(raw_vocal_high, 0.004, 0.065, rel_weight=0.45)
        cr_scores = _hybrid_0_100(raw_crunch, 0.002, 0.045, rel_weight=0.45)
        im_scores = _hybrid_0_100(raw_impact, 0.005, 0.075, rel_weight=0.40)
        tn_scores = _hybrid_0_100(raw_tension, 0.015, 0.18, rel_weight=0.45)
        sa_scores = _hybrid_0_100(raw_sad_audio, 0.35, 0.88, rel_weight=0.45)
        ri_scores = _hybrid_0_100(raw_riser, 0.005, 0.065, rel_weight=0.45)

        out = []
        for i, t in enumerate(timestamps):
            out.append({
                "time": round(t, 2),
                "energy": e_scores[i],
                "sub_bass": sb_scores[i],
                "speech": sp_scores[i],
                "vocal_high": vh_scores[i],
                "crunch": cr_scores[i],
                "impact": im_scores[i],
                "tension": tn_scores[i],
                "riser": ri_scores[i],
                "sad_audio": sa_scores[i],
                "centroid": round(raw_centroid[i], 3),
                "flatness": round(raw_flatness[i], 3),
            })
        return out

    @staticmethod
    def _compute_color_mood(bgr_small: np.ndarray) -> Dict[str, float]:
        """Fast color & lighting mood estimator that works equally well on 2D anime and live-action video."""
        hsv = cv2.cvtColor(bgr_small, cv2.COLOR_BGR2HSV)
        h = hsv[:, :, 0].astype(np.float32)
        s = hsv[:, :, 1].astype(np.float32) / 255.0
        v = hsv[:, :, 2].astype(np.float32) / 255.0

        v_mean = float(np.mean(v))
        v_std = float(np.std(v))
        s_mean = float(np.mean(s))
        shadow_frac = float(np.mean(v < 0.22))

        # Cool blue/indigo/teal hues (melancholic, night, rain, sad)
        cool_mask = (h >= 92) & (h <= 135) & (s >= 0.14)
        cool_frac = float(np.mean(cool_mask))

        # Warm crimson/red/orange hues (explosions, fire, anger, intense drama)
        warm_mask = ((h <= 18) | (h >= 162)) & (s >= 0.30) & (v >= 0.25)
        warm_frac = float(np.mean(warm_mask))

        darkness = max(0.0, min(1.0, (1.0 - v_mean) * 0.6 + shadow_frac * 0.7))
        contrast = max(0.0, min(1.0, v_std / 0.32))
        desat = max(0.0, min(1.0, 1.0 - (s_mean / 0.45)))

        return {
            "v_mean": v_mean,
            "darkness": darkness * 100.0,
            "contrast": contrast * 100.0,
            "cool_mood": min(100.0, cool_frac * 180.0),
            "warm_mood": min(100.0, warm_frac * 200.0),
            "desat_mood": desat * 100.0,
        }

    @classmethod
    def analyze_video_behavior(
        cls,
        video_path: str,
        video_duration: float,
        max_samples: int = 160
    ) -> List[Dict[str, Any]]:
        """
        Samples 4-frame micro-bursts across the entire timeline and measures:
        - Dense optical flow localized action (rejecting uniform camera pans!)
        - True within-burst shot cut rate & luminance flash spikes (explosions/impacts)
        - Color/lighting mood (dark suspense, cool/desaturated sad, warm/crimson intense)
        - 52-blendshape MediaPipe human facial expressions (talking, joy, thrill, intense, sad)
        """
        if not video_path or not os.path.isfile(video_path) or video_duration <= 1.0:
            return []

        cap = cv2.VideoCapture(video_path)
        if not cap.isOpened():
            return []

        step_sec = max(1.5, video_duration / float(max_samples))
        num_samples = max(4, min(max_samples, int(video_duration / step_sec)))
        sample_times = [round(i * (video_duration / num_samples), 2) for i in range(num_samples)]

        landmarker = None
        try:
            landmarker = _get_behavior_landmarker()
        except Exception:
            landmarker = None

        flow_w, flow_h = 128, 72
        face_w, face_h = 384, 216

        raw_local_flow = []
        raw_total_flow = []
        raw_cuts = []
        raw_flash = []
        entries = []

        for t in sample_times:
            burst_frames_face = []
            burst_grays = []
            burst_hists = []
            burst_lums = []

            for dt in (0.0, 0.14, 0.28):
                ts = min(max(0.0, t + dt), max(0.0, video_duration - 0.05))
                cap.set(cv2.CAP_PROP_POS_MSEC, ts * 1000.0)
                ret, frame = cap.read()
                if not ret or frame is None:
                    continue
                if dt == 0.14 or not burst_frames_face:
                    burst_frames_face.append(cv2.resize(frame, (face_w, face_h), interpolation=cv2.INTER_AREA))
                tiny = cv2.resize(frame, (flow_w, flow_h), interpolation=cv2.INTER_AREA)
                g = cv2.cvtColor(tiny, cv2.COLOR_BGR2GRAY)
                hsv = cv2.cvtColor(tiny, cv2.COLOR_BGR2HSV)
                hist = cv2.calcHist([hsv], [0, 1], None, [16, 16], [0, 180, 0, 256])
                cv2.normalize(hist, hist)
                burst_grays.append(g)
                burst_hists.append(hist)
                burst_lums.append(float(np.mean(g)))

            if not burst_grays:
                continue

            # Optical flow & within-burst cut / flash analysis
            local_mags = []
            total_mags = []
            cut_vals = []
            flash_vals = []

            for k in range(len(burst_grays) - 1):
                c_val = float(cv2.compareHist(burst_hists[k], burst_hists[k + 1], cv2.HISTCMP_BHATTACHARYYA)) * 100.0
                cut_vals.append(c_val)
                lum_jump = abs(burst_lums[k + 1] - burst_lums[k])
                flash_vals.append(lum_jump)

                # Only measure optical flow between frames of the SAME shot (cut_val < 52)
                # so shot cuts never masquerade as action motion!
                if c_val < 52.0:
                    flow = cv2.calcOpticalFlowFarneback(
                        burst_grays[k], burst_grays[k + 1], None,
                        pyr_scale=0.5, levels=2, winsize=11,
                        iterations=2, poly_n=5, poly_sigma=1.1, flags=0
                    )
                    mag = np.sqrt(flow[..., 0] ** 2 + flow[..., 1] ** 2)
                    med_m = float(np.median(mag))
                    p92_m = float(np.percentile(mag, 92))
                    # Subtract bulk camera pan (median) so localized action (fights/punches/slashes) stands out!
                    local_m = max(0.0, p92_m - 0.60 * med_m)
                    local_mags.append(local_m)
                    total_mags.append(float(np.mean(mag)))

            local_flow = float(np.median(local_mags)) if local_mags else 0.0
            total_flow = float(np.median(total_mags)) if total_mags else 0.0
            cut_val = float(max(cut_vals)) if cut_vals else 0.0
            flash_val = float(max(flash_vals)) if flash_vals else 0.0

            raw_local_flow.append(local_flow)
            raw_total_flow.append(total_flow)
            raw_cuts.append(cut_val)
            raw_flash.append(flash_val)

            # Color & lighting mood (anime + live-action)
            mid_frame = burst_frames_face[-1]
            mood = cls._compute_color_mood(mid_frame)

            # MediaPipe 52-blendshape human emotion/behavior analysis
            face_count = 0
            max_face_scale = 0.0
            talking_beh = 0.0
            joy_beh = 0.0
            thrill_beh = 0.0
            intense_beh = 0.0
            sad_beh = 0.0

            if landmarker is not None:
                try:
                    rgb = cv2.cvtColor(mid_frame, cv2.COLOR_BGR2RGB)
                    mp_img = mp.Image(image_format=mp.ImageFormat.SRGB, data=rgb)
                    res = landmarker.detect(mp_img)
                    if res.face_landmarks:
                        face_count = len(res.face_landmarks)
                        for f_lm in res.face_landmarks:
                            ys = [lm.y for lm in f_lm]
                            if ys:
                                scale = max(0.0, max(ys) - min(ys))
                                if scale > max_face_scale:
                                    max_face_scale = scale

                    if res.face_blendshapes:
                        for f_bs in res.face_blendshapes:
                            bs_map = {cat.category_name: float(cat.score) for cat in f_bs}
                            jaw = _bs(bs_map, "jawOpen")
                            smile = _bs(bs_map, "mouthSmileLeft", "mouthSmileRight")
                            cheek = _bs(bs_map, "cheekSquintLeft", "cheekSquintRight")
                            brow_in_up = _bs(bs_map, "browInnerUp")
                            brow_out_up = _bs(bs_map, "browOuterUpLeft", "browOuterUpRight")
                            brow_down = _bs(bs_map, "browDownLeft", "browDownRight")
                            eye_wide = _bs(bs_map, "eyeWideLeft", "eyeWideRight")
                            frown = _bs(bs_map, "mouthFrownLeft", "mouthFrownRight")
                            lip_press = _bs(bs_map, "mouthPressLeft", "mouthPressRight", "mouthShrugLower")
                            mouth_stretch = _bs(bs_map, "mouthStretchLeft", "mouthStretchRight")
                            sneer = _bs(bs_map, "noseSneerLeft", "noseSneerRight")
                            squint = _bs(bs_map, "eyeSquintLeft", "eyeSquintRight")
                            funnel = _bs(bs_map, "mouthFunnel", "mouthPucker")
                            blink = _bs(bs_map, "eyeBlinkLeft", "eyeBlinkRight")

                            talking_beh = max(talking_beh, min(1.0, (jaw * 1.1 + funnel * 0.55 + smile * 0.2) * (1.0 - min(0.5, frown))))
                            joy_beh = max(joy_beh, min(1.0, smile * 0.95 + cheek * 0.45))
                            # Shock / fear / wide-eyed gasp (thrill)
                            thrill_beh = max(thrill_beh, min(1.0, eye_wide * 1.25 + brow_out_up * 0.75 + jaw * 0.45 * (1.0 - smile)))
                            # Fierce anger / shouting / determined intensity
                            intense_beh = max(intense_beh, min(1.0, brow_down * 1.15 + sneer * 0.65 + mouth_stretch * 0.45 + squint * 0.35 + jaw * 0.50))
                            # Sadness / sorrow / teary / heartbreak
                            sad_beh = max(sad_beh, min(1.0, brow_in_up * 0.95 + frown * 1.15 + lip_press * 0.45 + blink * 0.20 * brow_in_up))
                except Exception:
                    pass

            expr_peak = max(joy_beh, thrill_beh, intense_beh, sad_beh, talking_beh * 0.6)
            entries.append({
                "time": t,
                "face_count": face_count,
                "face_scale": round(max_face_scale * 100.0, 1),
                "talking_beh": round(talking_beh * 100.0, 1),
                "joy_beh": round(joy_beh * 100.0, 1),
                "thrill_beh": round(thrill_beh * 100.0, 1),
                "intense_beh": round(intense_beh * 100.0, 1),
                "sad_beh": round(sad_beh * 100.0, 1),
                "expression": round(expr_peak * 100.0, 1),
                "darkness": round(mood["darkness"], 1),
                "contrast": round(mood["contrast"], 1),
                "cool_mood": round(mood["cool_mood"], 1),
                "warm_mood": round(mood["warm_mood"], 1),
                "desat_mood": round(mood["desat_mood"], 1),
            })

        cap.release()
        if not entries:
            return []

        lf_scores = _hybrid_0_100(raw_local_flow, 0.8, 12.0, rel_weight=0.40)
        tf_scores = _hybrid_0_100(raw_total_flow, 0.6, 10.0, rel_weight=0.40)
        c_scores = _hybrid_0_100(raw_cuts, 8.0, 65.0, rel_weight=0.40)
        fl_scores = _hybrid_0_100(raw_flash, 8.0, 58.0, rel_weight=0.35)

        for i, ent in enumerate(entries):
            ent["local_motion"] = lf_scores[i]
            ent["motion"] = round(0.75 * lf_scores[i] + 0.25 * tf_scores[i], 1)
            ent["cut"] = c_scores[i]
            ent["flash"] = fl_scores[i]

        return entries

    @classmethod
    def analyze(
        cls,
        video_path: str,
        wav_path: Optional[str],
        video_duration: float
    ) -> Dict[str, Any]:
        """
        Runs full multimodal analysis and returns fused 5-category timeline points + top scene events:
          action, thrill, sad, intense, nice_talking.
        """
        audio_pts = cls.analyze_audio_dynamics(wav_path) if wav_path else []
        visual_pts = cls.analyze_video_behavior(video_path, video_duration)

        if not audio_pts and not visual_pts:
            return {"timeline": [], "scene_events": [], "summary": {}}

        def _nearest_audio(t: float) -> Dict[str, float]:
            if not audio_pts:
                return {
                    "energy": 40.0, "sub_bass": 30.0, "speech": 30.0,
                    "vocal_high": 25.0, "crunch": 20.0, "impact": 25.0,
                    "tension": 25.0, "riser": 20.0, "sad_audio": 25.0,
                    "centroid": 0.25, "flatness": 0.25,
                }
            idx = max(0, min(len(audio_pts) - 1, int(round(t))))
            return audio_pts[idx]

        def _nearest_visual(t: float) -> Dict[str, float]:
            if not visual_pts:
                return {
                    "local_motion": 35.0, "motion": 35.0, "cut": 20.0, "flash": 15.0,
                    "face_count": 0, "face_scale": 0.0,
                    "talking_beh": 0.0, "joy_beh": 0.0, "thrill_beh": 0.0,
                    "intense_beh": 0.0, "sad_beh": 0.0, "expression": 0.0,
                    "darkness": 30.0, "contrast": 40.0, "cool_mood": 20.0,
                    "warm_mood": 20.0, "desat_mood": 25.0,
                }
            return min(visual_pts, key=lambda v: abs(v["time"] - t))

        anchor_times = [v["time"] for v in visual_pts] if visual_pts else [a["time"] for a in audio_pts[::3]]
        is_episodic = video_duration >= 480.0
        timeline = []

        for t in anchor_times:
            a = _nearest_audio(t)
            v = _nearest_visual(t)

            face_close = min(100.0, v["face_scale"] * 2.2) if v["face_count"] > 0 else 0.0
            has_face = v["face_count"] > 0
            calm_bonus = max(0.0, 100.0 - v["motion"])

            # 1. ACTION: localized optical-flow action + percussive crunch + impact bursts + cuts + flash frames
            action_raw = (
                0.32 * v["local_motion"]
                + 0.16 * v["flash"]
                + 0.14 * v["cut"]
                + 0.18 * a["impact"]
                + 0.12 * a["crunch"]
                + 0.08 * a["energy"]
            )
            # Gently de-weight likely OP/ED music-video sequences (no speech + fast cuts in first 115s / last 105s)
            is_likely_oped = is_episodic and (t < 115.0 or t > video_duration - 105.0) and a["speech"] < 42.0 and v["cut"] >= 55.0
            if is_likely_oped:
                action_raw *= 0.72
            action_score = round(min(100.0, action_raw * 1.12), 1)

            # 2. THRILL / SUSPENSE: tension ramp + sub-bass drone + dark contrast + shock/wide-eyed reaction + sudden cut
            thrill_mood = 0.60 * v["darkness"] + 0.40 * v["contrast"]
            thrill_audio = 0.48 * a["tension"] + 0.30 * a["sub_bass"] + 0.22 * a["riser"]
            if has_face and v["thrill_beh"] >= 18.0:
                thrill_raw = 0.42 * thrill_audio + 0.26 * v["thrill_beh"] + 0.18 * thrill_mood + 0.14 * v["cut"]
            else:
                # Works on anime & distant suspense shots where no human face landmark fires
                thrill_raw = 0.50 * thrill_audio + 0.28 * thrill_mood + 0.12 * v["cut"] + 0.10 * a["impact"]
            thrill_score = round(min(100.0, thrill_raw * 1.15), 1)

            # 3. SAD / EMOTIONAL: warm harmonic music + gentle pace + cool/desaturated visual tone + sorrowful face cues
            sad_visual_mood = 0.45 * v["desat_mood"] + 0.35 * v["cool_mood"] + 0.20 * calm_bonus
            # Penalize chaotic high-impact action so fights never get labeled sad
            action_penalty = max(0.0, (v["local_motion"] - 55.0) * 0.65 + (a["crunch"] - 55.0) * 0.55 + (a["impact"] - 68.0) * 0.45)
            if has_face and v["sad_beh"] >= 16.0:
                sad_raw = 0.36 * a["sad_audio"] + 0.32 * v["sad_beh"] + 0.22 * sad_visual_mood + 0.10 * face_close
            else:
                sad_raw = 0.50 * a["sad_audio"] + 0.34 * sad_visual_mood + 0.16 * calm_bonus
            sad_score = round(max(0.0, min(100.0, sad_raw - action_penalty)), 1)

            # 4. INTENSE / CLIMAX: high vocal intensity + fierce expression + dramatic contrast/warmth + energy
            intense_visual = 0.42 * v["contrast"] + 0.33 * v["warm_mood"] + 0.25 * v["local_motion"]
            if has_face and v["intense_beh"] >= 18.0:
                intense_raw = 0.30 * a["vocal_high"] + 0.24 * a["energy"] + 0.28 * v["intense_beh"] + 0.18 * intense_visual
            else:
                intense_raw = 0.38 * a["vocal_high"] + 0.32 * a["energy"] + 0.18 * intense_visual + 0.12 * v["cut"]
            intense_score = round(min(100.0, intense_raw * 1.15), 1)

            # 5. NICE TALKING / DIALOGUE: strictly gated on speech & low chaos so suspense/impact scenes aren't mislabeled!
            low_chaos = max(0.0, 100.0 - 0.55 * v["local_motion"] - 0.45 * a["crunch"])
            speech_gate = min(1.0, max(0.0, (a["speech"] - 25.0) / 50.0))
            chaos_penalty = max(0.0, (a["impact"] - 60.0) * 0.65 + (a["sub_bass"] - 62.0) * 0.55 + (a["vocal_high"] - 68.0) * 0.50)
            if has_face:
                talking_raw = 0.40 * a["speech"] + 0.24 * face_close + 0.20 * v["talking_beh"] + 0.16 * low_chaos * speech_gate
            else:
                talking_raw = 0.55 * a["speech"] + (0.28 * low_chaos + 0.17 * calm_bonus) * speech_gate
            talking_score = round(max(0.0, min(100.0, talking_raw - chaos_penalty)), 1)

            scores = {
                "action": action_score,
                "thrill": thrill_score,
                "sad": sad_score,
                "intense": intense_score,
                "nice_talking": talking_score,
            }
            dom = max(scores, key=scores.get)

            beh_tags = []
            if v["local_motion"] >= 62:
                beh_tags.append("localized fast action")
            if v["flash"] >= 58:
                beh_tags.append("explosion/impact flash")
            if v["cut"] >= 65:
                beh_tags.append("rapid camera cuts")
            if a["crunch"] >= 62 or a["impact"] >= 68:
                beh_tags.append("audio impact/hits")
            if a["tension"] >= 62 or a["riser"] >= 62:
                beh_tags.append("suspense build-up/drop")
            if a["sub_bass"] >= 62:
                beh_tags.append("sub-bass tension")
            if v["darkness"] >= 62 and v["contrast"] >= 52:
                beh_tags.append("dark suspense lighting")
            if v["thrill_beh"] >= 28:
                beh_tags.append("shocked/wide-eyed reaction")
            if v["sad_beh"] >= 24:
                beh_tags.append("sorrowful/emotional expression")
            if a["sad_audio"] >= 62:
                beh_tags.append("soft emotional music/voice")
            if v["cool_mood"] >= 52 or v["desat_mood"] >= 62:
                beh_tags.append("melancholic/cool tone")
            if v["intense_beh"] >= 28:
                beh_tags.append("intense/fierce expression")
            if a["vocal_high"] >= 65:
                beh_tags.append("high-intensity voice/scream")
            if v["joy_beh"] >= 32:
                beh_tags.append("smiling/laughing")
            if v["talking_beh"] >= 30 and has_face:
                beh_tags.append("active speech")
            if is_likely_oped:
                beh_tags.append("possible OP/ED")

            timeline.append({
                "time": t,
                "action_score": action_score,
                "thrill_score": thrill_score,
                "sad_score": sad_score,
                "intense_score": intense_score,
                "talking_score": talking_score,
                "dominant": dom,
                "peak_score": scores[dom],
                "face_count": v["face_count"],
                "behavior_tags": beh_tags,
                "energy": a["energy"],
                "sub_bass": a["sub_bass"],
                "speech": a["speech"],
                "vocal_high": a["vocal_high"],
                "crunch": a["crunch"],
                "impact": a["impact"],
                "tension": a["tension"],
                "sad_audio": a["sad_audio"],
                "motion": v["motion"],
                "local_motion": v["local_motion"],
                "cut": v["cut"],
                "flash": v["flash"],
                "expression": v["expression"],
                "is_likely_oped": is_likely_oped,
            })

        top_events = sorted(timeline, key=lambda x: x["peak_score"], reverse=True)[:50]
        top_events.sort(key=lambda x: x["time"])

        counts = {"action": 0, "thrill": 0, "sad": 0, "intense": 0, "nice_talking": 0}
        for p in timeline:
            counts[p["dominant"]] += 1

        return {
            "timeline": timeline,
            "scene_events": top_events,
            "summary": {
                "samples": len(timeline),
                "dominant_counts": counts,
                "has_visual": len(visual_pts) > 0,
                "has_audio": len(audio_pts) > 0,
            }
        }
