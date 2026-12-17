import time
import re
import logging
import warnings
from typing import Dict, Any, Optional, List

# Suppress Google GenAI / LangChain Automatic Function Calling (AFC) SDK logger warning
warnings.filterwarnings("ignore", message=".*Direct use of automatic function calling.*")
warnings.filterwarnings("ignore", category=RuntimeWarning, message=".*ClientResponse.json.*")
try:
    from google.genai.models import Models, AsyncModels
    Models._logged_afc_warning = True
    AsyncModels._logged_afc_warning = True
except Exception:
    pass

logging.getLogger("google.genai").setLevel(logging.ERROR)
logging.getLogger("google_genai").setLevel(logging.ERROR)


class GeminiQuotaGuard:
    """
    Intelligent Multi-Model Circuit Breaker and Cascading Fallback Engine for Google Gemini.
    
    Prevents repeated 429 RESOURCE_EXHAUSTED calls by tracking per-model daily quotas
    and transient rate limits. Automatically cascades across available models:
      1. Primary: gemini-2.5-flash (Standard 1,500 RPD free tier)
      2. Secondary: gemini-3.5-flash (Next-generation high capability)
      3. Tertiary: gemini-flash-lite-latest (Ultra-fast, high-availability lite)
      4. Quaternary: gemini-3.7-flash (High-reasoning, 20 RPD cap)
      
    If all models are exhausted, routes gracefully to NVIDIA NIM or deterministic institutional TA.
    """
    DEFAULT_CASCADE_ORDER: List[str] = [
        "gemini-3.1-flash-lite-preview",
        "gemini-3.1-flash-lite",
        "gemini-3-flash-preview",
        "gemini-3.5-flash-lite",
        "gemini-2.5-flash",
    ]
    
    _model_cooldowns: Dict[str, float] = {}
    _model_last_errors: Dict[str, str] = {}
    _exhausted_until: float = 0.0
    _last_error_msg: str = ""

    @classmethod
    def is_available(cls, model_name: Optional[str] = None) -> bool:
        """
        Check if a specific model (or ANY model in the cascade) is ready for inference.
        """
        now = time.time()
        if model_name:
            clean_name = model_name.replace("models/", "").strip()
            return now >= cls._model_cooldowns.get(clean_name, 0.0)
        
        # If no specific model requested, check if at least one model in cascade is available
        return any(now >= cls._model_cooldowns.get(m, 0.0) for m in cls.DEFAULT_CASCADE_ORDER)

    @classmethod
    def get_available_model(cls, preferred_model: Optional[str] = None) -> Optional[str]:
        """
        Resolve the best available Gemini model.
        Returns the preferred model if unconstrained, or cascades to the next operational model.
        Returns None if all Gemini models are exhausted.
        """
        now = time.time()
        if preferred_model:
            clean_pref = preferred_model.replace("models/", "").strip()
            if now >= cls._model_cooldowns.get(clean_pref, 0.0):
                return clean_pref

        for candidate in cls.DEFAULT_CASCADE_ORDER:
            if now >= cls._model_cooldowns.get(candidate, 0.0):
                return candidate

        return None

    @classmethod
    def mark_exhausted(cls, error_msg: str, model: Optional[str] = None, default_cooldown_seconds: float = 60.0):
        """
        Record a 429 quota exhaustion or rate limit for a specific model, parsing the delay.
        Differentiates transient RPM bursts (15-30s cooldown) from daily quota limits (hours).
        """
        target_model = model
        if not target_model:
            match_m = re.search(r"model[:'\s]+([\w\.\-]+)", error_msg)
            if match_m:
                target_model = match_m.group(1).replace("models/", "").strip()
            else:
                target_model = "gemini-3.7-flash"
        else:
            target_model = target_model.replace("models/", "").strip()

        # Parse cooldown duration
        retry_delay = default_cooldown_seconds
        h_m = re.search(r"retry in (\d+)h(\d+)m", error_msg)
        if h_m:
            hours = int(h_m.group(1))
            mins = int(h_m.group(2))
            retry_delay = (hours * 3600) + (mins * 60)
        else:
            sec_match = re.search(r"retryDelay[\'\"]*:\s*[\'\"]*(\d+)s?", error_msg)
            if sec_match:
                retry_delay = float(sec_match.group(1))
            else:
                if "503" in error_msg or "unavailable" in error_msg.lower():
                    retry_delay = 60.0
                elif "per_minute" in error_msg.lower() or "rpm" in error_msg.lower():
                    retry_delay = 20.0
                elif "limit: 20" in error_msg or "daily" in error_msg.lower():
                    retry_delay = 12000.0  # ~3.3 hours default for daily cap

        now = time.time()
        cls._model_cooldowns[target_model] = now + retry_delay
        cls._model_last_errors[target_model] = str(error_msg)[:300]
        cls._last_error_msg = str(error_msg)[:300]

        # Update legacy _exhausted_until to reflect whether ANY model remains
        next_model = cls.get_available_model()
        if next_model:
            cls._exhausted_until = 0.0
            mins_remaining = int(retry_delay / 60)
            print(f"[Gemini Quota Guard] ⚠️ Gemini model '{target_model}' quota reached ({mins_remaining}m cooldown). Cascading automatically to '{next_model}'.")
        else:
            cls._exhausted_until = min(cls._model_cooldowns.values()) if cls._model_cooldowns else (now + retry_delay)
            mins_remaining = max(1, int((cls._exhausted_until - now) / 60))
            print(f"[Gemini Quota Guard] 🛑 All Gemini models in cooldown ({mins_remaining}m). Routing directly to deterministic institutional calculation & NVIDIA NIM.")

    @classmethod
    def get_status(cls) -> Dict[str, Any]:
        now = time.time()
        active_model = cls.get_available_model()
        cooldowns = {}
        for m, exp in cls._model_cooldowns.items():
            rem = max(0, int(exp - now))
            if rem > 0:
                cooldowns[m] = rem

        return {
            "available": active_model is not None,
            "active_model": active_model,
            "model_cooldowns": cooldowns,
            "last_error": cls._last_error_msg,
        }

    @classmethod
    def reset(cls, model_name: Optional[str] = None):
        """
        Clear cooldowns for a specific model or all models.
        """
        if model_name:
            clean_name = model_name.replace("models/", "").strip()
            cls._model_cooldowns.pop(clean_name, None)
            cls._model_last_errors.pop(clean_name, None)
        else:
            cls._model_cooldowns.clear()
            cls._model_last_errors.clear()
            cls._exhausted_until = 0.0
            cls._last_error_msg = ""


