#!/usr/bin/env python3

import importlib
import json
import mimetypes
import os
import re
import shutil
import subprocess
import tempfile
import urllib.error
import urllib.request
import uuid
import wave
from pathlib import Path
from types import SimpleNamespace

from env_utils import load_dotenv
from volcengine_transcribe import (
    DEFAULT_ENDPOINT as VOLCENGINE_DEFAULT_ENDPOINT,
    DEFAULT_RESOURCE_ID as VOLCENGINE_DEFAULT_RESOURCE_ID,
    build_request_body as build_volcengine_request_body,
    ensure_args as ensure_volcengine_args,
    send_request as send_volcengine_request,
)


TRANSCRIPT_SCHEMA_VERSION = "codex.video-transcript.v1"
DEFAULT_AUTO_BACKEND_ORDER = [
    "whisperkit",
    "faster-whisper",
    "whisper-cpp",
    "vosk",
    "volcengine",
    "openai",
]
BACKEND_CHOICES = ["auto", *DEFAULT_AUTO_BACKEND_ORDER]
DEFAULT_FASTER_WHISPER_MODEL = "tiny"
DEFAULT_FASTER_WHISPER_DEVICE = "auto"
DEFAULT_FASTER_WHISPER_COMPUTE_TYPE = "int8"
DEFAULT_OPENAI_MODEL = "whisper-1"
DEFAULT_OPENAI_BASE_URL = "https://api.openai.com/v1"
DEFAULT_WHISPER_CPP_CLI = "whisper-cli"
DEFAULT_WHISPERKIT_CLI = "whisperkit-cli"
DEFAULT_WHISPERKIT_PROFILE = "fast"
DEFAULT_VOSK_SAMPLE_RATE = 16000
TERMINAL_PUNCTUATION = ".!?。！？"
REPO_ROOT = Path(__file__).resolve().parents[1]


def clean_text(value):
    return re.sub(r"\s+", " ", (value or "")).strip()


def clean_whisperkit_text(value):
    cleaned = re.sub(r"<\|[^|>]+\|>", " ", value or "")
    return clean_text(cleaned)


def env_flag(name, default=False):
    raw = os.environ.get(name, "")
    if not raw:
        return default
    return raw.strip().lower() in {"1", "true", "yes", "on"}


def preview_secret(value):
    if not value:
        return ""
    if len(value) <= 8:
        return value
    return f"{value[:4]}...{value[-4:]}"


def resolve_tool_path(command_name):
    direct = shutil.which(command_name)
    if direct:
        return direct

    if os.name == "nt":
        local_appdata = os.environ.get("LOCALAPPDATA", "")
        if local_appdata:
            winget_link = (
                Path(local_appdata)
                / "Microsoft"
                / "WinGet"
                / "Links"
                / f"{command_name}.exe"
            )
            if winget_link.exists():
                return str(winget_link)
    return None


def first_existing_path(candidates):
    for candidate in candidates:
        if not candidate:
            continue
        resolved = Path(candidate).expanduser()
        if resolved.exists():
            return resolved.resolve()
    return None


def whisperkit_profile_model_name(profile):
    return "openai_whisper-base" if profile == "fast" else "openai_whisper-small"


def whisperkit_model_candidates(profile):
    model_name = whisperkit_profile_model_name(profile)
    return [
        REPO_ROOT / "models" / "whisperkit" / model_name,
        REPO_ROOT / "models" / model_name,
        Path.home() / "Library" / "Caches" / "whisperkit" / "models" / "argmaxinc" / "whisperkit-coreml" / model_name,
        Path.home() / "Library" / "Caches" / "WhisperKit" / "models" / "argmaxinc" / "whisperkit-coreml" / model_name,
        Path.home() / ".cache" / "whisperkit" / "models" / "argmaxinc" / "whisperkit-coreml" / model_name,
    ]


def whisperkit_tokenizer_candidates():
    return [
        REPO_ROOT / "models" / "whisperkit-tokenizers",
        REPO_ROOT / "models" / "whisperkit" / "tokenizers",
        Path.home() / "Library" / "Caches" / "whisperkit" / "tokenizers",
        Path.home() / "Library" / "Caches" / "WhisperKit" / "tokenizers",
        Path.home() / ".cache" / "whisperkit" / "tokenizers",
    ]


def probe_optional_module(module_name):
    try:
        module = importlib.import_module(module_name)
    except Exception as exc:
        return None, "", str(exc)
    return module, getattr(module, "__version__", ""), ""


def path_or_empty(path_value):
    if not path_value:
        return ""
    return os.fspath(path_value)


def seconds_to_ms(value):
    return int(round(float(value) * 1000.0))


def safe_int_ms(value):
    return int(round(float(value or 0)))


def ensure_time_range(start_ms, end_ms):
    start_ms = max(0, int(start_ms))
    end_ms = max(start_ms, int(end_ms))
    return start_ms, end_ms


def make_word_payload(text, start_ms, end_ms, confidence=None):
    start_ms, end_ms = ensure_time_range(start_ms, end_ms)
    payload = {
        "text": clean_text(text),
        "start_time": start_ms,
        "end_time": end_ms,
    }
    if confidence is not None:
        payload["confidence"] = confidence
    return payload


