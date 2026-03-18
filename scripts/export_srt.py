#!/usr/bin/env python3

import argparse
import json
import re
from pathlib import Path


def parse_args():
    parser = argparse.ArgumentParser(
        description="Export SRT subtitles from normalized subtitle JSON or a raw Volcengine result."
    )
    parser.add_argument("input_json", type=Path, help="Input subtitle JSON.")
    parser.add_argument("--output", type=Path, required=True, help="Output SRT path.")
    parser.add_argument(
        "--trim-terminal-punctuation",
        action="store_true",
        help="Remove sentence-ending punctuation from each subtitle cue.",
    )
    parser.add_argument(
        "--offset-seconds",
        type=float,
        default=0.0,
        help="Shift all subtitles by the given number of seconds.",
    )
    return parser.parse_args()


def load_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


def clean_text(text, trim_terminal_punctuation):
    text = re.sub(r"\s+", " ", (text or "")).strip()
    if trim_terminal_punctuation:
        text = re.sub(r"[。！？!?]+$", "", text)
    return text


def normalize_entries(payload):
    if isinstance(payload, list):
        return [
            {
                "text": item["text"],
                "start": float(item["start"]),
                "end": float(item["end"]),
            }
            for item in payload
            if "text" in item and "start" in item and "end" in item
        ]

    if isinstance(payload, dict):
        result = payload.get("result")
        if isinstance(result, dict) and isinstance(result.get("utterances"), list):
            return [
                {
                    "text": item.get("text", ""),
                    "start": float(item["start_time"]) / 1000.0,
                    "end": float(item["end_time"]) / 1000.0,
                }
                for item in result["utterances"]
            ]

    raise SystemExit("Unsupported input JSON shape for subtitle export.")


def format_timestamp(seconds):
    total_ms = max(0, int(round(seconds * 1000)))
    hours, remainder = divmod(total_ms, 3600000)
    minutes, remainder = divmod(remainder, 60000)
    secs, millis = divmod(remainder, 1000)
    return f"{hours:02d}:{minutes:02d}:{secs:02d},{millis:03d}"


def main():
    args = parse_args()
    payload = load_json(args.input_json)
    entries = normalize_entries(payload)

    args.output.parent.mkdir(parents=True, exist_ok=True)
    lines = []
    cue_index = 1
    for entry in entries:
        text = clean_text(entry["text"], args.trim_terminal_punctuation)
        if not text:
            continue

        start = max(0.0, entry["start"] + args.offset_seconds)
        end = max(start + 0.001, entry["end"] + args.offset_seconds)
        lines.extend(
            [
                str(cue_index),
                f"{format_timestamp(start)} --> {format_timestamp(end)}",
                text,
                "",
            ]
        )
        cue_index += 1

    args.output.write_text("\n".join(lines), encoding="utf-8")
    print(f"Wrote SRT: {args.output}")
    print(f"Cues: {cue_index - 1}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
