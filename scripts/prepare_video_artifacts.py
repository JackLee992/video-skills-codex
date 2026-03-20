#!/usr/bin/env python3

import argparse
import json
import re
from pathlib import Path


DEFAULT_FILLERS = ["嗯", "呃", "啊", "那个", "就是", "然后", "然后呢", "uh", "um"]


def parse_args():
    parser = argparse.ArgumentParser(
        description="Normalize a supported transcript JSON into subtitle and cut-review artifacts."
    )
    parser.add_argument(
        "input_json",
        type=Path,
        help="Transcript JSON exported by any supported transcription backend.",
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        required=True,
        help="Directory where artifacts will be written.",
    )
    parser.add_argument(
        "--silence-threshold",
        type=float,
        default=0.35,
        help="Gap in seconds that becomes a cut review candidate.",
    )
    parser.add_argument(
        "--fillers",
        default=",".join(DEFAULT_FILLERS),
        help="Comma-separated filler phrases used for review candidates.",
    )
    return parser.parse_args()


def load_payload(path):
    return json.loads(path.read_text(encoding="utf-8"))


def get_utterances(payload):
    if isinstance(payload, dict):
        result = payload.get("result")
        if isinstance(result, dict) and isinstance(result.get("utterances"), list):
            return result.get("utterances"), result.get("text", "")
        if isinstance(payload.get("utterances"), list):
            return payload.get("utterances"), payload.get("text", "")
    raise SystemExit("Could not find utterances in the provided transcript JSON.")


def clean_text(text):
    return re.sub(r"\s+", " ", (text or "")).strip()


def normalize_seconds(value):
    return round(float(value) / 1000.0, 3)


def short_timestamp(seconds):
    total_ms = int(round(seconds * 1000))
    hours, remainder = divmod(total_ms, 3600000)
    minutes, remainder = divmod(remainder, 60000)
    secs, millis = divmod(remainder, 1000)
    return f"{hours:02d}:{minutes:02d}:{secs:02d}.{millis:03d}"


def normalize_utterances(raw_utterances):
    utterances = []
    words = []
    word_id = 1

    for index, utterance in enumerate(raw_utterances, start=1):
        start = normalize_seconds(utterance["start_time"])
        end = normalize_seconds(utterance["end_time"])
        text = clean_text(utterance.get("text", ""))
        raw_words = utterance.get("words") or []

        normalized_words = []
        for raw_word in raw_words:
            word_start = normalize_seconds(raw_word["start_time"])
            word_end = normalize_seconds(raw_word["end_time"])
            word = {
                "id": word_id,
                "utterance_id": index,
                "text": clean_text(raw_word.get("text", "")),
                "start": word_start,
                "end": word_end,
                "duration": round(word_end - word_start, 3),
                "confidence": raw_word.get("confidence"),
            }
            word_id += 1
            normalized_words.append(word)
            words.append(word)

        utterances.append(
            {
                "id": index,
                "text": text,
                "start": start,
                "end": end,
                "duration": round(end - start, 3),
                "word_count": len(normalized_words),
                "words": normalized_words,
            }
        )
    return utterances, words


def normalize_marker(text):
    return re.sub(r"[\s,，。！？!?；;:：'\"`~\-]+", "", text or "").lower()


def has_duplicate_prefix(text):
    normalized = normalize_marker(text)
    for prefix_size in (1, 2, 3, 4):
        if len(normalized) >= prefix_size * 2:
            if normalized[:prefix_size] == normalized[prefix_size : prefix_size * 2]:
                return True
    parts = [part for part in re.split(r"\s+", text.strip()) if part]
    return len(parts) >= 2 and parts[0].lower() == parts[1].lower()