def make_utterance_payload(index, text, start_ms, end_ms, words=None, confidence=None):
    words = words or []
    if words and (start_ms is None or end_ms is None):
        start_ms = words[0]["start_time"]
        end_ms = words[-1]["end_time"]
    start_ms, end_ms = ensure_time_range(start_ms or 0, end_ms or 0)
    text = clean_text(text)
    if not text and words:
        text = clean_text(" ".join(word["text"] for word in words))
    payload = {
        "id": index,
        "text": text,
        "start_time": start_ms,
        "end_time": end_ms,
    }
    if words:
        payload["words"] = words
    if confidence is not None:
        payload["confidence"] = confidence
    return payload


def finalize_transcript_payload(backend, utterances, text="", language="", metadata=None):
    normalized = []
    full_text_parts = []
    for index, item in enumerate(utterances, start=1):
        words = []
        for raw_word in item.get("words") or []:
            text_value = clean_text(raw_word.get("text", ""))
            if not text_value:
                continue
            words.append(
                make_word_payload(
                    text_value,
                    raw_word.get("start_time", 0),
                    raw_word.get("end_time", 0),
                    raw_word.get("confidence"),
                )
            )
        utterance = make_utterance_payload(
            index,
            item.get("text", ""),
            item.get("start_time", 0),
            item.get("end_time", 0),
            words=words,
            confidence=item.get("confidence"),
        )
        if utterance["text"]:
            full_text_parts.append(utterance["text"])
        normalized.append(utterance)

    final_text = clean_text(text) or clean_text(" ".join(full_text_parts))
    payload = {
        "schema_version": TRANSCRIPT_SCHEMA_VERSION,
        "backend": backend,
        "text": final_text,
        "utterances": normalized,
    }
    if language:
        payload["language"] = language
    if metadata:
        payload["metadata"] = metadata
    return payload


def attach_words_to_segments(segments, words):
    if not segments or not words:
        return [[] for _ in segments]
    attached = [[] for _ in segments]
    word_index = 0
    for segment_index, segment in enumerate(segments):
        start_ms = segment["start_time"]
        end_ms = segment["end_time"]
        while word_index < len(words) and words[word_index]["end_time"] <= start_ms:
            word_index += 1

        probe_index = word_index
        while probe_index < len(words) and words[probe_index]["start_time"] < end_ms:
            word = words[probe_index]
            overlaps = word["end_time"] > start_ms and word["start_time"] < end_ms
            if overlaps:
                attached[segment_index].append(word)
            probe_index += 1
    return attached


def group_words_into_utterances(words, gap_threshold_ms=900, max_duration_ms=10000):
    utterances = []
    current_words = []

    def flush():
        if not current_words:
            return
        utterances.append(
            {
                "text": clean_text(" ".join(word["text"] for word in current_words)),
                "start_time": current_words[0]["start_time"],
                "end_time": current_words[-1]["end_time"],
                "words": list(current_words),
            }
        )
        current_words.clear()

    for word in words:
        if current_words:
            previous = current_words[-1]
            gap_ms = word["start_time"] - previous["end_time"]
            duration_ms = word["end_time"] - current_words[0]["start_time"]
            should_split = (
                gap_ms >= gap_threshold_ms
                or duration_ms >= max_duration_ms
                or previous["text"].endswith(tuple(TERMINAL_PUNCTUATION))
            )
            if should_split:
                flush()
        current_words.append(word)

    flush()
    return utterances


def parse_srt_timestamp(value):
    match = re.match(r"(\d{2}):(\d{2}):(\d{2})[,.](\d{3})", value.strip())
    if not match:
        raise ValueError(f"Invalid SRT timestamp: {value}")
    hours, minutes, seconds, millis = match.groups()
    total_ms = (
        int(hours) * 3600000
        + int(minutes) * 60000
        + int(seconds) * 1000
        + int(millis)
    )
    return total_ms


def parse_srt_file(path):
    text = Path(path).read_text(encoding="utf-8", errors="replace").strip()
    if not text:
        return []

    utterances = []
    for block in re.split(r"\n\s*\n", text):
        lines = [line.rstrip("\r") for line in block.splitlines() if line.strip()]
        if len(lines) < 2:
            continue
        if "-->" not in lines[1]:
            continue
        start_raw, end_raw = [part.strip() for part in lines[1].split("-->", 1)]
        start_ms = parse_srt_timestamp(start_raw)
        end_ms = parse_srt_timestamp(end_raw)
        utterances.append(
            {
                "text": clean_text(" ".join(lines[2:])),
                "start_time": start_ms,
                "end_time": end_ms,
                "words": [],
            }
        )
    return utterances


def ffprobe_duration_ms(audio_path):
    ffprobe_path = resolve_tool_path("ffprobe")
    if not ffprobe_path:
        return None
    try:
        completed = subprocess.run(
            [
                ffprobe_path,
                "-v",
                "error",
                "-show_entries",
                "format=duration",
                "-of",
                "default=noprint_wrappers=1:nokey=1",
                os.fspath(audio_path),
            ],
            capture_output=True,
            text=True,
            timeout=15,
            check=False,
        )
    except (FileNotFoundError, subprocess.TimeoutExpired, OSError):
        return None

    raw = (completed.stdout or "").strip()
    if not raw:
        return None
    try:
        return seconds_to_ms(raw)
    except ValueError:
        return None


