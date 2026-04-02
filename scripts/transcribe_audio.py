#!/usr/bin/env python3

import argparse
import json
from pathlib import Path

from env_utils import load_dotenv
from transcription_backends import (
    BACKEND_CHOICES,
    DEFAULT_FASTER_WHISPER_COMPUTE_TYPE,
    DEFAULT_FASTER_WHISPER_DEVICE,
    DEFAULT_FASTER_WHISPER_MODEL,
    DEFAULT_OPENAI_BASE_URL,
    DEFAULT_OPENAI_MODEL,
    DEFAULT_WHISPERKIT_PROFILE,
    get_backend_statuses,
    run_selected_backend,
)


def parse_args():
    parser = argparse.ArgumentParser(
        description="Transcribe local audio with the configured video-skills backend."
    )
    parser.add_argument("--audio-path", type=Path, help="Local audio path.")
    parser.add_argument("--output", type=Path, help="Normalized transcript JSON output path.")
    parser.add_argument(
        "--metadata-output",
        type=Path,
        help="Optional sidecar metadata JSON path. Defaults to <output>.meta.json.",
    )
    parser.add_argument(
        "--backend",
        choices=BACKEND_CHOICES,
        default="auto",
        help="Transcription backend. auto prefers local backends before cloud backends.",
    )
    parser.add_argument(
        "--language",
        default="auto",
        help="Language hint passed to supported backends. Use auto for detection.",
    )
    parser.add_argument(
        "--timeout",
        type=int,
        default=300,
        help="Network timeout in seconds for cloud backends.",
    )
    parser.add_argument(
        "--list-backends",
        action="store_true",
        help="List backend readiness and exit.",
    )

    parser.add_argument(
        "--openai-model",
        default="",
        help=f"Override the OpenAI transcription model. Defaults to {DEFAULT_OPENAI_MODEL}.",
    )
    parser.add_argument(
        "--openai-base-url",
        default="",
        help=f"Override the OpenAI base URL. Defaults to {DEFAULT_OPENAI_BASE_URL}.",
    )

    parser.add_argument(
        "--faster-whisper-model",
        default="",
        help=f"Override the faster-whisper model. Defaults to {DEFAULT_FASTER_WHISPER_MODEL}.",
    )
    parser.add_argument(
        "--faster-whisper-device",
        default="",
        help=f"Override the faster-whisper device. Defaults to {DEFAULT_FASTER_WHISPER_DEVICE}.",
    )
    parser.add_argument(
        "--faster-whisper-compute-type",
        default="",
        help=(
            "Override the faster-whisper compute type. "
            f"Defaults to {DEFAULT_FASTER_WHISPER_COMPUTE_TYPE}."
        ),
    )
    parser.add_argument(
        "--faster-whisper-beam-size",
        type=int,
        default=5,
        help="Beam size for faster-whisper transcription.",
    )
    parser.add_argument(
        "--faster-whisper-vad",
        dest="faster_whisper_vad",
        action="store_true",
        help="Enable VAD filtering for faster-whisper.",
    )
    parser.add_argument(
        "--no-faster-whisper-vad",
        dest="faster_whisper_vad",
        action="store_false",
        help="Disable VAD filtering for faster-whisper.",
    )
    parser.set_defaults(faster_whisper_vad=True)

    parser.add_argument(
        "--whisper-cpp-cli",
        default="",
        help="Override the whisper.cpp CLI path. Defaults to WHISPER_CPP_CLI or whisper-cli in PATH.",
    )
    parser.add_argument(
        "--whisper-cpp-model",
        default="",
        help="Override the whisper.cpp model file path.",
    )
    parser.add_argument(
        "--whisper-cpp-beam-size",
        type=int,
        default=5,
        help="Beam size for whisper.cpp transcription.",
    )
    parser.add_argument(
        "--whisper-cpp-no-gpu",
        action="store_true",
        help="Disable GPU acceleration for whisper.cpp.",
    )

    parser.add_argument(
        "--whisperkit-cli",
        default="",
        help="Override the WhisperKit CLI path. Defaults to WHISPERKIT_CLI or whisperkit-cli in PATH.",
    )
    parser.add_argument(
        "--whisperkit-profile",
        choices=["fast", "quality"],
        default="",
        help=f"WhisperKit profile. Defaults to WHISPERKIT_PROFILE or {DEFAULT_WHISPERKIT_PROFILE}.",
    )
    parser.add_argument(
        "--whisperkit-model-path",
        default="",
        help="Override the WhisperKit model folder path for the selected profile.",
    )
    parser.add_argument(
        "--whisperkit-tokenizer-path",
        default="",
        help="Override the WhisperKit tokenizer folder path.",
    )

    parser.add_argument(
        "--vosk-model-path",
        default="",
        help="Override the Vosk model directory path.",
    )
    parser.add_argument(
        "--vosk-set-words",
        dest="vosk_set_words",
        action="store_true",
        help="Enable word-level timestamps for Vosk.",
    )
    parser.add_argument(
        "--no-vosk-set-words",
        dest="vosk_set_words",
        action="store_false",
        help="Disable word-level timestamps for Vosk.",
    )
    parser.set_defaults(vosk_set_words=True)

    return parser.parse_args()


def metadata_path_for(output_path, explicit_path):
    if explicit_path is not None:
        return explicit_path
    return output_path.with_name(f"{output_path.stem}.meta.json")


def print_backend_statuses(statuses):
    print("Available transcription backends")
    print("")
    for status in statuses:
        state = "OK" if status["ready"] else "MISSING"
        print(f"[{state}] backend: {status['name']} ({status['kind']})")
        for key, value in status.get("details", {}).items():
            if value not in ("", None, []):
                print(f"  {key}: {value}")
        for reason in status.get("reasons", []):
            print(f"  note: {reason}")


def write_json(path, payload):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")


def summarize_payload(payload):
    utterances = payload.get("utterances") or []
    words = 0
    for utterance in utterances:
        words += len(utterance.get("words") or [])
    preview = payload.get("text", "")
    if len(preview) > 120:
        preview = preview[:120] + "..."
    return {
        "utterance_count": len(utterances),
        "word_count": words,
        "preview": preview,
    }


def main():
    load_dotenv()
    args = parse_args()
    if args.list_backends:
        statuses = get_backend_statuses()
        print_backend_statuses(statuses)
        return 0 if any(status["ready"] for status in statuses) else 1

    if args.audio_path is None:
        raise SystemExit("--audio-path is required unless --list-backends is used.")
    if args.output is None:
        raise SystemExit("--output is required unless --list-backends is used.")
    if not args.audio_path.exists():
        raise SystemExit(f"Audio file not found: {args.audio_path}")
    if not args.audio_path.is_file():
        raise SystemExit(f"Audio path is not a file: {args.audio_path}")

    selected_backend, payload, metadata, statuses = run_selected_backend(args)
    output_path = args.output.resolve()
    metadata_output = metadata_path_for(output_path, args.metadata_output)
    summary = summarize_payload(payload)

    metadata.update(
        {
            "summary": summary,
            "audio_path": str(args.audio_path.resolve()),
            "output_path": str(output_path),
            "metadata_output_path": str(metadata_output),
            "language_requested": args.language,
        }
    )

    write_json(output_path, payload)
    write_json(metadata_output, metadata)

    print(f"Selected backend: {selected_backend}")
    print(f"Wrote transcript JSON: {output_path}")
    print(f"Wrote metadata JSON: {metadata_output}")
    print(f"Utterances: {summary['utterance_count']}")
    print(f"Words: {summary['word_count']}")
    if summary["preview"]:
        print(f"Preview: {summary['preview']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
