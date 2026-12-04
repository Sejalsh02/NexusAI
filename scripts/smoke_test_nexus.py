"""
Phase 0 Smoke Test for the Nexus AI Platform.

Verifies which models, modalities, response formats, audio formats, and voices
work with the team's NEXUS_API_KEY before Phase 1/2 development begins.

Usage:
    1. Copy .env.example to .env and set NEXUS_API_KEY.
    2. Install deps: pip install -r scripts/requirements-smoke.txt
    3. Run: python scripts/smoke_test_nexus.py

Never prints or logs NEXUS_API_KEY.
"""

from __future__ import annotations

import base64
import json
import os
import sys
import time
from pathlib import Path
from typing import Any

from dotenv import load_dotenv
import httpx
from openai import OpenAI
from PIL import Image, ImageDraw

ROOT_DIR = Path(__file__).resolve().parent.parent
OUTPUT_DIR = Path(__file__).resolve().parent / "smoke_output"

TEXT_MODELS = [
    "gemini-3.1-flash-lite",
    "gpt-5-nano",
    "claude-haiku-5-5",
    "gemma-4-e2b",
    "gpt-6-luna",
    "nova-micro",
    "mistral-7b-instruct",
    "llama3-8b-instruct",
]

VISION_MODELS = [
    "gemini-3.1-flash-lite",
    "gpt-5-nano",
    "claude-haiku-5-5",
    "gemma-4-e2b",
    "gpt-6-luna",
]

TTS_MODEL = "polly-standard"
TTS_VOICES_TO_TEST = ["Joanna", "Matthew", "alloy"]
TTS_FORMATS_TO_TEST = ["mp3", "wav"]
STT_MODEL = "whisper-1"
PACE_SECONDS = float(os.getenv("SMOKE_PACE_SECONDS", "6.5"))


def make_client() -> OpenAI:
    """Create an OpenAI-compatible client pointed exclusively at Nexus AI."""
    load_dotenv(ROOT_DIR / ".env")
    api_key = os.getenv("NEXUS_API_KEY", "").strip()
    base_url = os.getenv("NEXUS_API_BASE_URL", "https://nexusapi.navigatelabs.ai/v1").strip()

    if not api_key or api_key == "your_nexus_api_key_here":
        print(
            "ERROR: NEXUS_API_KEY is missing or still set to the placeholder in .env.\n"
            "Copy .env.example to .env, add your real NEXUS_API_KEY, and re-run.",
            file=sys.stderr,
        )
        sys.exit(1)

    return OpenAI(
        api_key=api_key,
        base_url=base_url,
        max_retries=0,
        http_client=httpx.Client(timeout=20.0),
    )


def extract_usage(response: Any) -> dict[str, Any]:
    """Extract token usage (including reasoning tokens if Nexus returns them)."""
    usage = getattr(response, "usage", None)
    if usage is None:
        return {"raw": None}

    data: dict[str, Any] = {
        "prompt_tokens": getattr(usage, "prompt_tokens", None),
        "completion_tokens": getattr(usage, "completion_tokens", None),
        "total_tokens": getattr(usage, "total_tokens", None),
    }
    details = getattr(usage, "completion_tokens_details", None)
    if details is not None:
        data["reasoning_tokens"] = getattr(details, "reasoning_tokens", None)
    return data


def create_synthetic_lab_images() -> dict[str, Path]:
    """Generate small synthetic clinical note images (PNG and JPEG) for vision tests."""
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    img = Image.new("RGB", (760, 240), color=(255, 255, 255))
    draw = ImageDraw.Draw(img)
    lines = [
        "SYNTHETIC CLINIC SUMMARY (TEST ONLY)",
        "Patient Age: 54 years",
        "Lab HbA1c: 8.2 %",
        "eGFR: 62 mL/min/1.73m2",
        "Medications: Metformin 500mg. No current insulin use.",
    ]
    y = 24
    for line in lines:
        draw.text((24, y), line, fill=(20, 20, 20))
        y += 38

    png_path = OUTPUT_DIR / "synthetic_note.png"
    jpg_path = OUTPUT_DIR / "synthetic_note.jpg"
    img.save(png_path, format="PNG")
    img.save(jpg_path, format="JPEG", quality=92)
    return {"png": png_path, "jpg": jpg_path}


def encode_image_data_url(path: Path, mime_type: str) -> str:
    encoded = base64.b64encode(path.read_bytes()).decode("ascii")
    return f"data:{mime_type};base64,{encoded}"


