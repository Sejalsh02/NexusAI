"""Single Nexus AI Platform client wrapper with validation, retries, and usage logging."""

from __future__ import annotations

import base64
import hashlib
import json
import re
import time
from pathlib import Path
from typing import Any, TypeVar

import httpx
from openai import APIStatusError, AuthenticationError, OpenAI, RateLimitError
from pydantic import BaseModel, ValidationError

from backend.config import get_settings
from backend.db import get_cached_response, log_ai_usage, set_cached_response

SchemaT = TypeVar("SchemaT", bound=BaseModel)

# Working Nexus fallback models verified during Phase 0 smoke tests when an upstream
# provider key on the Nexus router returns 401/402.
_NEXUS_FALLBACK_MODEL = {
    "criteria_parse": "nova-micro",
    "patient_message": "nova-micro",
    "extract_text": "gemma-4-e2b",
    "extract_vision": "gemma-4-e2b",
    "stt": "gemma-4-e2b",
}

# Remember models that returned upstream 401/402 in this process so we do not
# waste Nexus rate-limit quota repeating known-broken upstream calls.
_BROKEN_UPSTREAM_MODELS: set[str] = set()

# Explicit output token caps per operation (Phase 4 token optimization).
_MAX_TOKENS_BY_PURPOSE = {
    "criteria_parse": 650,
    "extract_text": 480,
    "extract_vision": 800,
    "patient_message": 200,
}


class NexusCallError(RuntimeError):
    """Raised when a Nexus AI call fails after retry or hits an API/auth/rate error."""


def strip_json_fences(raw_text: str) -> str:
    """Remove optional ```json ... ``` markdown wrappers from model output."""
    text = raw_text.strip()
    fenced = re.match(r"^```(?:json)?\s*(.*?)\s*```$", text, flags=re.DOTALL | re.IGNORECASE)
    if fenced:
        return fenced.group(1).strip()
    return text


def _extract_token_usage(response: Any) -> tuple[int | None, int | None, int | None, int | None]:
    usage = getattr(response, "usage", None)
    if usage is None:
        return None, None, None, None
    input_tokens = getattr(usage, "prompt_tokens", None)
    output_tokens = getattr(usage, "completion_tokens", None)
    total_tokens = getattr(usage, "total_tokens", None)
    reasoning_tokens = None
    details = getattr(usage, "completion_tokens_details", None)
    if details is not None:
        reasoning_tokens = getattr(details, "reasoning_tokens", None)
    return input_tokens, output_tokens, reasoning_tokens, total_tokens


