import gc
import json
import os
import platform
import re
import threading
import time
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional

MODELS_DIR = Path(__file__).resolve().parent / "models"
DEFAULT_GGUF_NAME = "qwen2.5-3b-instruct-q4_k_m.gguf"
_PREFERRED_ORDER = (
    "qwen2.5-7b-instruct-q4_k_m.gguf",
    "qwen2.5-3b-instruct-q4_k_m.gguf",
    "qwen2.5-1.5b-instruct-q4_k_m.gguf",
    "qwen2.5-0.5b-instruct-q4_k_m.gguf",
)
_LLM_LOCK = threading.Lock()


def get_local_model_path() -> Optional[Path]:
    """Locate the best downloaded local GGUF model file inside backend/pipeline/models/."""
    env_override = os.environ.get("LOCAL_LLM_MODEL_PATH", "").strip()
    if env_override and os.path.isfile(env_override):
        return Path(env_override)
    for name in _PREFERRED_ORDER:
        candidate = MODELS_DIR / name
        if candidate.is_file() and candidate.stat().st_size > 100 * 1024 * 1024:
            return candidate
    # Fallback: any .gguf model placed in models/
    if MODELS_DIR.is_dir():
        for p in sorted(MODELS_DIR.glob("*.gguf")):
            if p.is_file() and p.stat().st_size > 100 * 1024 * 1024:
                return p
    return None


def is_local_llm_available() -> bool:
    if get_local_model_path() is None:
        return False
    try:
        import llama_cpp  # noqa: F401
        return True
    except Exception:
        return False