def test_text_chat(client: OpenAI, model: str, use_json_mode: bool) -> dict[str, Any]:
    """Test plain text completion or JSON response_format on one model."""
    start = time.perf_counter()
    kwargs: dict[str, Any] = {
        "model": model,
        "messages": [
            {
                "role": "system",
                "content": (
                    "Return only valid JSON with keys: age (int), hba1c (float), "
                    "on_insulin (bool). Do not add markdown fences."
                ),
            },
            {
                "role": "user",
                "content": "Patient is 54 years old, HbA1c 8.2%, no current insulin use.",
            },
        ],
    }
    if use_json_mode:
        kwargs["response_format"] = {"type": "json_object"}

    try:
        resp = client.chat.completions.create(**kwargs)
        latency = round(time.perf_counter() - start, 3)
        content = (resp.choices[0].message.content or "").strip()
        parsed_ok = False
        try:
            json.loads(content)
            parsed_ok = True
        except json.JSONDecodeError:
            parsed_ok = False
        return {
            "ok": True,
            "model": model,
            "json_mode": use_json_mode,
            "latency_s": latency,
            "valid_json": parsed_ok,
            "usage": extract_usage(resp),
            "preview": content[:180],
        }
    except Exception as exc:
        return {
            "ok": False,
            "model": model,
            "json_mode": use_json_mode,
            "latency_s": round(time.perf_counter() - start, 3),
            "error": f"{type(exc).__name__}: {exc}",
        }


def test_vision(client: OpenAI, model: str, image_path: Path, mime_type: str) -> dict[str, Any]:
    """Test single-call vision transcription + structured field extraction."""
    start = time.perf_counter()
    data_url = encode_image_data_url(image_path, mime_type)
    try:
        resp = client.chat.completions.create(
            model=model,
            messages=[
                {
                    "role": "system",
                    "content": (
                        "Transcribe the image text verbatim and extract age, hba1c, and "
                        "insulin_use as JSON with keys: transcription, age, hba1c, insulin_use."
                    ),
                },
                {
                    "role": "user",
                    "content": [
                        {"type": "text", "text": "Read this synthetic summary image."},
                        {"type": "image_url", "image_url": {"url": data_url}},
                    ],
                },
            ],
        )
        latency = round(time.perf_counter() - start, 3)
        content = (resp.choices[0].message.content or "").strip()
        return {
            "ok": True,
            "model": model,
            "format": mime_type,
            "latency_s": latency,
            "usage": extract_usage(resp),
            "preview": content[:220],
        }
    except Exception as exc:
        return {
            "ok": False,
            "model": model,
            "format": mime_type,
            "latency_s": round(time.perf_counter() - start, 3),
            "error": f"{type(exc).__name__}: {exc}",
        }


def test_tts(client: OpenAI, voice: str, audio_format: str) -> dict[str, Any]:
    """Test polly-standard text-to-speech with a specific voice and format."""
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    text = (
        "Hello. Pre-screening update: we still need your recent HbA1c test date "
        "before the coordinator can review your record."
    )
    out_file = OUTPUT_DIR / f"tts_{voice}.{audio_format}"
    start = time.perf_counter()
    try:
        resp = client.audio.speech.create(
            model=TTS_MODEL,
            voice=voice,
            input=text,
            response_format=audio_format,
        )
        audio_bytes = resp.read()
        out_file.write_bytes(audio_bytes)
        latency = round(time.perf_counter() - start, 3)
        return {
            "ok": len(audio_bytes) > 0,
            "model": TTS_MODEL,
            "voice": voice,
            "format": audio_format,
            "characters": len(text),
            "bytes": len(audio_bytes),
            "file": str(out_file.relative_to(ROOT_DIR)),
            "latency_s": latency,
        }
    except Exception as exc:
        return {
            "ok": False,
            "model": TTS_MODEL,
            "voice": voice,
            "format": audio_format,
            "characters": len(text),
            "latency_s": round(time.perf_counter() - start, 3),
            "error": f"{type(exc).__name__}: {exc}",
        }


def test_stt(client: OpenAI, audio_path: Path) -> dict[str, Any]:
    """Test whisper-1 speech-to-text on an audio file."""
    start = time.perf_counter()
    try:
        with audio_path.open("rb") as f:
            resp = client.audio.transcriptions.create(model=STT_MODEL, file=f)
        latency = round(time.perf_counter() - start, 3)
        text = getattr(resp, "text", str(resp))
        return {
            "ok": bool(text.strip()),
            "model": STT_MODEL,
            "file": str(audio_path.relative_to(ROOT_DIR)),
            "latency_s": latency,
            "transcript": text.strip(),
            "usage": extract_usage(resp),
        }
    except Exception as exc:
        return {
            "ok": False,
            "model": STT_MODEL,
            "file": str(audio_path.relative_to(ROOT_DIR)),
            "latency_s": round(time.perf_counter() - start, 3),
            "error": f"{type(exc).__name__}: {exc}",
        }