class OpenAIQuotaGuard:
    """
    Intelligent Circuit Breaker & Failover Router for OpenAI API calls.
    
    When OpenAI returns 429 (quota exhaustion / insufficient balance / rate limit),
    this guard caches the exhaustion state so subsequent requests instantly failover to
    equivalent NVIDIA NIM models (e.g. nvidia/nemotron-3.5-super-vl-120b-a12b or
    nvidia/nemotron-3.5-lightning-30b-a3b) without paying an 8-second network timeout penalty
    on every scan cycle.
    """
    _exhausted_until: float = 0.0
    _last_error_msg: str = ""
    _failover_count: int = 0

    @classmethod
    def is_available(cls) -> bool:
        """Check if OpenAI is ready for inference or in quota exhaustion cooldown."""
        return time.time() >= cls._exhausted_until

    @classmethod
    def mark_exhausted(cls, error_msg: str, cooldown_seconds: float = 3600.0):
        """
        Record a 429 quota exhaustion or rate limit for OpenAI.
        Bypasses subsequent OpenAI calls and routes instantly to NVIDIA NIM.
        """
        msg_lower = str(error_msg).lower()
        if any(k in msg_lower for k in ["no credits", "credits exhausted", "insufficient_quota", "billing", "exceeded your current quota"]):
            cooldown_seconds = max(cooldown_seconds, 86400.0)
        now = time.time()
        cls._exhausted_until = now + cooldown_seconds
        cls._last_error_msg = str(error_msg)[:300]
        cls._failover_count += 1
        hours = cooldown_seconds / 3600.0
        dur_str = f"{int(hours)}h" if hours >= 1.0 else f"{int(cooldown_seconds / 60)}m"
        print(f"[OpenAI Quota Guard] ⚠️ OpenAI credits exhausted or rate limited (429) - {dur_str} cooldown active. Rerouting all OpenAI tasks to NVIDIA NIM free latest models.")

    @classmethod
    def get_status(cls) -> Dict[str, Any]:
        now = time.time()
        rem = max(0, int(cls._exhausted_until - now))
        return {
            "available": rem == 0,
            "cooldown_remaining_seconds": rem,
            "failover_count": cls._failover_count,
            "last_error": cls._last_error_msg,
        }

    @classmethod
    def reset(cls):
        cls._exhausted_until = 0.0
        cls._last_error_msg = ""