def convert_audio_to_wav(audio_path, wav_path, sample_rate=DEFAULT_VOSK_SAMPLE_RATE):
    ffmpeg_path = resolve_tool_path("ffmpeg")
    if not ffmpeg_path:
        raise SystemExit("ffmpeg is required to prepare WAV audio for Vosk.")
    command = [
        ffmpeg_path,
        "-y",
        "-i",
        os.fspath(audio_path),
        "-vn",
        "-ac",
        "1",
        "-ar",
        str(sample_rate),
        "-c:a",
        "pcm_s16le",
        os.fspath(wav_path),
    ]
    completed = subprocess.run(command, capture_output=True, text=True, check=False)
    if completed.returncode != 0:
        message = (completed.stderr or completed.stdout or "").strip()
        raise SystemExit(f"Failed to convert audio for Vosk: {message}")


def build_status(name, kind, ready, details=None, reasons=None):
    details = details or {}
    reasons = reasons or []
    status = {
        "name": name,
        "kind": kind,
        "ready": bool(ready),
        "details": details,
        "reasons": reasons,
    }
    if ready:
        status["summary"] = "Ready"
    elif reasons:
        status["summary"] = reasons[0]
    else:
        status["summary"] = "Not ready"
    return status


def get_backend_statuses(args=None):
    load_dotenv()

    statuses = []

    whisperkit_cli = (
        getattr(args, "whisperkit_cli", "")
        or os.environ.get("WHISPERKIT_CLI")
        or resolve_tool_path(DEFAULT_WHISPERKIT_CLI)
        or ""
    )
    whisperkit_profile = getattr(args, "whisperkit_profile", "") or os.environ.get(
        "WHISPERKIT_PROFILE", DEFAULT_WHISPERKIT_PROFILE
    )
    whisperkit_tokenizer = getattr(args, "whisperkit_tokenizer_path", "") or os.environ.get(
        "WHISPERKIT_TOKENIZER_PATH", ""
    )
    if not whisperkit_tokenizer:
        discovered_tokenizer = first_existing_path(whisperkit_tokenizer_candidates())
        whisperkit_tokenizer = os.fspath(discovered_tokenizer) if discovered_tokenizer else ""
    whisperkit_model_path = getattr(args, "whisperkit_model_path", "") or os.environ.get(
        "WHISPERKIT_MODEL_PATH",
        os.environ.get(
            "WHISPERKIT_FAST_MODEL_PATH" if whisperkit_profile == "fast" else "WHISPERKIT_QUALITY_MODEL_PATH",
            "",
        ),
    )
    if not whisperkit_model_path:
        discovered_model = first_existing_path(whisperkit_model_candidates(whisperkit_profile))
        whisperkit_model_path = os.fspath(discovered_model) if discovered_model else ""
    whisperkit_reasons = []
    if not whisperkit_cli:
        whisperkit_reasons.append("whisperkit-cli not found. Set WHISPERKIT_CLI or add whisperkit-cli to PATH.")
    if whisperkit_profile not in {"fast", "quality"}:
        whisperkit_reasons.append("WHISPERKIT_PROFILE must be fast or quality.")
    if not whisperkit_tokenizer:
        whisperkit_reasons.append(
            "Set WHISPERKIT_TOKENIZER_PATH or place tokenizers in models/whisperkit-tokenizers or models/whisperkit/tokenizers."
        )
    elif not Path(whisperkit_tokenizer).expanduser().exists():
        whisperkit_reasons.append(f"Configured WhisperKit tokenizer folder was not found: {whisperkit_tokenizer}")
    if not whisperkit_model_path:
        whisperkit_reasons.append(
            "Set WHISPERKIT_FAST_MODEL_PATH / WHISPERKIT_QUALITY_MODEL_PATH or place models under models/whisperkit/."
        )
    elif not Path(whisperkit_model_path).expanduser().exists():
        whisperkit_reasons.append(f"Configured WhisperKit model folder was not found: {whisperkit_model_path}")
    statuses.append(
        build_status(
            "whisperkit",
            "local",
            not whisperkit_reasons,
            details={
                "cli_path": whisperkit_cli,
                "profile": whisperkit_profile,
                "tokenizer_path": whisperkit_tokenizer,
                "model_path": whisperkit_model_path,
            },
            reasons=whisperkit_reasons,
        )
    )

    faster_whisper_model = os.environ.get(
        "FASTER_WHISPER_MODEL", DEFAULT_FASTER_WHISPER_MODEL
    )
    faster_module, faster_version, faster_error = probe_optional_module(
        "faster_whisper"
    )
    faster_details = {"model": faster_whisper_model}
    if faster_version:
        faster_details["module_version"] = faster_version
    faster_reasons = [] if faster_module else [f"Python module unavailable: {faster_error or 'faster_whisper is not installed.'}"]
    statuses.append(
        build_status(
            "faster-whisper",
            "local",
            bool(faster_module),
            details=faster_details,
            reasons=faster_reasons,
        )
    )

    whisper_cpp_cli = (
        getattr(args, "whisper_cpp_cli", "")
        or os.environ.get("WHISPER_CPP_CLI")
        or resolve_tool_path(DEFAULT_WHISPER_CPP_CLI)
        or ""
    )
    whisper_cpp_model = getattr(args, "whisper_cpp_model", "") or os.environ.get("WHISPER_CPP_MODEL", "")
    whisper_cpp_reasons = []
    if not whisper_cpp_cli:
        whisper_cpp_reasons.append("whisper-cli not found. Set WHISPER_CPP_CLI or add whisper-cli to PATH.")
    if not whisper_cpp_model:
        whisper_cpp_reasons.append("Set WHISPER_CPP_MODEL to a ggml model file path.")
    elif not Path(whisper_cpp_model).expanduser().exists():
        whisper_cpp_reasons.append(f"Configured whisper.cpp model was not found: {whisper_cpp_model}")
    statuses.append(
        build_status(
            "whisper-cpp",
            "local",
            not whisper_cpp_reasons,
            details={
                "cli_path": whisper_cpp_cli,
                "model_path": whisper_cpp_model,
            },
            reasons=whisper_cpp_reasons,
        )
    )

    vosk_model_path = os.environ.get("VOSK_MODEL_PATH", "")
    vosk_module, vosk_version, vosk_error = probe_optional_module("vosk")
    vosk_reasons = []
    if not vosk_module:
        vosk_reasons.append(
            f"Python module unavailable: {vosk_error or 'vosk is not installed.'}"
        )
    if not vosk_model_path:
        vosk_reasons.append("Set VOSK_MODEL_PATH to an unpacked Vosk model directory.")
    elif not Path(vosk_model_path).expanduser().exists():
        vosk_reasons.append(f"Configured Vosk model was not found: {vosk_model_path}")
    vosk_details = {"model_path": vosk_model_path}
    if vosk_version:
        vosk_details["module_version"] = vosk_version
    statuses.append(
        build_status(
            "vosk",
            "local",
            not vosk_reasons,
            details=vosk_details,
            reasons=vosk_reasons,
        )
    )

    volcengine_app_id = os.environ.get("VOLCENGINE_APP_ID", "")
    volcengine_access_token = os.environ.get("VOLCENGINE_ACCESS_TOKEN", "")
    volcengine_reasons = []
    if not volcengine_app_id:
        volcengine_reasons.append("Set VOLCENGINE_APP_ID to enable the Volcengine backend.")
    if not volcengine_access_token:
        volcengine_reasons.append(
            "Set VOLCENGINE_ACCESS_TOKEN to enable the Volcengine backend."
        )
    statuses.append(
        build_status(
            "volcengine",
            "cloud",
            not volcengine_reasons,
            details={
                "app_id": preview_secret(volcengine_app_id),
                "access_token": preview_secret(volcengine_access_token),
                "resource_id": os.environ.get(
                    "VOLCENGINE_RESOURCE_ID", VOLCENGINE_DEFAULT_RESOURCE_ID
                ),
            },
            reasons=volcengine_reasons,
        )
    )

    openai_api_key = os.environ.get("OPENAI_API_KEY", "")
    openai_reasons = []
    if not openai_api_key:
        openai_reasons.append("Set OPENAI_API_KEY to enable the OpenAI backend.")
    statuses.append(
        build_status(
            "openai",
            "cloud",
            not openai_reasons,
            details={
                "api_key": preview_secret(openai_api_key),
                "model": os.environ.get("OPENAI_TRANSCRIBE_MODEL", DEFAULT_OPENAI_MODEL),
                "base_url": os.environ.get("OPENAI_BASE_URL", DEFAULT_OPENAI_BASE_URL),
            },
            reasons=openai_reasons,
        )
    )

    return statuses