def main() -> None:
    import argparse
    import wave

    parser = argparse.ArgumentParser(description="Nexus AI Phase 0 Smoke Test")
    parser.add_argument(
        "--skip-known-broken",
        action="store_true",
        help="Skip models/calls already known to fail upstream auth/billing, and pace calls to avoid 10 req/min 429.",
    )
    args = parser.parse_args()

    client = make_client()
    images = create_synthetic_lab_images()
    report: dict[str, Any] = {
        "text_plain": [],
        "text_json_mode": [],
        "vision": [],
        "tts": [],
        "stt": [],
    }

    def pace() -> None:
        if PACE_SECONDS > 0:
            time.sleep(PACE_SECONDS)

    text_list = (
        ["gemma-4-e2b", "gpt-6-luna", "nova-micro", "mistral-7b-instruct", "llama3-8b-instruct"]
        if args.skip_known_broken
        else TEXT_MODELS
    )
    json_list = (
        ["gemma-4-e2b", "gpt-6-luna", "nova-micro"]
        if args.skip_known_broken
        else ["gemini-3.1-flash-lite", "gpt-5-nano", "claude-haiku-5-5", "gemma-4-e2b", "nova-micro"]
    )
    vision_list = (
        ["gemma-4-e2b", "gpt-6-luna"]
        if args.skip_known_broken
        else VISION_MODELS
    )

    print("\n=== 1. Text Chat Completions (plain prompt JSON) ===")
    for model in text_list:
        res = test_text_chat(client, model, use_json_mode=False)
        report["text_plain"].append(res)
        status = "PASS" if res["ok"] else "FAIL"
        print(f"  [{status}] {model:24s} latency={res['latency_s']}s usage={res.get('usage', res.get('error'))}")
        pace()

    print("\n=== 2. Text Chat Completions (response_format=json_object) ===")
    for model in json_list:
        res = test_text_chat(client, model, use_json_mode=True)
        report["text_json_mode"].append(res)
        status = "PASS" if res["ok"] else "FAIL"
        print(f"  [{status}] {model:24s} latency={res['latency_s']}s info={res.get('valid_json', res.get('error'))}")
        pace()

    print("\n=== 3. Vision (base64 image_url, single-call transcribe + extract) ===")
    for model in vision_list:
        for fmt_key, mime in [("png", "image/png"), ("jpg", "image/jpeg")]:
            res = test_vision(client, model, images[fmt_key], mime)
            report["vision"].append(res)
            status = "PASS" if res["ok"] else "FAIL"
            info = res.get("preview", res.get("error"))
            print(f"  [{status}] {model:24s} ({fmt_key}) latency={res['latency_s']}s info={info}")
            pace()

    print("\n=== 4. Text-to-Speech (polly-standard voices & formats) ===")
    generated_audio: list[Path] = []
    for voice in TTS_VOICES_TO_TEST:
        for fmt in TTS_FORMATS_TO_TEST:
            res = test_tts(client, voice, fmt)
            report["tts"].append(res)
            status = "PASS" if res["ok"] else "FAIL"
            info = f"bytes={res.get('bytes')}" if res["ok"] else res.get("error")
            print(f"  [{status}] voice={voice:10s} fmt={fmt:4s} latency={res['latency_s']}s {info}")
            if res["ok"]:
                generated_audio.append(ROOT_DIR / res["file"])
            pace()

    print("\n=== 5. Speech-to-Text (whisper-1) ===")
    if not generated_audio:
        # Create a tiny valid 16kHz mono silent WAV so we still probe whisper-1 endpoint behavior.
        fallback_wav = OUTPUT_DIR / "silent_probe.wav"
        with wave.open(str(fallback_wav), "wb") as wf:
            wf.setnchannels(1)
            wf.setsampwidth(2)
            wf.setframerate(16000)
            wf.writeframes(b"\x00\x00" * 16000)
        generated_audio.append(fallback_wav)

    for audio_file in generated_audio[:2]:
        res = test_stt(client, audio_file)
        report["stt"].append(res)
        status = "PASS" if res["ok"] else "FAIL"
        print(f"  [{status}] {audio_file.name:20s} latency={res['latency_s']}s info={res.get('transcript', res.get('error'))}")
        pace()

    report_path = OUTPUT_DIR / "smoke_report.json"
    report_path.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(f"\nSaved full smoke test report to: {report_path.relative_to(ROOT_DIR)}")


if __name__ == "__main__":
    main()

