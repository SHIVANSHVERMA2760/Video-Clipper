import json
import os
import re
import math
import time
import uuid
from typing import Dict, Any, List, Optional, Tuple
from google import genai
from google.genai import types
from config import settings


class ViralClipCurator:
    """Stage 3: Full-Timeline AI Viral Clip Detection & Smart Beat Curation."""

    VALID_CONTENT_TYPES = {"gaming", "movie", "web_series", "anime"}
    VALID_MOMENT_TYPES = {
        "combat_action", "crucial_dialogue",
        "iconic_scene", "emotional_dialogue", "action_climax",
        "twist_reveal", "anime_hype", "funny_reaction",
        "nice_talking", "intense_scene", "thrill_scene", "sad_scene"
    }
    CONTENT_PROFILES = {
        "movie": {
            "role": "Hollywood & Bollywood viral movie clip editor",
            "label": "Movie / Cinema",
            "clip_range": "14-20s iconic quotes/twists OR 30-55s dramatic/action scenes",
            "criteria": """1. **Iconic & Goosebumps Scenes** (`moment_type: "iconic_scene"`): Epic entrances, reveals, unforgettable lines, climactic standoffs, or awe-inspiring moments. Use `recommended_edit_style: "dramatic_gold"` or `"cinema_letterbox"`.
2. **Emotional & Powerful Dialogue** (`moment_type: "emotional_dialogue"`): Tear-jerking monologues, heartbreaks, sacrifices, intense confrontations, or hard-hitting quotes. Use `recommended_edit_style: "cinema_letterbox"` or `"classic_white"`.
3. **Action Climax** (`moment_type: "action_climax"`): Car chases, shootouts, explosions, fight choreography, or life-or-death escapes. Use `recommended_edit_style: "dramatic_gold"` or `"dynamic_zoom_bold"`.
4. **Plot Twist / Shock Reveal** (`moment_type: "twist_reveal"`): Betrayals, shocking endings, secret identities, or mind-bending reveals. Use `recommended_edit_style: "highlight_yellow"` or `"dramatic_gold"`.""",
            "default_style": "cinema_letterbox",
            "default_moment": "iconic_scene",
            "default_hashtags": "#Shorts, #MovieClips, #Cinema, #Movies, #Film",
            "max_beat_sec": 55.0,
        },
        "web_series": {
            "role": "binge-worthy TV & web series Shorts editor (Netflix/Prime/HBO style)",
            "label": "Web Series / TV Show",
            "clip_range": "14-20s cold-open hooks/roasts OR 28-52s tense dialogue/cliffhangers",
            "criteria": """1. **Plot Twist & Cliffhangers** (`moment_type: "twist_reveal"`): Episode-ending twists, shocking betrayals, secret reveals, or high-tension cold opens. Use `recommended_edit_style: "netflix_bold"` or `"dramatic_gold"`.
2. **Power Dialogue & Comebacks** (`moment_type: "emotional_dialogue"`): Heated arguments, cold threats, genius plans, mic-drop quotes, or emotional breakdowns. Use `recommended_edit_style: "netflix_bold"` or `"classic_white"`.
3. **Action & Standoffs** (`moment_type: "action_climax"`): Intense chases, fights, escapes, raids, or suspenseful confrontations. Use `recommended_edit_style: "dramatic_gold"` or `"tiktok_style"`.
4. **Funny Banter & Reactions** (`moment_type: "funny_reaction"`): Sharp comedy, sarcastic roasts, awkward moments, or viral character banter. Use `recommended_edit_style: "tiktok_style"` or `"highlight_yellow"`.""",
            "default_style": "netflix_bold",
            "default_moment": "twist_reveal",
            "default_hashtags": "#Shorts, #WebSeries, #TVClips, #Series, #BingeWatch",
            "max_beat_sec": 52.0,
        },
        "anime": {
            "role": "viral anime Shorts & sakuga edit curator",
            "label": "Anime",
            "clip_range": "14-20s cold hype/power-up drops OR 25-45s fight climaxes/emotional speeches",
            "criteria": """1. **Hype & Power-Up Moments** (`moment_type: "anime_hype"`): Transformations, awakenings, Bankai/Domain Expansion/Gear/Jutsu drops, cold aura entrances, or villain goosebumps moments. Use `recommended_edit_style: "anime_subs"` or `"purple_glow"`.
2. **Sakuga Fight & Action Climax** (`moment_type: "action_climax"`): Intense fight sequences, final attacks, sword clashes, explosions, dodges, or team combos. Use `recommended_edit_style: "neon_green"` or `"viral_word"`.
3. **Emotional Speeches & Backstory** (`moment_type: "emotional_dialogue"`): Tears, vows, sacrifices, inspiring speeches, or heartbreaking farewells. Use `recommended_edit_style: "anime_subs"` or `"cinema_letterbox"`.
4. **Plot Twist & Betrayal** (`moment_type: "twist_reveal"`): Shocking betrayals, villain reveals, or jaw-dropping episode cliffhangers. Use `recommended_edit_style: "purple_glow"` or `"anime_subs"`.
5. **Funny Anime Reactions** (`moment_type: "funny_reaction"`): Comedic timing, freakouts, or hilarious character moments. Use `recommended_edit_style: "tiktok_style"`.""",
            "default_style": "anime_subs",
            "default_moment": "anime_hype",
            "default_hashtags": "#Shorts, #Anime, #AnimeEdits, #AnimeMoments, #Otaku",
            "max_beat_sec": 45.0,
        },
    }

    @staticmethod
    def _format_behavior_events(scene_data: Optional[Dict[str, Any]], start: float = 0.0, end: float = 1e9, limit: int = 25) -> str:
        events = (scene_data or {}).get("scene_events") or []
        filtered = [e for e in events if start <= e["time"] <= end]
        if not filtered:
            return ""
        top = sorted(filtered, key=lambda x: x.get("peak_score", 0), reverse=True)[:limit]
        top.sort(key=lambda x: x["time"])
        parts = []
        for e in top:
            tags = ", ".join(e.get("behavior_tags", [])[:2])
            parts.append(f"({e['time']:.0f}s {e['dominant'].upper()}:{e['peak_score']:.0f}{' ' + tags if tags else ''})")
        return "; ".join(parts)

    @staticmethod
    def detect_viral_clips(
        transcript_data: Dict[str, Any],
        video_duration: float,
        api_key: Optional[str] = None,
        target_clip_count: int = 30,
        content_type: str = "gaming",
        content_title: str = "",
        clip_duration_mode: str = "auto_mix",
        scene_data: Optional[Dict[str, Any]] = None,
        log_fn=None
    ) -> List[Dict[str, Any]]:
        """
        Scans the ENTIRE video timeline (from 0s to video_duration, including 2-3+ hour movies/VODs)
        using Gemini 2.5 Flash Map-Reduce when configured, or the Intelligent Local Beat Engine
        as a smart autonomous fallback. Fuses visual motion, camera cuts, audio dynamics, and
        MediaPipe human facial behavior (action, nice talking, intense, thrill).
        """
        c_type = (content_type or "gaming").lower()
        if c_type not in ViralClipCurator.VALID_CONTENT_TYPES:
            c_type = "gaming"
        c_title = (content_title or "").strip()
        d_mode = (clip_duration_mode or "auto_mix").lower()
        if d_mode not in ("auto_mix", "15s", "30-45s", "60-120s"):
            d_mode = "auto_mix"

        key = api_key or settings.GEMINI_API_KEY or os.environ.get("GEMINI_API_KEY", "")

        if key and len(key.strip()) > 10:
            try:
                return ViralClipCurator._detect_with_gemini(
                    transcript_data, video_duration, key.strip(), target_clip_count, c_type, c_title, d_mode, scene_data
                )
            except Exception as e:
                print(f"[ViralClipCurator] Gemini API error: {e}. Falling back to Intelligent Local Beat Engine.")
                return ViralClipCurator._fallback_heuristic_detection(
                    transcript_data, video_duration, f"Gemini Error: {str(e)}", target_clip_count, c_type, c_title, d_mode, scene_data
                )

        print(f"[ViralClipCurator] Running Local Multimodal Behavior & Beat Engine ({c_type}, dur={d_mode}) across full {video_duration:.1f}s video for {target_clip_count} clips.")
        candidates = ViralClipCurator._fallback_heuristic_detection(
            transcript_data,
            video_duration,
            f"Autonomous local multimodal behavior & energy analysis ({c_type})",
            target_clip_count,
            c_type,
            c_title,
            d_mode,
            scene_data
        )

        # Refine scores, titles & hook reasons with local Qwen2.5-3B-Instruct GGUF if installed
        try:
            from pipeline.local_llm import is_local_llm_available, LocalLLMCurator, get_local_model_path
            model_p = get_local_model_path()
            if is_local_llm_available() and candidates:
                m_name = model_p.name if model_p else "local-gguf"
                msg = f"Stage 3: Refining {len(candidates)} clips offline with local LLM ({m_name})..."
                print(f"[ViralClipCurator] {msg}")
                if log_fn:
                    log_fn(msg, "INFO")
                candidates = LocalLLMCurator.curate_candidates(
                    candidates=candidates,
                    transcript_segments=transcript_data.get("segments", []),
                    content_type=c_type,
                    content_title=c_title,
                    log_fn=log_fn,
                )
            elif log_fn:
                log_fn(f"Stage 3: Local LLM skipped (available={is_local_llm_available()}, model={bool(model_p)}).", "WARNING")
        except Exception as llm_err:
            err_msg = f"Stage 3: Local LLM refinement failed ({llm_err}); keeping multimodal beat selections."
            print(f"[ViralClipCurator] {err_msg}")
            if log_fn:
                try:
                    log_fn(err_msg, "WARNING")
                except Exception:
                    pass

        return candidates

    @staticmethod
    def _chunk_segments(segments: List[Dict[str, Any]], chunk_seconds: float = 480.0) -> List[List[Dict[str, Any]]]:
        """Splits transcript segments into 8-minute chunks covering the entire timeline."""
        if not segments:
            return []
        chunks = []
        current_chunk = []
        chunk_start = segments[0]["start"]

        for s in segments:
            current_chunk.append(s)
            if (s["end"] - chunk_start) >= chunk_seconds:
                chunks.append(current_chunk)
                current_chunk = []
                chunk_start = s["end"]

        if current_chunk:
            chunks.append(current_chunk)
        return chunks

    @staticmethod
    def _stratified_select(
        candidates: List[Dict[str, Any]],
        video_duration: float,
        target_count: int
    ) -> List[Dict[str, Any]]:
        """
        Ensures clips are picked across the ENTIRE video timeline (0% -> 100%),
        never clustering everything in the first 10-15 minutes of a 2-3 hour video.
        """
        if not candidates or video_duration <= 0:
            return candidates[:target_count]

        num_buckets = min(16, max(4, target_count // 2))
        bucket_len = video_duration / float(num_buckets)
        min_gap = max(12.0, video_duration / max(1.0, target_count * 1.6))

        buckets: List[List[Dict[str, Any]]] = [[] for _ in range(num_buckets)]
        for c in candidates:
            b_idx = min(num_buckets - 1, max(0, int(c["start_time"] / max(1.0, bucket_len))))
            buckets[b_idx].append(c)

        for b in buckets:
            b.sort(key=lambda x: x.get("virality_score", 0), reverse=True)

        selected: List[Dict[str, Any]] = []
        seen_starts: List[float] = []

        # Pass 1: Round-robin across ALL timeline buckets so every part of a 2-3h video is represented
        round_idx = 0
        while len(selected) < target_count:
            added_in_round = False
            for b in buckets:
                if round_idx < len(b):
                    cand = b[round_idx]
                    if not any(abs(cand["start_time"] - st) < min_gap for st in seen_starts):
                        selected.append(cand)
                        seen_starts.append(cand["start_time"])
                        added_in_round = True
                        if len(selected) >= target_count:
                            break
            if not added_in_round and round_idx >= max((len(b) for b in buckets), default=0):
                break
            round_idx += 1

        # Pass 2: If still under target_count, relax spacing slightly and fill from highest global scores
        if len(selected) < target_count:
            global_sorted = sorted(candidates, key=lambda x: x.get("virality_score", 0), reverse=True)
            relaxed_gap = max(6.0, min_gap * 0.45)
            for cand in global_sorted:
                if cand in selected:
                    continue
                if any(abs(cand["start_time"] - st) < relaxed_gap for st in seen_starts):
                    continue
                selected.append(cand)
                seen_starts.append(cand["start_time"])
                if len(selected) >= target_count:
                    break

        return selected

    @staticmethod
    def _detect_with_gemini(
        transcript_data: Dict[str, Any],
        video_duration: float,
        api_key: str,
        target_clip_count: int = 30,
        content_type: str = "gaming",
        content_title: str = "",
        clip_duration_mode: str = "auto_mix",
        scene_data: Optional[Dict[str, Any]] = None
    ) -> List[Dict[str, Any]]:
        client = genai.Client(api_key=api_key)
        all_segments = transcript_data.get("segments", [])
        profile = ViralClipCurator.CONTENT_PROFILES.get(content_type)
        title_line = f'SOURCE TITLE: "{content_title}" ({profile["label"]})\n' if (profile and content_title) else ""
        dur_override = {
            "15s": "14-20s micro-clips ONLY",
            "30-45s": "28-50s standard Shorts ONLY",
            "60-120s": "60-120s (1 to 2 minute) extended complete scenes/fights/story clips ONLY"
        }.get(clip_duration_mode)
        clip_range_text = dur_override or (
            f"{profile['clip_range']} OR 60-120s extended scenes" if profile else "14-18s micro-clips, 28-45s shorts, OR 60-120s extended clips"
        )

        # Long video (>15 mins or >200 segments): Full-timeline Map-Reduce across ALL chunks
        if video_duration > 900.0 or len(all_segments) > 200:
            chunks = ViralClipCurator._chunk_segments(all_segments, chunk_seconds=480.0)
            collected_candidates: List[Dict[str, Any]] = []
            clips_per_chunk = max(3, math.ceil((target_clip_count * 1.4) / max(1, len(chunks))))

            for idx, chunk in enumerate(chunks):
                chunk_dur = chunk[-1]["end"] - chunk[0]["start"] if chunk else 480.0
                chunk_text = "\n".join([f"[{s['start']:.1f}s - {s['end']:.1f}s]: {s['text']}" for s in chunk])

                c_start, c_end = chunk[0]["start"], chunk[-1]["end"]
                c_spikes = [s for s in transcript_data.get("energy_spikes", []) if c_start <= s["start"] <= c_end]
                c_spikes_top = sorted(c_spikes, key=lambda x: x["energy_score"], reverse=True)[:15]
                spikes_summary = ", ".join([f"({s['start']}s-{s['end']}s, score:{s['energy_score']})" for s in c_spikes_top])
                beh_summary = ViralClipCurator._format_behavior_events(scene_data, c_start, c_end, limit=18)
                beh_line = f"HUMAN BEHAVIOR & VISUAL SCENE SIGNALS (action motion, cuts, facial expressions, speech):\n{beh_summary}\n" if beh_summary else ""

                if profile:
                    chunk_prompt = f"""
You are an elite {profile['role']}. Analyze this chapter ({idx+1}/{len(chunks)}) of a full {video_duration/60:.1f}-minute {profile['label']}.
{title_line}Identify the MOST unforgettable, viral-worthy scenes and TRIM out boring lead-in or dead air so each clip starts cleanly on the hook/dialogue and ends on the punchline/payoff/climax.

SEGMENT TIMESTAMPS: {c_start:.1f}s to {c_end:.1f}s (Duration: {chunk_dur:.1f}s)
AUDIO ENERGY SPIKES (music swells, screams, fights, explosions, emotional peaks): {spikes_summary if spikes_summary else "Normal audio levels"}
{beh_line}TRANSCRIPT / SUBTITLES:
{chunk_text}

Extract {clips_per_chunk} high-retention clips ({clip_range_text}) using these criteria:
{profile['criteria']}

Make sure `youtube_title` feels like a real viral {profile['label']} Short (mention "{content_title}" if provided) and ends with `#Shorts`.
Use relevant hashtags like `{profile['default_hashtags']}`.
Return ONLY a JSON array of objects with keys: start_time, end_time, duration_category, moment_type, virality_score, is_best_pick, hook_reason, recommended_edit_style, youtube_title, youtube_description, hashtags.
"""
                else:
                    chunk_prompt = f"""
You are an elite viral video editor. Analyze this chapter ({idx+1}/{len(chunks)}) of a full {video_duration/60:.1f}-minute video.
Identify which moments are genuinely important (high-stakes hooks, combat/action climaxes, crucial dialogue, plot twists, funny/shocking reactions) and TRIM out boring lead-in or dead air so each clip starts right on the hook and ends cleanly on the payoff.

SEGMENT TIMESTAMPS: {c_start:.1f}s to {c_end:.1f}s (Duration: {chunk_dur:.1f}s)
AUDIO ENERGY SPIKES: {spikes_summary if spikes_summary else "Normal audio levels"}
TRANSCRIPT:
{chunk_text}

Extract {clips_per_chunk} high-retention clips ({clip_range_text}) focusing on:
1. Combat, action, shooting, aim, clutch moments (`moment_type: "combat_action"`)
2. Crucial, high-stakes dialogue, secrets, plot twists (`moment_type: "crucial_dialogue"`)

Return ONLY a JSON array of objects with keys: start_time, end_time, duration_category, moment_type, virality_score, is_best_pick, hook_reason, recommended_edit_style, youtube_title, youtube_description, hashtags.
"""
                for attempt in range(2):
                    try:
                        res = client.models.generate_content(
                            model="gemini-2.5-flash",
                            contents=chunk_prompt,
                            config=types.GenerateContentConfig(temperature=0.4, response_mime_type="application/json")
                        )
                        raw = res.text.strip()
                        if raw.startswith("```json"): raw = raw[7:]
                        if raw.startswith("```"): raw = raw[3:]
                        if raw.endswith("```"): raw = raw[:-3]
                        parsed = json.loads(raw.strip())
                        if isinstance(parsed, list):
                            collected_candidates.extend(parsed)
                        break
                    except Exception as ce:
                        if attempt == 0:
                            time.sleep(2.0)
                        else:
                            print(f"[ViralClipCurator] Chunk {idx+1}/{len(chunks)} skipped after retry: {ce}")

                if idx < len(chunks) - 1:
                    time.sleep(1.0)

            if collected_candidates:
                normalized = ViralClipCurator._normalize_clips(collected_candidates, video_duration, content_type, clip_duration_mode)
                stratified = ViralClipCurator._stratified_select(normalized, video_duration, target_clip_count)
                return ViralClipCurator._ensure_single_best_pick(stratified)

        # Standard single prompt for shorter videos (<= 15 mins)
        segments_summary = [f"[{s['start']:.1f}s - {s['end']:.1f}s]: {s['text']}" for s in all_segments]
        transcript_text = "\n".join(segments_summary)
        if len(transcript_text) > 180000:
            transcript_text = transcript_text[:180000] + "\n...[Transcript continues]..."

        energy_spikes = transcript_data.get("energy_spikes", [])
        top_spikes = sorted(energy_spikes, key=lambda x: x["energy_score"], reverse=True)[:30]
        spikes_summary = ", ".join([f"({s['start']}s-{s['end']}s, score:{s['energy_score']})" for s in top_spikes])
        global_beh = ViralClipCurator._format_behavior_events(scene_data, 0.0, video_duration, limit=30)
        global_beh_line = f"\nHUMAN BEHAVIOR & VISUAL SCENE SIGNALS (motion, cuts, facial expressions, talking, shock/thrill):\n{global_beh}\n" if global_beh else ""

        if profile:
            prompt = f"""
You are a world-class {profile['role']}.
{title_line}Analyze the FULL transcript/subtitles, audio energy spikes, and human-behavior/visual signals below, judge which scenes are genuinely iconic/action/nice-talking/intense/thrill vs filler, and extract the highest-retention Short clips distributed across the entire timeline.

VIDEO TOTAL DURATION: {video_duration:.1f} seconds.

AUDIO ENERGY SPIKES (music swells, screams, explosions, fights, emotional peaks):
{spikes_summary if spikes_summary else "Even audio distribution across video."}{global_beh_line}

TRANSCRIPT / SUBTITLES WITH EXACT TIMESTAMPS:
{transcript_text}

CRITICAL {profile['label'].upper()} CLIPPING CRITERIA:
{profile['criteria']}

CLIP SPECIFICATIONS:
1. Extract BOTH short hype cuts and complete story beats ({profile['clip_range']}).
2. Provide AT LEAST {target_clip_count} top candidate clips distributed across the ENTIRE timeline (0s to {video_duration:.1f}s).
3. Choose exactly ONE clip as the #1 best pick (`is_best_pick: true`) based on strongest first-3-second hook retention, emotional punch, and rewatchability.
4. Each clip must have a catchy `youtube_title` ending with `#Shorts`, a compelling `youtube_description`, and 3-5 relevant `hashtags` (e.g. `{profile['default_hashtags']}`).
5. `virality_score` must be an integer from 1 to 100.

Return ONLY a valid JSON array with keys: start_time, end_time, duration_category, moment_type, virality_score, is_best_pick, hook_reason, recommended_edit_style, youtube_title, youtube_description, hashtags.
"""
        else:
            prompt = f"""
You are a world-class YouTube Shorts viral video editor and content strategist.
Your task is to analyze the FULL video transcript and audio energy spikes below, judge which moments are genuinely important vs filler, and extract the highest-engagement vertical Short clips distributed across the entire timeline.

VIDEO TOTAL DURATION: {video_duration:.1f} seconds.

AUDIO ENERGY SPIKES (peaks in volume, gunshots, explosions, shouting, excitement):
{spikes_summary if spikes_summary else "Even audio distribution across video."}

TRANSCRIPT WITH EXACT TIMESTAMPS:
{transcript_text}

CRITICAL USER CRITERIA (PRIORITIZE THESE TWO TYPES OF CUTS):
1. **Combat & Action Sequences** (`moment_type: "combat_action"`):
   - Moments where active fighting, shooting, gunplay, aiming, sniping, explosions, boss battles, or intense combat callouts occur.
   - Set `recommended_edit_style: "gaming_action_focus"` or `"dynamic_zoom_bold"`.
2. **Crucial High-Stakes Dialogue** (`moment_type: "crucial_dialogue"`):
   - Moments where very important discussion, serious talk, plot twists, major revelations, critical secrets, or intense verbal confrontation occurs.
   - Set `recommended_edit_style: "clean_podcast_split"` or `"dynamic_zoom_bold"`.

CLIP SPECIFICATIONS:
1. Identify BOTH:
   - **Micro-clips**: 14.0 to 18.0 seconds duration. High-impact punchlines, sudden twists, shocking statements, intense reactions, or shooting/aiming action.
   - **Standard Shorts**: 28.0 to 45.0 seconds duration. Complete mini-narratives, satisfying explanations, high-tension combat sequences, or storytelling.
2. Provide AT LEAST {target_clip_count} top candidate clips distributed across the ENTIRE timeline (0s to {video_duration:.1f}s).
3. Automatically choose exactly ONE clip as the #1 best pick across all candidates (`is_best_pick: true`) based on strongest first-3-second hook retention and pacing.
4. Each clip must have an engaging `youtube_title` ending with `#Shorts`, a compelling `youtube_description`, and 3-5 relevant `hashtags`.
5. `virality_score` must be an integer from 1 to 100 based on hook strength, emotional response, and rewatchability.

Return ONLY a valid JSON array matching this schema:
[
  {{
    "start_time": 12.5,
    "end_time": 27.5,
    "duration_category": "15s",
    "moment_type": "combat_action",
    "virality_score": 96,
    "is_best_pick": true,
    "hook_reason": "High-intensity shooting and aiming sequence with sudden combat climax.",
    "recommended_edit_style": "gaming_action_focus",
    "youtube_title": "Clean Snipe & Combat Climax! #Shorts",
    "youtube_description": "Insane shooting and combat moment. #Shorts #Gaming #Action",
    "hashtags": "#Shorts, #Gaming, #Action"
  }}
]
"""

        response = client.models.generate_content(
            model="gemini-2.5-flash",
            contents=prompt,
            config=types.GenerateContentConfig(
                temperature=0.4,
                response_mime_type="application/json"
            )
        )

        raw_json = response.text.strip()
        if raw_json.startswith("```json"): raw_json = raw_json[7:]
        if raw_json.startswith("```"): raw_json = raw_json[3:]
        if raw_json.endswith("```"): raw_json = raw_json[:-3]

        candidates = json.loads(raw_json.strip())
        normalized = ViralClipCurator._normalize_clips(candidates, video_duration, content_type, clip_duration_mode)
        stratified = ViralClipCurator._stratified_select(normalized, video_duration, target_clip_count)
        return ViralClipCurator._ensure_single_best_pick(stratified)

    @staticmethod
    def _build_narrative_beats(
        segments: List[Dict[str, Any]],
        video_duration: float,
        max_beat_sec: float = 42.0,
        clip_duration_mode: str = "auto_mix"
    ) -> List[Dict[str, Any]]:
        """
        Groups adjacent transcript segments into natural story/action beats
        strictly honoring clip_duration_mode ('15s', '30-45s', '60-120s', or 'auto_mix').
        """
        if not segments:
            return []

        d_mode = (clip_duration_mode or "auto_mix").lower()
        if d_mode == "60-120s":
            min_dur = 60.0
            max_dur = 120.0
            pause_break = 6.0
        elif d_mode == "30-45s":
            min_dur = 28.0
            max_dur = 50.0
            pause_break = 2.5
        elif d_mode == "15s":
            min_dur = 12.0
            max_dur = 20.0
            pause_break = 1.5
        else:
            min_dur = 12.0
            max_dur = max(42.0, max_beat_sec)
            pause_break = 2.5

        beats: List[Dict[str, Any]] = []
        n = len(segments)
        i = 0

        while i < n:
            beat_start = segments[i]["start"]
            beat_segs = [segments[i]]
            j = i + 1

            while j < n:
                prev_seg = segments[j - 1]
                cur_seg = segments[j]
                gap = cur_seg["start"] - prev_seg["end"]
                span = cur_seg["end"] - beat_start

                # Strictly avoid breaking early in 60-120s / 30-45s modes!
                if span > max_dur:
                    break
                if d_mode != "auto_mix":
                    if gap >= pause_break and span >= min_dur:
                        break
                else:
                    if gap >= 1.8 and span >= 14.0 and (i % 3 == 0):
                        break
                    if gap >= 3.5 and span >= 32.0 and (i % 3 == 1):
                        break
                    if gap >= 6.0 and span >= 65.0:
                        break

                beat_segs.append(cur_seg)
                j += 1

                # Only emit 15s micro-beats when allowed ('15s' or 'auto_mix')
                if d_mode in ("15s", "auto_mix") and 14.0 <= span <= 19.0 and cur_seg["text"].strip().endswith((".", "!", "?")):
                    if d_mode == "15s" or (i % 3 == 0):
                        beats.append({
                            "start": beat_start,
                            "end": min(video_duration, cur_seg["end"] + 0.4),
                            "segments": list(beat_segs),
                            "category": "15s"
                        })
                # In auto_mix, also emit a crisp 60-120s extended arc when span crosses 75s on a sentence end
                if d_mode == "auto_mix" and 68.0 <= span <= 115.0 and cur_seg["text"].strip().endswith((".", "!", "?")):
                    beats.append({
                        "start": beat_start,
                        "end": min(video_duration, cur_seg["end"] + 0.5),
                        "segments": list(beat_segs),
                        "category": "60-120s"
                    })

            beat_end = min(video_duration, beat_segs[-1]["end"] + 0.5)
            dur = beat_end - beat_start

            # Enforce minimum duration for strict modes by extending cleanly within video bounds
            if d_mode == "60-120s" and video_duration >= 60.0 and dur < 60.0:
                beat_end = min(video_duration, beat_start + 75.0)
                if beat_end - beat_start < 60.0:
                    beat_start = max(0.0, beat_end - 75.0)
                dur = beat_end - beat_start
            elif d_mode == "30-45s" and video_duration >= 30.0 and dur < 28.0:
                beat_end = min(video_duration, beat_start + 38.0)
                if beat_end - beat_start < 28.0:
                    beat_start = max(0.0, beat_end - 38.0)
                dur = beat_end - beat_start

            if dur >= 12.0:
                cat = "15s" if dur <= 20.0 else ("30-45s" if dur <= 55.0 else ("60-120s" if dur <= 125.0 else "120s+"))
                beats.append({
                    "start": beat_start,
                    "end": beat_end,
                    "segments": beat_segs,
                    "category": cat
                })
            elif dur >= 5.0 and beat_start + 15.0 <= video_duration and d_mode in ("15s", "auto_mix"):
                beats.append({
                    "start": beat_start,
                    "end": min(video_duration, beat_start + 15.0),
                    "segments": beat_segs,
                    "category": "15s"
                })

            # Advance cleanly without collapsing long beats into overlapping micro-slices
            if d_mode == "60-120s":
                i = max(i + 1, j - max(1, len(beat_segs) // 4))
            else:
                i = max(i + 1, i + max(1, len(beat_segs) // 2))

        return beats

    @staticmethod
    def _fallback_heuristic_detection(
        transcript_data: Dict[str, Any],
        video_duration: float,
        reason_note: str = "",
        target_count: int = 30,
        content_type: str = "gaming",
        content_title: str = "",
        clip_duration_mode: str = "auto_mix",
        scene_data: Optional[Dict[str, Any]] = None
    ) -> List[Dict[str, Any]]:
        """
        Autonomous Local Thinking Engine:
        Scans the FULL 2-3+ hour timeline, segments speech into natural beats,
        evaluates hook strength + audio energy contrast + speech-rate bursts + payoff,
        and guarantees full-timeline representation from start to finish.
        Tailored for 'gaming', 'movie', 'web_series', and 'anime'.
        """
        segments = transcript_data.get("segments", [])
        energy_spikes = transcript_data.get("energy_spikes", [])
        profile = ViralClipCurator.CONTENT_PROFILES.get(content_type)
        is_media = profile is not None
        if clip_duration_mode == "60-120s":
            max_beat = 118.0
        elif clip_duration_mode == "15s":
            max_beat = 20.0
        elif clip_duration_mode == "30-45s":
            max_beat = 50.0
        else:
            max_beat = max(90.0, profile["max_beat_sec"]) if profile else 90.0
        title_tag = f"{content_title} - " if content_title else ""

        COMBAT_KEYWORDS = {
            "shoot", "shot", "gun", "fire", "aim", "aiming", "kill", "fight", "fighting",
            "sniper", "hit", "enemy", "reload", "dead", "headshot", "grenade", "danger",
            "target", "cover", "attack", "punch", "blast", "destroy", "brawl", "clash",
            "dodge", "weapon", "bullet", "boss", "strike", "behind you", "watch out",
            "clutch", "one hp", "knocked", "revive", "rush", "push", "maaro", "goli", "banda",
            "explode", "chase", "run", "jump", "bomb", "sword", "slash", "police", "escape"
        }
        DIALOGUE_KEYWORDS = {
            "listen", "important", "secret", "truth", "why", "believe", "never", "always",
            "plan", "promise", "betray", "remember", "understand", "reason", "mystery",
            "conspiracy", "decision", "choice", "warn", "tell me", "actually", "wait",
            "bro", "bhai", "suno", "dekho", "kya", "kyun", "sach", "crazy", "insane", "no way",
            "love", "sorry", "goodbye", "forgive", "cry", "tears", "family", "father", "mother",
            "sacrifice", "revenge", "badla", "pyaar", "dhoka", "zindagi", "maa", "maut", "deal", "evidence"
        }
        TWIST_KEYWORDS = {
            "twist", "betrayed", "traitor", "secret", "lying", "lied", "killer", "identity",
            "impossible", "all along", "never told", "truth is", "dead", "alive", "trap",
            "setup", "double cross", "who are you", "really are", "shocked", "no way"
        }
        SAD_EMOTION_KEYWORDS = {
            "cry", "crying", "tears", "sorry", "forgive", "goodbye", "miss you", "gone",
            "died", "death", "lost", "broken", "heartbreak", "alone", "regret", "pain",
            "hurt", "funeral", "leaving", "never come back", "promise me", "last time",
            "hurt so much", "i loved", "it hurts", "sayonara", "gomen", "namida", "kanashii",
            "rona", "ro raha", "ansu", "dukhi", "alvida", "maaf", "khoya", "mar gaya",
            "yaad", "akela", "dard", "dil toot", "bichad"
        }
        THRILL_KEYWORDS = {
            "hide", "quiet", "shh", "someone", "behind", "shadow", "footsteps", "trap",
            "blood", "murder", "killer", "stalk", "dont move", "don't move", "panic",
            "fear", "scared", "afraid", "scream", "monster", "warning", "run away",
            "dar", "khoon", "bhaag", "chup", "kaun", "khatra", "bachao", "darr"
        }
        ANIME_HYPE_KEYWORDS = {
            "bankai", "domain", "expansion", "jutsu", "chakra", "titan", "gear", "demon",
            "power", "stronger", "awakening", "transform", "limit", "surpass", "protect",
            "promise", "vow", "senpai", "sensei", "nani", "baka", "yamero", "tatakae",
            "shine", "omae", "monster", "god", "king", "curse", "soul", "breathing",
            "technique", "final", "ultimate", "destroy", "kill you", "never forgive"
        }
        FUNNY_KEYWORDS = {
            "haha", "laugh", "idiot", "stupid", "shut up", "seriously", "kidding", "joke",
            "weird", "awkward", "dude", "relax", "calm down", "are you crazy", "pagal"
        }
        HOOK_STARTERS = {
            "why", "how", "what", "wait", "listen", "look", "watch", "stop", "bro",
            "no way", "oh my god", "wtf", "arey", "bhai", "dekho", "suno", "kya", "nani", "hey"
        }

        default_style = profile["default_style"] if profile else "gaming_action_focus"
        default_moment = profile["default_moment"] if profile else "combat_action"
        default_tags = profile["default_hashtags"] if profile else "#Shorts, #Gaming, #Action"

        # Pure gameplay / silent/foreign-audio fallback: scan energy spikes across full timeline
        def _pick_target_dur(idx_val: int) -> Tuple[float, str]:
            if clip_duration_mode == "15s":
                return 16.0, "15s"
            if clip_duration_mode == "30-45s":
                return 38.0, "30-45s"
            if clip_duration_mode == "60-120s":
                return (75.0 if idx_val % 2 == 0 else 105.0), "60-120s"
            mod = idx_val % 3
            if mod == 0:
                return 15.0, "15s"
            if mod == 1:
                return 36.0, "30-45s"
            return 85.0, "60-120s"

        scene_timeline = (scene_data or {}).get("timeline") or []

        def _window_behavior_stats(st_t: float, end_t: float) -> Dict[str, Any]:
            pts = [p for p in scene_timeline if st_t - 1.5 <= p["time"] <= end_t + 1.5]
            if not pts:
                return {"action": 0.0, "thrill": 0.0, "sad": 0.0, "intense": 0.0, "talking": 0.0, "tags": [], "has_data": False}
            tags_seen = []
            for p in pts:
                for tg in p.get("behavior_tags", []):
                    if tg != "possible OP/ED" and tg not in tags_seen:
                        tags_seen.append(tg)

            def _robust(key: str) -> float:
                vals = sorted(float(p.get(key, 0.0)) for p in pts)
                if not vals:
                    return 0.0
                if len(vals) == 1:
                    return vals[0]
                p85_idx = min(len(vals) - 1, int(0.85 * (len(vals) - 1)))
                return round(0.55 * vals[p85_idx] + 0.45 * (sum(vals) / len(vals)), 1)

            return {
                "action": _robust("action_score"),
                "thrill": _robust("thrill_score"),
                "sad": _robust("sad_score"),
                "intense": _robust("intense_score"),
                "talking": _robust("talking_score"),
                "tags": tags_seen[:3],
                "has_data": True
            }

        def _behavior_to_meta(dom_key: str):
            if dom_key == "action":
                return (
                    "action_climax" if is_media else "combat_action",
                    "dramatic_gold" if content_type == "movie" else ("neon_green" if content_type == "anime" else ("netflix_bold" if content_type == "web_series" else "gaming_action_focus")),
                    "Action Scene"
                )
            if dom_key == "sad":
                return (
                    "sad_scene",
                    "cinema_letterbox" if content_type == "movie" else ("anime_subs" if content_type == "anime" else "classic_white"),
                    "Sad / Emotional Scene"
                )
            if dom_key == "nice_talking":
                return (
                    "nice_talking",
                    "cinema_letterbox" if content_type == "movie" else ("anime_subs" if content_type == "anime" else ("netflix_bold" if content_type == "web_series" else "clean_podcast_split")),
                    "Nice Talking Scene"
                )
            if dom_key == "intense":
                return (
                    "intense_scene",
                    "dramatic_gold" if content_type == "movie" else ("purple_glow" if content_type == "anime" else "tiktok_style"),
                    "Intense Scene"
                )
            return (
                "thrill_scene",
                "dramatic_gold" if content_type == "movie" else ("purple_glow" if content_type == "anime" else "highlight_yellow"),
                "Thrill Scene"
            )

        if not segments and video_duration > 15:
            scored_energy_windows = []
            # PRIMARY (no transcript): Multimodal Human-Behavior + Optical Flow + Audio DSP emotion scanner!
            # Picks top peaks across ALL 5 categories round-robin (action, thrill, sad, intense, nice_talking)
            if scene_timeline:
                min_step = max(8.0, video_duration / max(1.0, target_count * 2.5))
                used_starts: List[float] = []
                cat_keys = [
                    ("action", "action_score"),
                    ("thrill", "thrill_score"),
                    ("sad", "sad_score"),
                    ("intense", "intense_score"),
                    ("nice_talking", "talking_score"),
                ]
                # Prefer non-OP/ED moments first inside every category
                ranked_by_cat = {
                    k: sorted(
                        scene_timeline,
                        key=lambda p, sk=sk: (0 if p.get("is_likely_oped") else 1, p.get(sk, 0.0)),
                        reverse=True
                    )
                    for k, sk in cat_keys
                }
                cat_ptrs = {k: 0 for k, _ in cat_keys}
                pick_idx = 0
                target_pool = target_count * 2

                while len(scored_energy_windows) < target_pool:
                    added_any = False
                    for dom_key, score_key in cat_keys:
                        lst = ranked_by_cat[dom_key]
                        while cat_ptrs[dom_key] < len(lst):
                            pt = lst[cat_ptrs[dom_key]]
                            cat_ptrs[dom_key] += 1
                            target_d, dur_cat = _pick_target_dur(pick_idx)
                            st = max(0.0, pt["time"] - min(6.0, target_d * 0.25))
                            if any(abs(st - us) < min_step for us in used_starts):
                                continue
                            et = min(video_duration, st + target_d)
                            if et - st < min(10.0, video_duration * 0.8):
                                continue
                            used_starts.append(st)
                            pick_idx += 1
                            cat_score = float(pt.get(score_key, pt["peak_score"]))
                            m_type, rec_style, label = _behavior_to_meta(dom_key)
                            tags_txt = ", ".join(pt.get("behavior_tags", [])[:3]) or f"{dom_key.replace('_', ' ')} peak"
                            ts_lbl = f"{int(st//60)}m{int(st%60):02d}s"
                            scored_energy_windows.append({
                                "start_time": round(st, 2),
                                "end_time": round(et, 2),
                                "duration_category": dur_cat,
                                "moment_type": m_type,
                                "virality_score": int(min(99, max(58, cat_score))),
                                "hook_reason": f"[{ts_lbl}] AI Behavior detected {label} ({cat_score:.0f}/100): {tags_txt}.",
                                "recommended_edit_style": rec_style,
                                "youtube_title": f"{title_tag}{label} ({ts_lbl})! #Shorts",
                                "youtube_description": f"Detected {label.lower()} ({tags_txt}). {' '.join(default_tags.split(', '))}",
                                "hashtags": default_tags
                            })
                            added_any = True
                            break
                        if len(scored_energy_windows) >= target_pool:
                            break
                    if not added_any:
                        break

            # Secondary fill: energy spikes if fewer clips than target_count
            if len(scored_energy_windows) < target_count and energy_spikes:
                existing_starts = [w["start_time"] for w in scored_energy_windows]
                for sp_i, sp in enumerate(energy_spikes):
                    st = max(0.0, sp["start"] - 3.0)
                    if any(abs(st - es) < 12.0 for es in existing_starts):
                        continue
                    target_d, dur_cat = _pick_target_dur(sp_i)
                    et = min(video_duration, st + target_d)
                    if et - st < 10.0:
                        continue
                    existing_starts.append(st)
                    scored_energy_windows.append({
                        "start_time": round(st, 2),
                        "end_time": round(et, 2),
                        "duration_category": dur_cat,
                        "moment_type": default_moment,
                        "virality_score": int(min(98, max(60, sp["energy_score"]))),
                        "hook_reason": f"High-intensity audio peak ({sp['energy_score']:.0f}/100) detected at {int(st//60)}m{int(st%60):02d}s.",
                        "recommended_edit_style": default_style,
                        "youtube_title": f"{title_tag}Epic Peak Moment ({int(st//60)}m{int(st%60):02d}s)! #Shorts",
                        "youtube_description": f"Peak scene from full video scan. {' '.join(default_tags.split(', '))}",
                        "hashtags": default_tags
                    })

            # Final evenly-spaced coverage guarantee so user NEVER gets only 1 clip on a long movie/anime
            if len(scored_energy_windows) < min(target_count, max(1, int(video_duration // 25))):
                existing_starts = [w["start_time"] for w in scored_energy_windows]
                dur_budget = max(15.0, video_duration - 20.0)
                step = dur_budget / max(1, target_count)
                for idx in range(target_count):
                    st = round(idx * step, 1)
                    if any(abs(st - es) < max(8.0, step * 0.4) for es in existing_starts):
                        continue
                    target_d, dur_cat = _pick_target_dur(idx)
                    et = min(video_duration, round(st + target_d, 1))
                    if et - st < 10.0:
                        continue
                    existing_starts.append(st)
                    scored_energy_windows.append({
                        "start_time": st,
                        "end_time": et,
                        "duration_category": dur_cat,
                        "moment_type": default_moment,
                        "virality_score": max(58, 86 - idx),
                        "hook_reason": f"Full-timeline highlight scan at {int(st//60)}m{int(st%60):02d}s.",
                        "recommended_edit_style": default_style,
                        "youtube_title": f"{title_tag}Highlight Scene #{idx+1}! #Shorts",
                        "youtube_description": f"Highlight clip from full video scan. {' '.join(default_tags.split(', '))}",
                        "hashtags": default_tags
                    })

            selected_silent = ViralClipCurator._stratified_select(scored_energy_windows, video_duration, target_count)
            return ViralClipCurator._ensure_single_best_pick(
                ViralClipCurator._normalize_clips(selected_silent, video_duration, content_type, clip_duration_mode)
            )

        # Build natural narrative beats across ALL segments (0s -> end)
        beats = ViralClipCurator._build_narrative_beats(segments, video_duration, max_beat_sec=max_beat, clip_duration_mode=clip_duration_mode)
        baseline_energy = (sum(s["energy_score"] for s in energy_spikes) / len(energy_spikes)) if energy_spikes else 45.0

        scored_windows: List[Dict[str, Any]] = []
        for beat in beats:
            b_start = beat["start"]
            b_end = beat["end"]
            b_segs = beat["segments"]
            full_text = " ".join(s["text"].strip() for s in b_segs)
            text_lower = full_text.lower()
            total_words = len(full_text.split())
            dur = max(1.0, b_end - b_start)

            # 1. Trim dead lead-in: if first segment is short filler and a spike hits shortly after, start on the hook
            if len(b_segs) > 2 and len(b_segs[0]["text"].split()) <= 2 and (b_segs[1]["start"] - b_segs[0]["start"]) > 1.5:
                b_start = b_segs[1]["start"]
                dur = max(1.0, b_end - b_start)

            # 2. Audio Energy Contrast (peak vs baseline)
            win_spikes = [sp for sp in energy_spikes if b_start <= sp["start"] <= b_end]
            peak_energy = max((sp["energy_score"] for sp in win_spikes), default=baseline_energy)
            avg_energy = (sum(sp["energy_score"] for sp in win_spikes) / len(win_spikes)) if win_spikes else baseline_energy
            energy_contrast = max(0.0, peak_energy - baseline_energy)

            # 3. First-3-Second Hook Score
            first_text = b_segs[0]["text"].strip().lower()
            has_hook_word = any(hw in first_text for hw in HOOK_STARTERS)
            has_question_or_excl = ("?" in b_segs[0]["text"] or "!" in b_segs[0]["text"])
            early_spike = any(b_start <= sp["start"] <= b_start + 4.0 and sp["energy_score"] >= 65.0 for sp in win_spikes)
            hook_score = (12.0 if has_hook_word else 0.0) + (10.0 if has_question_or_excl else 0.0) + (12.0 if early_spike else 0.0)

            # 4. Speech Cadence & Semantic Importance
            wps = total_words / dur
            cadence_score = min(20.0, wps * 6.5)
            combat_hits = sum(1 for kw in COMBAT_KEYWORDS if kw in text_lower)
            dialogue_hits = sum(1 for kw in DIALOGUE_KEYWORDS if kw in text_lower)
            twist_hits = sum(1 for kw in TWIST_KEYWORDS if kw in text_lower)
            sad_hits = sum(1 for kw in SAD_EMOTION_KEYWORDS if kw in text_lower)
            thrill_hits = sum(1 for kw in THRILL_KEYWORDS if kw in text_lower)
            anime_hits = sum(1 for kw in ANIME_HYPE_KEYWORDS if kw in text_lower) if content_type == "anime" else 0
            funny_hits = sum(1 for kw in FUNNY_KEYWORDS if kw in text_lower) if is_media else 0
            punct_intensity = min(10.0, (full_text.count("!") + full_text.count("?")) * 3.0)

            # 5. Payoff / Climax in final third
            final_third_start = b_start + dur * 0.65
            late_spike = any(final_third_start <= sp["start"] <= b_end and sp["energy_score"] >= 65.0 for sp in win_spikes)
            payoff_score = 10.0 if late_spike else 0.0

            # 6. Multimodal Visual + Audio DSP + Human Emotion Bonus (Action / Thrill / Sad / Intense / Nice Talking)
            beh = _window_behavior_stats(b_start, b_end)
            beh_bonus = 0.0
            beh_dom = None
            if beh["has_data"]:
                # Fuse semantic cues gently into multimodal scores so emotion stays faithful to BOTH words & visuals
                beh_scores = {
                    "action": beh["action"] + min(18.0, combat_hits * 5.0),
                    "thrill": beh["thrill"] + min(20.0, (thrill_hits + twist_hits) * 5.5),
                    "sad": beh["sad"] + min(22.0, sad_hits * 6.5),
                    "intense": beh["intense"] + min(14.0, (combat_hits + anime_hits) * 3.5),
                    "nice_talking": beh["talking"] + min(14.0, dialogue_hits * 3.5),
                }
                beh_dom = max(beh_scores, key=beh_scores.get)
                beh_bonus = min(24.0, beh_scores[beh_dom] * 0.22)

            keyword_bonus = min(20.0, combat_hits * 4.0 + dialogue_hits * 3.5 + twist_hits * 5.0 + sad_hits * 5.5 + thrill_hits * 5.0 + anime_hits * 5.5 + funny_hits * 4.0)
            raw_score = (
                26.0
                + min(22.0, energy_contrast * 0.60 + (avg_energy - 40.0) * 0.20)
                + hook_score
                + cadence_score
                + punct_intensity
                + payoff_score
                + keyword_bonus
                + beh_bonus
            )
            final_score = int(min(99, max(55, raw_score)))

            if beh["has_data"] and beh_dom and max(beh["action"], beh["thrill"], beh["sad"], beh["intense"], beh["talking"]) >= 50.0:
                b_mtype, b_style, _ = _behavior_to_meta(beh_dom)
                m_type = b_mtype
                style = b_style
            elif is_media:
                if sad_hits >= 2 or (sad_hits >= 1 and peak_energy < 70.0):
                    m_type = "sad_scene"
                    style = "cinema_letterbox" if content_type == "movie" else ("anime_subs" if content_type == "anime" else "classic_white")
                elif content_type == "anime" and (anime_hits > 0 or (peak_energy >= 78.0 and combat_hits > 0)):
                    m_type = "anime_hype"
                    style = "anime_subs"
                elif thrill_hits >= 2 or twist_hits >= 2 or (twist_hits >= 1 and dialogue_hits >= 1):
                    m_type = "thrill_scene"
                    style = "dramatic_gold" if content_type == "movie" else ("purple_glow" if content_type == "anime" else "netflix_bold")
                elif combat_hits > dialogue_hits or peak_energy >= 75.0:
                    m_type = "action_climax"
                    style = "dramatic_gold" if content_type == "movie" else ("neon_green" if content_type == "anime" else "netflix_bold")
                elif funny_hits >= 2 and peak_energy < 75.0:
                    m_type = "funny_reaction"
                    style = "tiktok_style"
                elif dialogue_hits > 0:
                    m_type = "nice_talking"
                    style = "cinema_letterbox" if content_type == "movie" else ("anime_subs" if content_type == "anime" else "netflix_bold")
                else:
                    m_type = default_moment
                    style = default_style
            else:
                is_combat = combat_hits > dialogue_hits or (peak_energy >= 72.0 and dialogue_hits == 0)
                m_type = "combat_action" if is_combat else "crucial_dialogue"
                style = "gaming_action_focus" if is_combat else ("clean_podcast_split" if dialogue_hits > 0 else "dynamic_zoom_bold")

            ts_label = f"{int(b_start // 3600):02d}:{int((b_start % 3600) // 60):02d}:{int(b_start % 60):02d}"
            reasons = []
            if beh["has_data"] and beh["tags"]:
                reasons.append(", ".join(beh["tags"][:2]))
            if energy_contrast >= 15:
                reasons.append(f"+{energy_contrast:.0f}% audio climax")
            if early_spike or has_hook_word or has_question_or_excl:
                reasons.append("strong 3s hook")
            if anime_hits > 0:
                reasons.append("anime hype/power-up")
            if sad_hits > 0:
                reasons.append("sad/emotional cues")
            if thrill_hits > 0:
                reasons.append("suspense/thrill cues")
            if twist_hits > 0:
                reasons.append("plot twist cues")
            if combat_hits > 0:
                reasons.append("action/climax cues")
            if dialogue_hits > 0:
                reasons.append("emotional/key dialogue")
            if funny_hits > 0:
                reasons.append("comedy/reaction")
            if not reasons:
                reasons.append("high speech density & pacing")

            clean_words = re.sub(r'[^a-zA-Z0-9\s]', '', full_text).split()[:6]
            base_title = " ".join(clean_words).title() if clean_words else f"Scene ({ts_label})"

            scored_windows.append({
                "start_time": round(b_start, 2),
                "end_time": round(b_end, 2),
                "duration_category": beat["category"],
                "moment_type": m_type,
                "virality_score": final_score,
                "hook_reason": f"[{ts_label}] Selected for {', '.join(reasons)}.",
                "recommended_edit_style": style,
                "youtube_title": f"{title_tag}{base_title}! #Shorts",
                "youtube_description": f"Standout moment at {ts_label}. {' '.join(default_tags.split(', '))}",
                "hashtags": default_tags
            })

        # Stratified selection guarantees coverage across the ENTIRE 2-3+ hour video
        selected = ViralClipCurator._stratified_select(scored_windows, video_duration, target_count)
        normalized = ViralClipCurator._normalize_clips(selected, video_duration, content_type, clip_duration_mode)
        return ViralClipCurator._ensure_single_best_pick(normalized)

    @staticmethod
    def _ensure_single_best_pick(clips: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        if not clips:
            return clips
        clips.sort(key=lambda x: x["virality_score"], reverse=True)
        for i, c in enumerate(clips):
            c["is_best_pick"] = (i == 0)
        return clips

    @staticmethod
    def _normalize_clips(
        raw_clips: List[Dict[str, Any]],
        video_duration: float,
        content_type: str = "gaming",
        clip_duration_mode: str = "auto_mix"
    ) -> List[Dict[str, Any]]:
        normalized = []
        profile = ViralClipCurator.CONTENT_PROFILES.get(content_type)
        default_style = profile["default_style"] if profile else "dynamic_zoom_bold"
        default_moment = profile["default_moment"] if profile else "combat_action"
        default_tags = profile["default_hashtags"] if profile else "#Shorts, #Viral"
        d_mode = (clip_duration_mode or "auto_mix").lower()

        for c in raw_clips:
            start = max(0.0, float(c.get("start_time", 0.0)))
            end = min(video_duration, float(c.get("end_time", start + 15.0)))
            dur = round(end - start, 2)

            # Strictly honor user-selected duration mode across Gemini, heuristic & behavior paths
            if d_mode == "60-120s" and video_duration >= 60.0:
                if dur < 60.0:
                    end = min(video_duration, start + 75.0)
                    if end - start < 60.0:
                        start = max(0.0, end - 75.0)
                elif dur > 120.0:
                    end = min(video_duration, start + 120.0)
                dur = round(end - start, 2)
            elif d_mode == "30-45s" and video_duration >= 30.0:
                if dur < 28.0:
                    end = min(video_duration, start + 38.0)
                    if end - start < 28.0:
                        start = max(0.0, end - 38.0)
                elif dur > 50.0:
                    end = min(video_duration, start + 45.0)
                dur = round(end - start, 2)
            elif d_mode == "15s" and video_duration >= 15.0:
                if dur < 12.0:
                    end = min(video_duration, start + 15.0)
                    if end - start < 12.0:
                        start = max(0.0, end - 15.0)
                elif dur > 20.0:
                    end = min(video_duration, start + 18.0)
                dur = round(end - start, 2)

            if dur < 5.0:
                continue

            if dur <= 20.0:
                dur_cat = "15s"
            elif dur <= 55.0:
                dur_cat = "30-45s"
            elif dur <= 125.0:
                dur_cat = "60-120s"
            else:
                dur_cat = "120s+"
            score = int(c.get("virality_score", 75))
            is_best = bool(c.get("is_best_pick", False))

            title = str(c.get("youtube_title", "Viral Short Clip #Shorts"))
            if "#Shorts" not in title and "#shorts" not in title:
                title = f"{title} #Shorts"

            desc = str(c.get("youtube_description", "Watch this viral clip! #Shorts"))
            if "#Shorts" not in desc and "#shorts" not in desc:
                desc = f"{desc}\n\n#Shorts"

            style = c.get("recommended_edit_style", default_style)
            valid_styles = [
                "dynamic_zoom_bold", "clean_podcast_split", "gaming_action_focus",
                "tiktok_style", "highlight_yellow", "viral_word", "neon_green",
                "purple_glow", "white_box", "classic_white",
                "cinema_letterbox", "dramatic_gold", "anime_subs", "netflix_bold"
            ]
            if style not in valid_styles:
                style = default_style

            m_type = str(c.get("moment_type", default_moment))
            if m_type not in ViralClipCurator.VALID_MOMENT_TYPES:
                m_type = default_moment

            normalized.append({
                "id": str(uuid.uuid4()),
                "start_time": round(start, 2),
                "end_time": round(end, 2),
                "duration": dur,
                "duration_category": dur_cat,
                "moment_type": m_type,
                "content_type": content_type,
                "virality_score": score,
                "is_best_pick": is_best,
                "hook_reason": str(c.get("hook_reason", "High-retention moment")),
                "recommended_edit_style": style,
                "youtube_title": title,
                "youtube_description": desc,
                "hashtags": str(c.get("hashtags", default_tags)),
                "render_status": "pending"
            })

        return ViralClipCurator._ensure_single_best_pick(normalized)