class NexusClient:
    """Wraps all text, vision, STT, and TTS calls through the Nexus AI Platform."""

    def __init__(self, db_path: Path | None = None) -> None:
        self.settings = get_settings()
        self.db_path = db_path
        if not self.settings.nexus_api_key or self.settings.nexus_api_key == "your_nexus_api_key_here":
            raise NexusCallError("NEXUS_API_KEY is not configured in backend environment.")
        self._client = OpenAI(
            api_key=self.settings.nexus_api_key,
            base_url=self.settings.nexus_base_url,
            max_retries=0,
            http_client=httpx.Client(timeout=35.0),
        )

    def _call_chat_validated(
        self,
        *,
        purpose: str,
        model: str,
        messages: list[dict[str, Any]],
        schema_cls: type[SchemaT],
        max_tokens: int | None = None,
        use_cache: bool = True,
    ) -> tuple[SchemaT, dict[str, Any]]:
        """
        Execute a chat completion and validate JSON against a Pydantic schema.

        Uses SQLite response caching (when use_cache=True), enforces max_tokens output
        limits, requests JSON object mode, retries once on invalid JSON/schema validation,
        and falls back once within Nexus models on upstream 401/402 errors.
        """
        effective_max_tokens = max_tokens if max_tokens is not None else _MAX_TOKENS_BY_PURPOSE.get(purpose)
        cache_payload = json.dumps({"purpose": purpose, "model": model, "messages": messages}, sort_keys=True)
        cache_key = hashlib.sha256(cache_payload.encode("utf-8")).hexdigest()

        if use_cache:
            cached = get_cached_response(cache_key, db_path=self.db_path)
            if cached:
                try:
                    validated = schema_cls.model_validate_json(cached["response_json"])
                    log_ai_usage(
                        purpose=f"{purpose}_cache_hit",
                        requested_model=model,
                        model_used=cached["model_used"],
                        latency_ms=0,
                        success=True,
                        input_tokens=0,
                        output_tokens=0,
                        reasoning_tokens=0,
                        total_tokens=0,
                        db_path=self.db_path,
                    )
                    return validated, {
                        "model_used": cached["model_used"],
                        "cached": True,
                        "input_tokens": 0,
                        "output_tokens": 0,
                        "reasoning_tokens": 0,
                        "total_tokens": 0,
                        "latency_ms": 0,
                    }
                except ValidationError:
                    pass

        current_model = model
        fallback = _NEXUS_FALLBACK_MODEL.get(purpose)
        if current_model in _BROKEN_UPSTREAM_MODELS and fallback and fallback != current_model:
            current_model = fallback
        fallback_used = current_model != model
        use_json_mode = current_model in ("gemma-4-e2b", "nova-micro")
        attempt = 0

        while attempt < 2:
            attempt += 1
            start = time.perf_counter()
            kwargs: dict[str, Any] = {
                "model": current_model,
                "messages": messages,
                "temperature": 0.0,
            }
            if effective_max_tokens is not None:
                kwargs["max_tokens"] = effective_max_tokens
            if use_json_mode:
                kwargs["response_format"] = {"type": "json_object"}

            try:
                resp = self._client.chat.completions.create(**kwargs)
                latency_ms = int((time.perf_counter() - start) * 1000)
                in_tok, out_tok, reason_tok, tot_tok = _extract_token_usage(resp)
                raw_content = resp.choices[0].message.content or ""

                try:
                    parsed_dict = json.loads(strip_json_fences(raw_content))
                    validated = schema_cls.model_validate(parsed_dict)
                    log_ai_usage(
                        purpose=purpose,
                        requested_model=model,
                        model_used=current_model,
                        latency_ms=latency_ms,
                        success=True,
                        input_tokens=in_tok,
                        output_tokens=out_tok,
                        reasoning_tokens=reason_tok,
                        total_tokens=tot_tok,
                        db_path=self.db_path,
                    )
                    if use_cache:
                        set_cached_response(
                            cache_key=cache_key,
                            purpose=purpose,
                            model_used=current_model,
                            response_json=validated.model_dump_json(),
                            db_path=self.db_path,
                        )
                    return validated, {
                        "model_used": current_model,
                        "cached": False,
                        "input_tokens": in_tok,
                        "output_tokens": out_tok,
                        "reasoning_tokens": reason_tok,
                        "total_tokens": tot_tok,
                        "latency_ms": latency_ms,
                    }
                except (json.JSONDecodeError, ValidationError) as parse_err:
                    log_ai_usage(
                        purpose=purpose,
                        requested_model=model,
                        model_used=current_model,
                        latency_ms=latency_ms,
                        success=False,
                        input_tokens=in_tok,
                        output_tokens=out_tok,
                        reasoning_tokens=reason_tok,
                        total_tokens=tot_tok,
                        error_message=f"Schema validation error: {parse_err}",
                        db_path=self.db_path,
                    )
                    if attempt >= 2:
                        raise NexusCallError(
                            f"Model '{current_model}' returned invalid structured output after retry."
                        ) from parse_err

            except (AuthenticationError, APIStatusError) as api_err:
                latency_ms = int((time.perf_counter() - start) * 1000)
                status_code = getattr(api_err, "status_code", None)
                log_ai_usage(
                    purpose=purpose,
                    requested_model=model,
                    model_used=current_model,
                    latency_ms=latency_ms,
                    success=False,
                    error_message=f"{type(api_err).__name__} ({status_code}): {api_err}",
                    db_path=self.db_path,
                )
                if status_code == 400 and use_json_mode:
                    use_json_mode = False
                    attempt = 0
                    continue
                fallback = _NEXUS_FALLBACK_MODEL.get(purpose)
                if status_code in (401, 402) and not fallback_used and fallback and fallback != current_model:
                    _BROKEN_UPSTREAM_MODELS.add(current_model)
                    fallback_used = True
                    current_model = fallback
                    use_json_mode = current_model in ("gemma-4-e2b", "nova-micro")
                    attempt = 0  # Give the working Nexus fallback model a clean retry budget.
                    continue
                if isinstance(api_err, RateLimitError) or status_code == 429:
                    raise NexusCallError(
                        "Nexus API rate limit reached (10 req/min). Please wait a few seconds and try again."
                    ) from api_err
                raise NexusCallError(f"Nexus API error ({status_code}): {api_err}") from api_err

            except Exception as exc:
                latency_ms = int((time.perf_counter() - start) * 1000)
                log_ai_usage(
                    purpose=purpose,
                    requested_model=model,
                    model_used=current_model,
                    latency_ms=latency_ms,
                    success=False,
                    error_message=f"{type(exc).__name__}: {exc}",
                    db_path=self.db_path,
                )
                raise NexusCallError(f"Nexus call failed: {exc}") from exc

        raise NexusCallError("Nexus structured call failed unexpectedly.")

    def parse_criteria(
        self, system_prompt: str, user_prompt: str, schema_cls: type[SchemaT], *, use_cache: bool = True
    ) -> tuple[SchemaT, dict[str, Any]]:
        return self._call_chat_validated(
            purpose="criteria_parse",
            model=self.settings.model_criteria,
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
            schema_cls=schema_cls,
            use_cache=use_cache,
        )

    def extract_from_text(
        self, system_prompt: str, user_prompt: str, schema_cls: type[SchemaT], *, use_cache: bool = True
    ) -> tuple[SchemaT, dict[str, Any]]:
        return self._call_chat_validated(
            purpose="extract_text",
            model=self.settings.model_extraction,
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
            schema_cls=schema_cls,
            use_cache=use_cache,
        )

    def vision_transcribe_and_extract(
        self,
        system_prompt: str,
        user_prompt: str,
        image_bytes: bytes,
        mime_type: str,
        schema_cls: type[SchemaT],
        *,
        use_cache: bool = True,
    ) -> tuple[SchemaT, dict[str, Any]]:
        encoded = base64.b64encode(image_bytes).decode("ascii")
        data_url = f"data:{mime_type};base64,{encoded}"
        return self._call_chat_validated(
            purpose="extract_vision",
            model=self.settings.model_vision,
            messages=[
                {"role": "system", "content": system_prompt},
                {
                    "role": "user",
                    "content": [
                        {"type": "text", "text": user_prompt},
                        {"type": "image_url", "image_url": {"url": data_url}},
                    ],
                },
            ],
            schema_cls=schema_cls,
            use_cache=use_cache,
        )

    def generate_patient_message(
        self, system_prompt: str, user_prompt: str, schema_cls: type[SchemaT], *, use_cache: bool = True
    ) -> tuple[SchemaT, dict[str, Any]]:
        return self._call_chat_validated(
            purpose="patient_message",
            model=self.settings.model_patient_message,
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
            schema_cls=schema_cls,
            use_cache=use_cache,
        )

    def transcribe_audio(
        self, audio_path: Path, audio_format: str, audio_seconds: float | None = None
    ) -> tuple[str, dict[str, Any]]:
        """
        Transcribe coordinator voice dictation via Nexus STT.

        Tries configured NEXUS_MODEL_STT (whisper-1); if Nexus returns upstream 401/402
        and audio is MP3, falls back to gemma-4-e2b input_audio on Nexus.
        """
        requested_model = self.settings.model_stt
        start = time.perf_counter()

        if requested_model == "whisper-1":
            try:
                with audio_path.open("rb") as f:
                    resp = self._client.audio.transcriptions.create(model="whisper-1", file=f)
                latency_ms = int((time.perf_counter() - start) * 1000)
                transcript = (getattr(resp, "text", "") or "").strip()
                log_ai_usage(
                    purpose="stt",
                    requested_model="whisper-1",
                    model_used="whisper-1",
                    latency_ms=latency_ms,
                    success=bool(transcript),
                    audio_seconds=audio_seconds,
                    db_path=self.db_path,
                )
                return transcript, {"model_used": "whisper-1", "latency_ms": latency_ms, "audio_seconds": audio_seconds}
            except (AuthenticationError, APIStatusError) as api_err:
                latency_ms = int((time.perf_counter() - start) * 1000)
                status_code = getattr(api_err, "status_code", None)
                log_ai_usage(
                    purpose="stt",
                    requested_model="whisper-1",
                    model_used="whisper-1",
                    latency_ms=latency_ms,
                    success=False,
                    audio_seconds=audio_seconds,
                    error_message=f"{type(api_err).__name__} ({status_code}): {api_err}",
                    db_path=self.db_path,
                )
                if status_code not in (401, 402):
                    raise NexusCallError(f"Nexus STT error ({status_code}): {api_err}") from api_err
                # Fall through to gemma-4-e2b on Nexus when whisper-1 upstream key is down.

        if audio_format.lower() != "mp3":
            raise NexusCallError(
                "Nexus whisper-1 is currently unavailable (401 upstream); "
                "Nexus gemma-4-e2b audio transcription supports MP3 files. Please upload an .mp3 recording."
            )

        start = time.perf_counter()
        encoded = base64.b64encode(audio_path.read_bytes()).decode("ascii")
        try:
            resp = self._client.chat.completions.create(
                model=_NEXUS_FALLBACK_MODEL["stt"],
                messages=[
                    {
                        "role": "system",
                        "content": "Transcribe the spoken clinical note verbatim. Output only the transcript text.",
                    },
                    {
                        "role": "user",
                        "content": [
                            {"type": "text", "text": "Transcribe this audio recording verbatim."},
                            {"type": "input_audio", "input_audio": {"data": encoded, "format": "mp3"}},
                        ],
                    },
                ],
                temperature=0.0,
            )
            latency_ms = int((time.perf_counter() - start) * 1000)
            in_tok, out_tok, reason_tok, tot_tok = _extract_token_usage(resp)
            transcript = (resp.choices[0].message.content or "").strip()
            log_ai_usage(
                purpose="stt",
                requested_model=requested_model,
                model_used=_NEXUS_FALLBACK_MODEL["stt"],
                latency_ms=latency_ms,
                success=bool(transcript),
                input_tokens=in_tok,
                output_tokens=out_tok,
                reasoning_tokens=reason_tok,
                total_tokens=tot_tok,
                audio_seconds=audio_seconds,
                db_path=self.db_path,
            )
            return transcript, {
                "model_used": _NEXUS_FALLBACK_MODEL["stt"],
                "latency_ms": latency_ms,
                "audio_seconds": audio_seconds,
                "total_tokens": tot_tok,
            }
        except Exception as exc:
            latency_ms = int((time.perf_counter() - start) * 1000)
            log_ai_usage(
                purpose="stt",
                requested_model=requested_model,
                model_used=_NEXUS_FALLBACK_MODEL["stt"],
                latency_ms=latency_ms,
                success=False,
                audio_seconds=audio_seconds,
                error_message=f"{type(exc).__name__}: {exc}",
                db_path=self.db_path,
            )
            raise NexusCallError(f"Nexus audio transcription failed: {exc}") from exc

    def synthesize_speech(self, text: str, out_path: Path) -> dict[str, Any]:
        """Generate MP3 speech audio via Nexus polly-standard and log character count."""
        model = self.settings.model_tts
        voice = self.settings.tts_voice
        start = time.perf_counter()
        try:
            resp = self._client.audio.speech.create(
                model=model,
                voice=voice,
                input=text,
                response_format="mp3",
            )
            audio_bytes = resp.read()
            out_path.parent.mkdir(parents=True, exist_ok=True)
            out_path.write_bytes(audio_bytes)
            latency_ms = int((time.perf_counter() - start) * 1000)
            log_ai_usage(
                purpose="tts",
                requested_model=model,
                model_used=model,
                latency_ms=latency_ms,
                success=len(audio_bytes) > 0,
                characters=len(text),
                db_path=self.db_path,
            )
            return {
                "model_used": model,
                "voice": voice,
                "characters": len(text),
                "bytes": len(audio_bytes),
                "latency_ms": latency_ms,
            }
        except Exception as exc:
            latency_ms = int((time.perf_counter() - start) * 1000)
            log_ai_usage(
                purpose="tts",
                requested_model=model,
                model_used=model,
                latency_ms=latency_ms,
                success=False,
                characters=len(text),
                error_message=f"{type(exc).__name__}: {exc}",
                db_path=self.db_path,
            )
            raise NexusCallError(f"Nexus TTS failed: {exc}") from exc