def choose_backend(requested_backend, args=None):
    statuses = get_backend_statuses(args=args)
    by_name = {status["name"]: status for status in statuses}

    if requested_backend != "auto":
        status = by_name[requested_backend]
        if not status["ready"]:
            reasons = "; ".join(status["reasons"]) or "backend not ready"
            raise SystemExit(
                f"Transcription backend '{requested_backend}' is not ready: {reasons}"
            )
        return requested_backend, statuses

    for backend_name in DEFAULT_AUTO_BACKEND_ORDER:
        if by_name[backend_name]["ready"]:
            return backend_name, statuses

    readable_reasons = []
    for status in statuses:
        reason = "; ".join(status["reasons"]) or "not ready"
        readable_reasons.append(f"{status['name']}: {reason}")
    raise SystemExit(
        "No transcription backend is ready. "
        + " ".join(readable_reasons)
    )


def build_multipart_body(fields, file_field_name, file_path):
    boundary = f"----CodexBoundary{uuid.uuid4().hex}"
    body = bytearray()

    def add_text_field(name, value):
        body.extend(f"--{boundary}\r\n".encode("utf-8"))
        body.extend(
            f'Content-Disposition: form-data; name="{name}"\r\n\r\n'.encode(
                "utf-8"
            )
        )
        body.extend(os.fspath(value).encode("utf-8"))
        body.extend(b"\r\n")

    for name, value in fields:
        if value is None or value == "":
            continue
        if isinstance(value, (list, tuple)):
            for item in value:
                add_text_field(name, item)
        else:
            add_text_field(name, value)

    content_type = mimetypes.guess_type(file_path.name)[0] or "application/octet-stream"
    body.extend(f"--{boundary}\r\n".encode("utf-8"))
    body.extend(
        (
            f'Content-Disposition: form-data; name="{file_field_name}"; '
            f'filename="{file_path.name}"\r\n'
        ).encode("utf-8")
    )
    body.extend(f"Content-Type: {content_type}\r\n\r\n".encode("utf-8"))
    body.extend(file_path.read_bytes())
    body.extend(b"\r\n")
    body.extend(f"--{boundary}--\r\n".encode("utf-8"))
    return boundary, bytes(body)