class LocalLLMCurator:
    """
    100% offline local Qwen2.5-3B-Instruct (Q4_K_M GGUF) clip curator.
    Strictly sequential VRAM discipline: loads the model, ranks/titles clips in JSON,
    then immediately unloads and garbage-collects so GPU VRAM stays free for NVENC.
    """

    @staticmethod
    def _extract_json_array(text: str) -> List[Dict[str, Any]]:
        if not text:
            return []
        cleaned = text.strip()
        # Strip markdown fences if present
        cleaned = re.sub(r"^```(?:json)?\s*", "", cleaned, flags=re.I)
        cleaned = re.sub(r"\s*```$", "", cleaned).strip()

        # 1. Direct parse
        try:
            data = json.loads(cleaned)
            if isinstance(data, list):
                return data
            if isinstance(data, dict) and isinstance(data.get("clips"), list):
                return data["clips"]
        except Exception:
            pass

        # 2. Balanced decode from the first '[' or '{' (handles trailing text/brackets)
        start_obj = cleaned.find("{")
        start_arr = cleaned.find("[")
        candidates = [i for i in (start_obj, start_arr) if i != -1]
        if candidates:
            start = min(candidates)
            try:
                decoder = json.JSONDecoder()
                data, _ = decoder.raw_decode(cleaned[start:])
                if isinstance(data, list):
                    return data
                if isinstance(data, dict) and isinstance(data.get("clips"), list):
                    return data["clips"]
            except Exception as err:
                candidate = re.sub(r",\s*([\]}])", r"\1", cleaned[start:])
                try:
                    data = json.loads(candidate)
                    if isinstance(data, list):
                        return data
                    if isinstance(data, dict) and isinstance(data.get("clips"), list):
                        return data["clips"]
                except Exception:
                    print(f"[LocalLLMCurator] JSON parse warning: {err}")
        return []

    @classmethod
    def curate_candidates(
        cls,
        candidates: List[Dict[str, Any]],
        transcript_segments: List[Dict[str, Any]],
        content_type: str = "gaming",
        content_title: str = "",
        n_gpu_layers: int = -1,
        n_ctx: int = 4096,
        log_fn: Optional[Callable[[str, str], None]] = None,
    ) -> List[Dict[str, Any]]:
        """
        Re-scores, ranks, and writes catchy titles + hook reasons for pre-detected candidate
        clip windows using the local 3B GGUF model. Keeps timestamps anchored to real
        multimodal scene peaks so cuts never hallucinate out-of-range times.
        Enforces strict sequential VRAM access via _LLM_LOCK and dedicated CUDA GPU offload (main_gpu=0).
        """
        def _log(msg: str, level: str = "INFO") -> None:
            print(f"[LocalLLMCurator] {msg}")
            if log_fn:
                try:
                    log_fn(msg, level)
                except Exception:
                    pass

        model_path = get_local_model_path()
        if not model_path or not candidates:
            return candidates

        import llama_cpp
        from llama_cpp import Llama

        is_apple_silicon = platform.system() == "Darwin" and platform.machine().lower() in ("arm64", "aarch64")
        gpu_supported = bool(getattr(llama_cpp, "llama_supports_gpu_offload", lambda: False)()) or is_apple_silicon
        accel_label = "Apple Metal" if is_apple_silicon else "dedicated GPU (CUDA/ROCm/Vulkan)"

        def _snippet(st: float, et: float) -> str:
            parts = []
            for seg in transcript_segments or []:
                if float(seg.get("end", 0.0)) >= st and float(seg.get("start", 0.0)) <= et:
                    txt = str(seg.get("text", "")).strip()
                    if txt:
                        parts.append(txt)
                if len(" ".join(parts)) >= 220:
                    break
            return " ".join(parts)[:220]

        with _LLM_LOCK:
            llm = None
            t0 = time.time()
            try:
                if gpu_supported and n_gpu_layers != 0:
                    try:
                        gpu_kwargs: Dict[str, Any] = {
                            "model_path": str(model_path),
                            "n_gpu_layers": n_gpu_layers,
                            "n_ctx": n_ctx,
                            "verbose": False,
                        }
                        # Pin primary discrete GPU (index 0) on CUDA/multi-GPU PCs
                        if not is_apple_silicon:
                            gpu_kwargs["main_gpu"] = 0
                        llm = Llama(**gpu_kwargs)
                        _log(
                            f"Loaded {model_path.name} on {accel_label} "
                            f"(n_gpu_layers={n_gpu_layers}, n_ctx={n_ctx}) in {time.time() - t0:.2f}s."
                        )
                    except Exception as gpu_err:
                        _log(f"GPU load failed ({gpu_err}); retrying on CPU...", level="WARNING")
                        llm = Llama(
                            model_path=str(model_path),
                            n_gpu_layers=0,
                            n_ctx=n_ctx,
                            verbose=False,
                        )
                        _log(f"Loaded {model_path.name} on CPU fallback in {time.time() - t0:.2f}s.", level="WARNING")
                else:
                    llm = Llama(
                        model_path=str(model_path),
                        n_gpu_layers=0,
                        n_ctx=n_ctx,
                        verbose=False,
                    )
                    _log(
                        f"Loaded {model_path.name} on CPU (CUDA offload unavailable: gpu_supported={gpu_supported}).",
                        level="WARNING",
                    )

                batch_size = 10
                updated: List[Dict[str, Any]] = []
                title_hint = f' about "{content_title}"' if content_title else ""
                refined_count = 0

                for b_start in range(0, len(candidates), batch_size):
                    batch = candidates[b_start : b_start + batch_size]
                    items_prompt = []
                    for idx, c in enumerate(batch):
                        snip = _snippet(float(c.get("start_time", 0.0)), float(c.get("end_time", 0.0)))
                        items_prompt.append(
                            f"{idx}: [{c.get('moment_type', 'scene')}] "
                            f"{c.get('start_time', 0):.0f}s-{c.get('end_time', 0):.0f}s "
                            f"base_score={c.get('virality_score', 70)} | dialogue: \"{snip}\""
                        )

                    prompt = (
                        f"You are a viral short-form video editor curating {content_type} clips{title_hint}.\n"
                        f"For each numbered clip below, return a JSON object with a single key \"clips\" containing "
                        f"an array of EXACTLY {len(batch)} objects with keys: "
                        f"idx (int), virality_score (int 1-100), youtube_title (short catchy title ending with #Shorts), "
                        f"hook_reason (1 short sentence explaining why viewers will watch).\n"
                        f"Score exciting/emotional/funny/clutch moments much higher than routine or boring dialogue.\n\n"
                        + "\n".join(items_prompt)
                    )

                    schema = {
                        "type": "object",
                        "properties": {
                            "clips": {
                                "type": "array",
                                "items": {
                                    "type": "object",
                                    "properties": {
                                        "idx": {"type": "integer"},
                                        "virality_score": {"type": "integer"},
                                        "youtube_title": {"type": "string"},
                                        "hook_reason": {"type": "string"},
                                    },
                                    "required": ["idx", "virality_score", "youtube_title", "hook_reason"],
                                },
                            }
                        },
                        "required": ["clips"],
                    }

                    try:
                        resp = llm.create_chat_completion(
                            messages=[
                                {"role": "system", "content": "Return ONLY valid JSON matching the schema."},
                                {"role": "user", "content": prompt},
                            ],
                            response_format={"type": "json_object", "schema": schema},
                            temperature=0.25,
                            max_tokens=1024,
                        )
                    except Exception:
                        resp = llm.create_chat_completion(
                            messages=[
                                {"role": "system", "content": "Return ONLY valid JSON object {\"clips\": [...]}. No extra text."},
                                {"role": "user", "content": prompt},
                            ],
                            temperature=0.25,
                            max_tokens=1024,
                        )
                    raw = resp["choices"][0]["message"]["content"]
                    parsed = cls._extract_json_array(raw)
                    by_idx = {}
                    for obj in parsed:
                        if not isinstance(obj, dict):
                            continue
                        raw_idx = obj.get("idx")
                        try:
                            if raw_idx is not None and not isinstance(raw_idx, bool):
                                by_idx[int(raw_idx)] = obj
                        except (TypeError, ValueError):
                            pass

                    for idx, c in enumerate(batch):
                        item = dict(c)
                        ai = by_idx.get(idx)
                        if ai:
                            refined_count += 1
                            try:
                                sc = int(ai.get("virality_score", item.get("virality_score", 70)))
                                item["virality_score"] = max(1, min(100, sc))
                            except Exception:
                                pass
                            raw_title = str(ai.get("youtube_title") or "").strip()
                            if raw_title:
                                if "#shorts" not in raw_title.lower():
                                    raw_title = f"{raw_title} #Shorts"
                                item["youtube_title"] = raw_title[:100]
                            raw_hook = str(ai.get("hook_reason") or "").strip()
                            if raw_hook:
                                item["hook_reason"] = raw_hook[:220]
                        updated.append(item)

                # Re-rank and flag single #1 best pick
                updated.sort(key=lambda x: int(x.get("virality_score", 0)), reverse=True)
                for i, item in enumerate(updated):
                    item["is_best_pick"] = (i == 0)
                _log(f"Refined {refined_count}/{len(candidates)} clips offline in {time.time() - t0:.2f}s.")
                return updated
            finally:
                if llm is not None:
                    del llm
                gc.collect()
                _log("Model unloaded and VRAM freed.")