def _coerce_llm_text(value: Any) -> str:
    """
    Normalizes LangChain / Gemini / OpenAI message content (str, list of content blocks,
    or dict) into plain text while ignoring 'thinking' blocks.
    """
    if value is None:
        return ""
    if isinstance(value, str):
        return value
    if isinstance(value, list):
        parts: List[str] = []
        for item in value:
            if isinstance(item, str):
                parts.append(item)
            elif isinstance(item, dict):
                if item.get("type") == "thinking":
                    continue
                txt = item.get("text") or item.get("content") or ""
                if isinstance(txt, str) and txt:
                    parts.append(txt)
            elif hasattr(item, "text"):
                parts.append(str(getattr(item, "text", "")))
            else:
                parts.append(str(item))
        return "\n".join(p for p in parts if p)
    if isinstance(value, dict):
        return str(value.get("text") or value.get("content") or value)
    return str(value)


def extract_llm_json(message: Any) -> Dict[str, Any]:
    """
    Robust JSON extraction helper that parses JSON from:
    1. Direct dictionary / parsed object
    2. message.content (standard text, Gemini list content blocks, or ```json blocks)
    3. message.reasoning_content (thinking / reasoning tokens from Nemotron/DeepSeek models)
    4. Outermost { ... } substring search
    """
    if isinstance(message, dict):
        # Could be an LLM choice message dict with 'content' and 'reasoning_content'
        if "content" in message or "reasoning_content" in message:
            content = _coerce_llm_text(message.get("content"))
            reasoning = _coerce_llm_text(message.get("reasoning_content"))
        else:
            return message
    elif isinstance(message, str):
        content = message
        reasoning = ""
    elif hasattr(message, "content"):
        content = _coerce_llm_text(getattr(message, "content", ""))
        reasoning = _coerce_llm_text(getattr(message, "reasoning_content", ""))
    else:
        content = _coerce_llm_text(message)
        reasoning = ""

    import json
    for text in [content, reasoning]:
        if not text or not isinstance(text, str):
            continue
        text_clean = text.strip()
        # 1. Search for markdown ```json ... ``` blocks
        if "```json" in text_clean:
            try:
                candidate = text_clean.split("```json")[1].split("```")[0].strip()
                return json.loads(candidate)
            except Exception:
                pass
        if "```" in text_clean:
            try:
                candidate = text_clean.split("```")[1].split("```")[0].strip()
                return json.loads(candidate)
            except Exception:
                pass
        # 2. Search for outermost { ... }
        start = text_clean.find("{")
        end = text_clean.rfind("}")
        if start != -1 and end != -1 and end > start:
            try:
                candidate = text_clean[start:end+1]
                return json.loads(candidate)
            except Exception:
                pass

    # 3. Fallback: Regex key-value extraction across reasoning content
    import re
    parsed = {}
    full_text = f"{content}\n{reasoning}".strip()
    if full_text:
        num_keys = [
            "safety_score", "false_breakout_probability", "stress_test_score",
            "monte_carlo_win_rate", "risk_reward_ratio", "sentiment_score", "confidence", "consensus_confidence"
        ]
        for key in num_keys:
            m = re.search(rf'[\"\'\`]?{key}[\"\'\`]?\s*[:=]\s*([0-9]+(\.[0-9]+)?)', full_text, re.IGNORECASE)
            if m:
                try:
                    parsed[key] = float(m.group(1))
                except Exception:
                    pass

        str_keys = [
            "verdict", "sentiment_label", "consensus_signal", "execution_bias",
            "order_block_status", "macro_trap_alert", "macro_narrative", "critique_of_gemini", "critique_of_nvidia"
        ]
        for key in str_keys:
            m = re.search(rf'[\"\'\`]?{key}[\"\'\`]?\s*[:=]\s*[\"\'\`]?([^\"\n\r,}}]+)[\"\'\`]?', full_text, re.IGNORECASE)
            if m:
                val = m.group(1).strip()
                if val.lower() == "null" or val.lower() == "none":
                    parsed[key] = None
                else:
                    parsed[key] = val

    return parsed