def normalize_native_utterances(raw_utterances):
    utterances = []
    for item in raw_utterances or []:
        words = []
        for raw_word in item.get("words") or []:
            text = clean_text(raw_word.get("text", ""))
            if not text:
                continue
            words.append(
                {
                    "text": text,
                    "start_time": safe_int_ms(raw_word.get("start_time", 0)),
                    "end_time": safe_int_ms(raw_word.get("end_time", 0)),
                    "confidence": raw_word.get("confidence"),
                }
            )
        utterances.append(
            {
                "text": clean_text(item.get("text", "")),
                "start_time": safe_int_ms(item.get("start_time", 0)),
                "end_time": safe_int_ms(item.get("end_time", 0)),
                "words": words,
                "confidence": item.get("confidence"),
            }
        )
    return utterances


def resolve_whisperkit_profile(args):
    profile = getattr(args, "whisperkit_profile", "") or os.environ.get(
        "WHISPERKIT_PROFILE", DEFAULT_WHISPERKIT_PROFILE
    )
    if profile not in {"fast", "quality"}:
        raise SystemExit("WhisperKit profile must be fast or quality.")
    return profile


def resolve_whisperkit_model_path(args, profile):
    explicit_path = getattr(args, "whisperkit_model_path", "") or os.environ.get("WHISPERKIT_MODEL_PATH", "")
    if explicit_path:
        return Path(explicit_path).expanduser().resolve()

    env_name = "WHISPERKIT_FAST_MODEL_PATH" if profile == "fast" else "WHISPERKIT_QUALITY_MODEL_PATH"
    model_path = os.environ.get(env_name, "")
    if model_path:
        return Path(model_path).expanduser().resolve()

    discovered = first_existing_path(whisperkit_model_candidates(profile))
    if discovered:
        return discovered

    raise SystemExit(
        f"WhisperKit profile '{profile}' requires {env_name}, --whisperkit-model-path, or a repo-local models/whisperkit/{whisperkit_profile_model_name(profile)} folder."
    )


def resolve_whisperkit_tokenizer_path(args):
    tokenizer_path = getattr(args, "whisperkit_tokenizer_path", "") or os.environ.get(
        "WHISPERKIT_TOKENIZER_PATH", ""
    )
    if tokenizer_path:
        return Path(tokenizer_path).expanduser().resolve()

    discovered = first_existing_path(whisperkit_tokenizer_candidates())
    if discovered:
        return discovered

    raise SystemExit(
        "WhisperKit backend requires WHISPERKIT_TOKENIZER_PATH, --whisperkit-tokenizer-path, or a repo-local models/whisperkit-tokenizers folder."
    )


def normalize_whisperkit_segments(segments):
    utterances = []
    for segment in segments or []:
        words = []
        for raw_word in segment.get("words") or []:
            text = clean_whisperkit_text(raw_word.get("word", ""))
            start = raw_word.get("start")
            end = raw_word.get("end")
            if not text or start is None or end is None:
                continue
            words.append(
                {
                    "text": text,
                    "start_time": seconds_to_ms(start),
                    "end_time": seconds_to_ms(end),
                    "confidence": raw_word.get("probability"),
                }
            )
        utterances.append(
            {
                "text": clean_whisperkit_text(segment.get("text", "")),
                "start_time": seconds_to_ms(segment.get("start", 0)),
                "end_time": seconds_to_ms(segment.get("end", 0)),
                "words": words,
                "confidence": segment.get("avgLogprob"),
            }
        )
    return utterances


def run_volcengine_backend(args, selected_backend):
    request_args = SimpleNamespace(
        audio_path=args.audio_path,
        audio_url=None,
        appid=os.environ.get("VOLCENGINE_APP_ID", ""),
        access_token=os.environ.get("VOLCENGINE_ACCESS_TOKEN", ""),
        resource_id=os.environ.get(
            "VOLCENGINE_RESOURCE_ID", VOLCENGINE_DEFAULT_RESOURCE_ID
        ),
        uid=None,
        model_name="bigmodel",
        endpoint=os.environ.get("VOLCENGINE_ENDPOINT", VOLCENGINE_DEFAULT_ENDPOINT),
        timeout=args.timeout,
        enable_itn=None,
        enable_punc=None,
        enable_ddc=None,
        enable_speaker_info=None,
    )
    ensure_volcengine_args(request_args)
    request_body, source_size = build_volcengine_request_body(request_args)
    request_id = str(uuid.uuid4())
    response_json, response_headers = send_volcengine_request(
        request_args, request_body, request_id
    )
    result = response_json.get("result", {})
    payload = finalize_transcript_payload(
        selected_backend,
        normalize_native_utterances(result.get("utterances", [])),
        text=result.get("text", ""),
        metadata={
            "audio_duration_ms": response_json.get("audio_info", {}).get("duration"),
            "request_id": request_id,
        },
    )
    metadata = {
        "requested_backend": args.backend,
        "selected_backend": selected_backend,
        "source": "volcengine",
        "endpoint": request_args.endpoint,
        "request_id": request_id,
        "request_headers": {
            "X-Api-App-Key": request_args.appid,
            "X-Api-Resource-Id": request_args.resource_id,
        },
        "request_body_summary": {
            "user": request_body["user"],
            "audio_source": "url" if "url" in request_body["audio"] else "data",
            "source_size_bytes": source_size,
            "request": request_body["request"],
        },
        "response_headers": {
            key: value
            for key, value in response_headers.items()
            if key.lower().startswith("x-api") or key.lower() == "x-tt-logid"
        },
    }
    return payload, metadata