def build_cut_candidates(utterances, words, silence_threshold, fillers):
    utterance_gaps = []
    for previous, current in zip(utterances, utterances[1:]):
        gap = round(current["start"] - previous["end"], 3)
        if gap >= silence_threshold:
            utterance_gaps.append(
                {
                    "after_id": previous["id"],
                    "before_id": current["id"],
                    "start": previous["end"],
                    "end": current["start"],
                    "gap": gap,
                }
            )

    word_gaps = []
    for previous, current in zip(words, words[1:]):
        gap = round(current["start"] - previous["end"], 3)
        if gap >= silence_threshold:
            word_gaps.append(
                {
                    "after_word_id": previous["id"],
                    "before_word_id": current["id"],
                    "start": previous["end"],
                    "end": current["start"],
                    "gap": gap,
                    "after_text": previous["text"],
                    "before_text": current["text"],
                }
            )

    filler_set = {normalize_marker(item) for item in fillers if item.strip()}
    filler_only_utterances = []
    very_short_utterances = []
    duplicate_prefix_utterances = []

    for utterance in utterances:
        marker = normalize_marker(utterance["text"])
        if marker and marker in filler_set:
            filler_only_utterances.append(
                {
                    "id": utterance["id"],
                    "start": utterance["start"],
                    "end": utterance["end"],
                    "text": utterance["text"],
                }
            )
        if utterance["duration"] <= 1.0 and len(marker) <= 6:
            very_short_utterances.append(
                {
                    "id": utterance["id"],
                    "start": utterance["start"],
                    "end": utterance["end"],
                    "text": utterance["text"],
                    "duration": utterance["duration"],
                }
            )
        if marker and has_duplicate_prefix(utterance["text"]):
            duplicate_prefix_utterances.append(
                {
                    "id": utterance["id"],
                    "start": utterance["start"],
                    "end": utterance["end"],
                    "text": utterance["text"],
                }
            )

    return {
        "stats": {
            "utterance_count": len(utterances),
            "word_count": len(words),
            "duration": round(utterances[-1]["end"], 3) if utterances else 0,
            "silence_threshold": silence_threshold,
        },
        "utterance_gaps": utterance_gaps,
        "word_gaps": word_gaps,
        "filler_only_utterances": filler_only_utterances,
        "very_short_utterances": very_short_utterances,
        "duplicate_prefix_utterances": duplicate_prefix_utterances,
    }


def write_json(path, payload):
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")


def write_text_files(output_dir, utterances, full_text):
    readable_lines = []
    full_text_lines = []
    for utterance in utterances:
        readable_lines.append(
            f"{short_timestamp(utterance['start'])} --> {short_timestamp(utterance['end'])} | {utterance['text']}"
        )
        full_text_lines.append(utterance["text"])

    (output_dir / "readable.txt").write_text(
        "\n".join(readable_lines) + ("\n" if readable_lines else ""),
        encoding="utf-8",
    )

    combined = full_text.strip() if full_text else "\n".join(full_text_lines).strip()
    (output_dir / "full_text.txt").write_text(
        combined + ("\n" if combined else ""),
        encoding="utf-8",
    )


def main():
    args = parse_args()
    payload = load_payload(args.input_json)
    raw_utterances, full_text = get_utterances(payload)
    utterances, words = normalize_utterances(raw_utterances)
    fillers = [item.strip() for item in args.fillers.split(",") if item.strip()]
    cut_candidates = build_cut_candidates(
        utterances, words, args.silence_threshold, fillers
    )

    args.output_dir.mkdir(parents=True, exist_ok=True)
    subtitles_with_time = [
        {
            "id": item["id"],
            "text": item["text"],
            "start": item["start"],
            "end": item["end"],
            "duration": item["duration"],
            "word_count": item["word_count"],
        }
        for item in utterances
    ]

    write_json(args.output_dir / "subtitles_with_time.json", subtitles_with_time)
    write_json(args.output_dir / "subtitles_words.json", words)
    write_json(args.output_dir / "cut_candidates.json", cut_candidates)
    write_text_files(args.output_dir, utterances, full_text)

    manifest = {
        "source": str(args.input_json),
        "artifacts": {
            "subtitles_with_time": str(args.output_dir / "subtitles_with_time.json"),
            "subtitles_words": str(args.output_dir / "subtitles_words.json"),
            "cut_candidates": str(args.output_dir / "cut_candidates.json"),
            "readable": str(args.output_dir / "readable.txt"),
            "full_text": str(args.output_dir / "full_text.txt"),
        },
    }
    write_json(args.output_dir / "manifest.json", manifest)

    print(f"Wrote artifacts to {args.output_dir}")
    print(f"Utterances: {len(utterances)}")
    print(f"Words: {len(words)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