class NvidiaQuotaGuard:
    """
    Adaptive Circuit Breaker & Model Cascade for Live Free NVIDIA NIM Endpoints.
    Maintains verified sub-second and flagship models:
      - Fast / DeepSeek-class: nvidia/nemotron-3.5-lightning-30b-a3b (non-thinking ~630ms),
        nvidia/nemotron-3.5-bolt-e4b (~530-1300ms), minimaxai/minimax-m3.1-flash (~2.7-4.9s),
        nvidia/nemotron-3-ultra-550b-a55b (~5.6s)
    Automatically avoids 404 / ReadTimeout models for a short cooldown.
    """
    FAST_CASCADE: List[str] = [
        "nvidia/nemotron-3.5-lightning-30b-a3b",
        "nvidia/nemotron-3.5-bolt-e4b",
        "nvidia/nemotron-3.5-super-vl-120b-a12b",
        "nvidia/nemotron-3-ultra-550b-a55b",
        "nvidia/nemotron-3-nano-omni-30b-a3b-reasoning",
    ]
    FLAGSHIP_CASCADE: List[str] = [
        "nvidia/nemotron-3-ultra-550b-a55b",
        "nvidia/nemotron-3.5-super-vl-120b-a12b",
        "nvidia/nemotron-3.5-lightning-30b-a3b",
        "nvidia/nemotron-3.5-bolt-e4b",
        "nvidia/nemotron-3-nano-omni-30b-a3b-reasoning",
    ]
    DEPRECATED_MODELS = {
        "nvidia/nemotron-3.5-decision-8b",        # HTTP 404 Not Found on NIM catalog
        "meta/llama-3.2-11b-vision-instruct",     # Removed from NVIDIA NIM catalog
        "openai/gpt-oss-20b",                     # Removed from NVIDIA NIM catalog
        "google/gemma-3-12b-it",                  # Returns HTTP 404
        "google/gemma-3-4b-it",                   # Returns HTTP 404
        "moonshotai/kimi-k3.1-pro",               # Consistently ReadTimeout >12s
        "z-ai/glm-5.3-flash",                     # Consistently ReadTimeout >12s
    }

    _cooldowns: Dict[str, float] = {}

    @classmethod
    def is_available(cls, model: str) -> bool:
        if not model or model in cls.DEPRECATED_MODELS:
            return False
        return time.time() >= cls._cooldowns.get(model, 0.0)

    @classmethod
    def mark_failed(cls, model: str, seconds: float = 300.0):
        if model:
            cls._cooldowns[model] = time.time() + seconds

    @classmethod
    def build_candidates(cls, preferred: Optional[str] = None, role: str = "fast") -> List[str]:
        base = cls.FLAGSHIP_CASCADE if role == "flagship" else cls.FAST_CASCADE
        ordered = []
        if preferred and preferred not in cls.DEPRECATED_MODELS:
            ordered.append(preferred)
        for m in base:
            if m not in ordered:
                ordered.append(m)
        avail = [m for m in ordered if cls.is_available(m)]
        return avail if avail else list(cls.FAST_CASCADE)