def run_faster_whisper_backend(args, selected_backend):
    module, _, error = probe_optional_module("faster_whisper")
    if module is None:
        raise SystemExit(
            f"faster-whisper is not available in this Python environment: {error}"
        )

    model_name = args.faster_whisper_model or os.environ.get(
        "FASTER_WHISPER_MODEL", DEFAULT_FASTER_WHISPER_MODEL
    )
    device = args.faster_whisper_device or os.environ.get(
        "FASTER_WHISPER_DEVICE", DEFAULT_FASTER_WHISPER_DEVICE
    )
    compute_type = args.faster_whisper_compute_type or os.environ.get(
        "FASTER_WHISPER_COMPUTE_TYPE", DEFAULT_FASTER_WHISPER_COMPUTE_TYPE
    )
    beam_size = args.faster_whisper_beam_size
    vad_filter = args.faster_whisper_vad
    model = module.WhisperModel(model_name, device=device, compute_type=compute_type)
    language = None if args.language == "auto" else args.language
    segments, info = model.transcribe(
        os.fspath(args.audio_path),
        beam_size=beam_size,
        word_timestamps=True,
        language=language,
        vad_filter=vad_filter,
    )
    segments = list(segments)

    utterances = []
    for segment in segments:
        words = []
        for word in getattr(segment, "words", []) or []:
            if getattr(word, "start", None) is None or getattr(word, "end", None) is None:
                continue
            text = clean_text(getattr(word, "word", "") or getattr(word, "text", ""))
            if not text:
                continue
            words.append(
                {
                    "text": text,
                    "start_time": seconds_to_ms(word.start),
                    "end_time": seconds_to_ms(word.end),
                    "confidence": getattr(word, "probability", None),
                }
            )
        utterances.append(
            {
                "text": clean_text(getattr(segment, "text", "")),
                "start_time": seconds_to_ms(getattr(segment, "start", 0)),
                "end_time": seconds_to_ms(getattr(segment, "end", 0)),
                "words": words,
                "confidence": getattr(segment, "avg_logprob", None),
            }
        )

    info_language = getattr(info, "language", "") or ""
    payload = finalize_transcript_payload(
        selected_backend,
        utterances,
        language=info_language,
        metadata={
            "language_probability": getattr(info, "language_probability", None),
            "duration": getattr(info, "duration", None),
            "duration_after_vad": getattr(info, "duration_after_vad", None),
        },
    )
    metadata = {
        "requested_backend": args.backend,
        "selected_backend": selected_backend,
        "source": "faster-whisper",
        "model": model_name,
        "device": device,
        "compute_type": compute_type,
        "beam_size": beam_size,
        "vad_filter": vad_filter,
        "language_requested": args.language,
        "language_detected": info_language,
        "language_probability": getattr(info, "language_probability", None),
    }
    return payload, metadata


def run_whisperkit_backend(args, selected_backend):
    cli_path = (
        getattr(args, "whisperkit_cli", "")
        or os.environ.get("WHISPERKIT_CLI")
        or resolve_tool_path(DEFAULT_WHISPERKIT_CLI)
    )
    if not cli_path:
        raise SystemExit("WhisperKit backend requires whisperkit-cli in PATH or WHISPERKIT_CLI.")

    profile = resolve_whisperkit_profile(args)
    model_path = resolve_whisperkit_model_path(args, profile)
    tokenizer_path = resolve_whisperkit_tokenizer_path(args)
    if not model_path.exists():
        raise SystemExit(f"WhisperKit model folder not found: {model_path}")
    if not tokenizer_path.exists():
        raise SystemExit(f"WhisperKit tokenizer folder not found: {tokenizer_path}")

    with tempfile.TemporaryDirectory(prefix="whisperkit-") as tmp_dir:
        report_dir = Path(tmp_dir) / "report"
        report_dir.mkdir(parents=True, exist_ok=True)
        command = [
            os.fspath(cli_path),
            "transcribe",
            "--audio-path",
            os.fspath(args.audio_path),
            "--model-path",
            os.fspath(model_path),
            "--download-tokenizer-path",
            os.fspath(tokenizer_path),
            "--word-timestamps",
            "--report",
            "--report-path",
            os.fspath(report_dir),
        ]
        language = args.language
        if language and language != "auto":
            command.extend(["--language", language])
        completed = subprocess.run(command, capture_output=True, text=True, check=False)
        if completed.returncode != 0:
            message = (completed.stderr or completed.stdout or "").strip()
            raise SystemExit(f"WhisperKit transcription failed: {message}")

        json_path = report_dir / f"{args.audio_path.stem}.json"
        if not json_path.exists():
            raise SystemExit("WhisperKit did not produce a JSON report.")
        response_json = json.loads(json_path.read_text(encoding="utf-8"))

    utterances = normalize_whisperkit_segments(response_json.get("segments", []))
    payload = finalize_transcript_payload(
        selected_backend,
        utterances,
        text=clean_whisperkit_text(response_json.get("text", "")),
        language=response_json.get("language", ""),
        metadata={
            "profile": profile,
            "timings": response_json.get("timings", {}),
            "seek_time": response_json.get("seekTime"),
        },
    )
    metadata = {
        "requested_backend": args.backend,
        "selected_backend": selected_backend,
        "source": "whisperkit",
        "cli_path": os.fspath(cli_path),
        "profile": profile,
        "model_path": os.fspath(model_path),
        "tokenizer_path": os.fspath(tokenizer_path),
        "language_requested": args.language,
        "language_detected": response_json.get("language", ""),
        "timings": response_json.get("timings", {}),
    }
    return payload, metadata


def run_whisper_cpp_backend(args, selected_backend):
    cli_path = args.whisper_cpp_cli or os.environ.get("WHISPER_CPP_CLI") or resolve_tool_path(
        DEFAULT_WHISPER_CPP_CLI
    )
    if not cli_path:
        raise SystemExit("whisper.cpp backend requires whisper-cli in PATH or WHISPER_CPP_CLI.")

    model_path = args.whisper_cpp_model or os.environ.get("WHISPER_CPP_MODEL", "")
    if not model_path:
        raise SystemExit("whisper.cpp backend requires WHISPER_CPP_MODEL or --whisper-cpp-model.")
    resolved_model_path = Path(model_path).expanduser().resolve()
    if not resolved_model_path.exists():
        raise SystemExit(f"whisper.cpp model not found: {resolved_model_path}")

    with tempfile.TemporaryDirectory(prefix="whisper-cpp-") as tmp_dir:
        output_base = Path(tmp_dir) / "transcript"
        wav_path = Path(tmp_dir) / "audio.wav"
        convert_audio_to_wav(args.audio_path, wav_path)
        command = [
            os.fspath(cli_path),
            "--model",
            os.fspath(resolved_model_path),
            "--file",
            os.fspath(wav_path),
            "--output-srt",
            "--output-txt",
            "--output-file",
            os.fspath(output_base),
            "--beam-size",
            str(args.whisper_cpp_beam_size),
            "--no-prints",
        ]
        language = args.language
        if language and language != "auto":
            command.extend(["--language", language])
        else:
            command.extend(["--language", "auto"])
        if args.whisper_cpp_no_gpu:
            command.append("--no-gpu")

        completed = subprocess.run(command, capture_output=True, text=True, check=False)
        if completed.returncode != 0:
            message = (completed.stderr or completed.stdout or "").strip()
            raise SystemExit(f"whisper.cpp transcription failed: {message}")

        srt_path = output_base.with_suffix(".srt")
        txt_path = output_base.with_suffix(".txt")
        if not srt_path.exists():
            raise SystemExit("whisper.cpp did not produce an SRT transcript.")

        utterances = parse_srt_file(srt_path)
        transcript_text = ""
        if txt_path.exists():
            transcript_text = clean_text(txt_path.read_text(encoding="utf-8", errors="replace"))

    payload = finalize_transcript_payload(
        selected_backend,
        utterances,
        text=transcript_text,
        language=args.language if args.language != "auto" else "",
    )
    metadata = {
        "requested_backend": args.backend,
        "selected_backend": selected_backend,
        "source": "whisper.cpp",
        "cli_path": os.fspath(cli_path),
        "model_path": os.fspath(resolved_model_path),
        "beam_size": args.whisper_cpp_beam_size,
        "language_requested": args.language,
        "gpu_enabled": not args.whisper_cpp_no_gpu,
    }
    return payload, metadata


def run_vosk_backend(args, selected_backend):
    module, _, error = probe_optional_module("vosk")
    if module is None:
        raise SystemExit(f"vosk is not available in this Python environment: {error}")

    model_path = args.vosk_model_path or os.environ.get("VOSK_MODEL_PATH", "")
    if not model_path:
        raise SystemExit("Vosk backend requires VOSK_MODEL_PATH or --vosk-model-path.")
    resolved_model_path = Path(model_path).expanduser().resolve()
    if not resolved_model_path.exists():
        raise SystemExit(f"Vosk model directory not found: {resolved_model_path}")

    with tempfile.TemporaryDirectory(prefix="vosk-audio-") as tmp_dir:
        wav_path = Path(tmp_dir) / "audio.wav"
        convert_audio_to_wav(args.audio_path, wav_path)

        module.SetLogLevel(-1)
        recognizer = module.KaldiRecognizer(
            module.Model(os.fspath(resolved_model_path)), DEFAULT_VOSK_SAMPLE_RATE
        )
        if args.vosk_set_words:
            recognizer.SetWords(True)

        results = []
        with wave.open(os.fspath(wav_path), "rb") as wave_file:
            while True:
                data = wave_file.readframes(4000)
                if not data:
                    break
                if recognizer.AcceptWaveform(data):
                    results.append(json.loads(recognizer.Result()))
            results.append(json.loads(recognizer.FinalResult()))

    utterances = []
    full_text_parts = []
    for chunk in results:
        chunk_text = clean_text(chunk.get("text", ""))
        words = []
        for raw_word in chunk.get("result") or []:
            text = clean_text(raw_word.get("word", ""))
            if not text:
                continue
            words.append(
                {
                    "text": text,
                    "start_time": seconds_to_ms(raw_word.get("start", 0)),
                    "end_time": seconds_to_ms(raw_word.get("end", 0)),
                    "confidence": raw_word.get("conf"),
                }
            )
        if not chunk_text and words:
            chunk_text = clean_text(" ".join(word["text"] for word in words))
        if not chunk_text:
            continue
        full_text_parts.append(chunk_text)
        if words:
            start_ms = words[0]["start_time"]
            end_ms = words[-1]["end_time"]
        else:
            start_ms = 0
            end_ms = ffprobe_duration_ms(args.audio_path) or 0
        utterances.append(
            {
                "text": chunk_text,
                "start_time": start_ms,
                "end_time": end_ms,
                "words": words,
            }
        )

    if not utterances and full_text_parts:
        duration_ms = ffprobe_duration_ms(args.audio_path) or 0
        utterances = [
            {
                "text": clean_text(" ".join(full_text_parts)),
                "start_time": 0,
                "end_time": duration_ms,
                "words": [],
            }
        ]

    payload = finalize_transcript_payload(
        selected_backend,
        utterances,
        text=clean_text(" ".join(full_text_parts)),
    )
    metadata = {
        "requested_backend": args.backend,
        "selected_backend": selected_backend,
        "source": "vosk",
        "model_path": os.fspath(resolved_model_path),
        "word_timestamps": args.vosk_set_words,
    }
    return payload, metadata