async def call_nvidia_nim_json(
    api_key: str,
    endpoint: str,
    system_prompt: str,
    user_prompt: str,
    preferred_model: Optional[str] = None,
    role: str = "fast",
    max_tokens: int = 500,
    timeout_s: float = 8.0,
    required_keys: Optional[List[str]] = None,
) -> Dict[str, Any]:
    """
    Calls the fastest healthy live NVIDIA NIM model and returns:
      {"ok": bool, "model": str, "parsed": dict, "raw_text": str, "reasoning_cot": str, "latency_ms": int}
    Automatically sets enable_thinking=False for nemotron-3.5-lightning-30b-a3b so it returns JSON in ~630ms.
    """
    import httpx
    candidates = NvidiaQuotaGuard.build_candidates(preferred_model, role=role)
    url = f"{endpoint.rstrip('/')}/chat/completions"
    headers = {"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"}

    for cand in candidates:
        t0 = time.time()
        try:
            payload: Dict[str, Any] = {
                "model": cand,
                "messages": [
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_prompt},
                ],
                "temperature": 0.1,
                "max_tokens": max_tokens,
            }
            # Disable hidden chain-of-thought token bloat on Nemotron 3/3.5 models to save free daily tokens & respond in ~1s
            if any(k in cand.lower() for k in ("lightning", "ultra", "super")):
                payload["chat_template_kwargs"] = {"enable_thinking": False}
            elif "minimax" in cand.lower():
                payload["max_tokens"] = max(max_tokens, 600)

            eff_timeout = max(timeout_s, 11.0) if "ultra" in cand.lower() else timeout_s
            async with httpx.AsyncClient(timeout=httpx.Timeout(eff_timeout, connect=2.5)) as client:
                resp = await client.post(url, headers=headers, json=payload)

            lat = round((time.time() - t0) * 1000)
            if resp.status_code == 200:
                data = resp.json()
                choice = data.get("choices", [{}])[0].get("message", {})
                parsed = extract_llm_json(choice)
                if isinstance(parsed, dict):
                    for sk in ("safety_score", "stress_test_score", "sentiment_score", "confidence", "consensus_confidence", "monte_carlo_win_rate", "false_breakout_probability"):
                        v = parsed.get(sk)
                        if isinstance(v, (int, float)) and 0.0 < float(v) <= 1.0:
                            parsed[sk] = round(float(v) * 100.0, 1)
                cot = choice.get("reasoning_content") or ""
                raw_text = choice.get("content") or cot
                if parsed and (not required_keys or any(k in parsed for k in required_keys)):
                    return {
                        "ok": True,
                        "model": cand,
                        "parsed": parsed,
                        "raw_text": raw_text,
                        "reasoning_cot": cot,
                        "latency_ms": lat,
                    }
            elif resp.status_code in (404, 429, 503):
                NvidiaQuotaGuard.mark_failed(cand, seconds=600.0)
            else:
                NvidiaQuotaGuard.mark_failed(cand, seconds=180.0)
        except Exception:
            NvidiaQuotaGuard.mark_failed(cand, seconds=180.0)

    return {
        "ok": False,
        "model": candidates[0] if candidates else "nvidia/nemotron-3.5-lightning-30b-a3b",
        "parsed": {},
        "raw_text": "",
        "reasoning_cot": "",
        "latency_ms": 0,
    }