def run_openai_backend(args, selected_backend):
    api_key = os.environ.get("OPENAI_API_KEY", "")
    if not api_key:
        raise SystemExit("OpenAI backend requires OPENAI_API_KEY.")

    model_name = args.openai_model or os.environ.get(
        "OPENAI_TRANSCRIBE_MODEL", DEFAULT_OPENAI_MODEL
    )
    base_url = (
        args.openai_base_url
        or os.environ.get("OPENAI_BASE_URL", DEFAULT_OPENAI_BASE_URL)
    ).rstrip("/")

    fields = [
        ("model", model_name),
        ("response_format", "verbose_json"),
    ]
    if args.language and args.language != "auto":
        fields.append(("language", args.language))
    if model_name == "whisper-1":
        fields.append(("timestamp_granularities[]", ["segment", "word"]))

    boundary, body = build_multipart_body(fields, "file", args.audio_path)
    request = urllib.request.Request(
        f"{base_url}/audio/transcriptions",
        data=body,
        headers={
            "Authorization": f"Bearer {api_key}",
            "Content-Type": f"multipart/form-data; boundary={boundary}",
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=args.timeout) as response:
            response_bytes = response.read()
            response_headers = dict(response.headers.items())
    except urllib.error.HTTPError as exc:
        error_body = exc.read().decode("utf-8", errors="replace")
        raise SystemExit(f"OpenAI request failed with HTTP {exc.code}: {error_body}") from exc
    except urllib.error.URLError as exc:
        raise SystemExit(f"OpenAI request failed: {exc}") from exc

    try:
        response_json = json.loads(response_bytes.decode("utf-8"))
    except json.JSONDecodeError as exc:
        raise SystemExit(f"Failed to parse OpenAI transcription JSON: {exc}") from exc

    normalized_words = []
    for raw_word in response_json.get("words") or []:
        text = clean_text(raw_word.get("word") or raw_word.get("text") or "")
        start = raw_word.get("start")
        end = raw_word.get("end")
        if not text or start is None or end is None:
            continue
        normalized_words.append(
            {
                "text": text,
                "start_time": seconds_to_ms(start),
                "end_time": seconds_to_ms(end),
            }
        )

    utterances = []
    raw_segments = response_json.get("segments") or []
    normalized_segments = []
    for segment in raw_segments:
        start = segment.get("start")
        end = segment.get("end")
        if start is None or end is None:
            continue
        normalized_segments.append(
            {
                "text": clean_text(segment.get("text", "")),
                "start_time": seconds_to_ms(start),
                "end_time": seconds_to_ms(end),
                "confidence": segment.get("avg_logprob"),
            }
        )
    if normalized_segments:
        attached_words = attach_words_to_segments(normalized_segments, normalized_words)
        for segment, words in zip(normalized_segments, attached_words):
            utterances.append(
                {
                    "text": segment["text"],
                    "start_time": segment["start_time"],
                    "end_time": segment["end_time"],
                    "confidence": segment.get("confidence"),
                    "words": words,
                }
            )
    elif normalized_words:
        utterances = group_words_into_utterances(normalized_words)
    else:
        duration_ms = ffprobe_duration_ms(args.audio_path) or 0
        transcript_text = clean_text(response_json.get("text", ""))
        if transcript_text:
            utterances = [
                {
                    "text": transcript_text,
                    "start_time": 0,
                    "end_time": duration_ms,
                    "words": [],
                }
            ]

    payload = finalize_transcript_payload(
        selected_backend,
        utterances,
        text=response_json.get("text", ""),
        language=response_json.get("language", ""),
    )
    metadata = {
        "requested_backend": args.backend,
        "selected_backend": selected_backend,
        "source": "openai",
        "model": model_name,
        "base_url": base_url,
        "response_headers": {
            key: value
            for key, value in response_headers.items()
            if key.lower().startswith("openai") or key.lower() == "x-request-id"
        },
        "word_timestamps_requested": model_name == "whisper-1",
    }
    return payload, metadata


def run_selected_backend(args):
    load_dotenv()
    selected_backend, statuses = choose_backend(args.backend, args=args)
    runners = {
        "whisperkit": run_whisperkit_backend,
        "volcengine": run_volcengine_backend,
        "faster-whisper": run_faster_whisper_backend,
        "whisper-cpp": run_whisper_cpp_backend,
        "vosk": run_vosk_backend,
        "openai": run_openai_backend,
    }
    payload, metadata = runners[selected_backend](args, selected_backend)
    metadata["available_backends"] = [
        {"name": status["name"], "ready": status["ready"], "kind": status["kind"]}
        for status in statuses
    ]
    return selected_backend, payload, metadata, statuses
