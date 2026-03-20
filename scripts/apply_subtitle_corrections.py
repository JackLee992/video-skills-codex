#!/usr/bin/env python3

import argparse
import json
import re
from pathlib import Path


def parse_args():
    parser = argparse.ArgumentParser(
        description="Apply human-reviewed subtitle text corrections to normalized subtitle JSON."
    )
    parser.add_argument(
        "--subtitles-path",
        type=Path,
        required=True,
        help="Original subtitles_with_time.json path.",
    )
    parser.add_argument(
        "--corrections-json",
        type=Path,
        required=True,
        help="JSON file containing corrected text keyed by subtitle id.",
    )
    parser.add_argument(
        "--output-subtitles",
        type=Path,
        help="Output corrected subtitles JSON path. Defaults to subtitles_with_time.corrected.json next to the input file.",
    )
    parser.add_argument(
        "--readable-output",
        type=Path,
        help="Optional readable text output path. Defaults to readable.corrected.txt next to the subtitle file.",
    )
    parser.add_argument(
        "--fulltext-output",
        type=Path,
        help="Optional full text output path. Defaults to full_text.corrected.txt next to the subtitle file.",
    )
    parser.add_argument(
        "--report-output",
        type=Path,
        help="Optional markdown report path. Defaults to subtitle_corrections.report.md next to the subtitle file.",
    )
    return parser.parse_args()


def load_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


def write_json(path, payload):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")


def clean_text(text):
    return re.sub(r"\s+", " ", (text or "")).strip()


def format_time(seconds):
    total_ms = int(round(float(seconds) * 1000))
    hours, remainder = divmod(total_ms, 3600000)
    minutes, remainder = divmod(remainder, 60000)
    secs, millis = divmod(remainder, 1000)
    return f"{hours:02d}:{minutes:02d}:{secs:02d}.{millis:03d}"


def parse_corrections(payload):
    if isinstance(payload, dict):
        if isinstance(payload.get("items"), list):
            items = payload["items"]
        else:
            items = []
            for key, value in payload.items():
                if isinstance(value, dict):
                    items.append(
                        {
                            "id": int(key),
                            "corrected_text": value.get("corrected_text") or value.get("text") or "",
                            "note": value.get("note", ""),
                        }
                    )
                else:
                    items.append(
                        {
                            "id": int(key),
                            "corrected_text": value,
                            "note": "",
                        }
                    )
    elif isinstance(payload, list):
        items = payload
    else:
        raise SystemExit("Unsupported corrections JSON shape.")

    correction_map = {}
    for item in items:
        if not isinstance(item, dict):
            continue
        if "id" not in item:
            continue
        corrected_text = clean_text(
            item.get("corrected_text", item.get("text", ""))
        )
        correction_map[int(item["id"])] = {
            "corrected_text": corrected_text,
            "note": clean_text(item.get("note", "")),
        }
    return correction_map


def default_output_paths(subtitles_path, output_subtitles, readable_output, fulltext_output, report_output):
    subtitles_path = subtitles_path.resolve()
    default_dir = subtitles_path.parent
    output_subtitles = output_subtitles or default_dir / "subtitles_with_time.corrected.json"
    readable_output = readable_output or default_dir / "readable.corrected.txt"
    fulltext_output = fulltext_output or default_dir / "full_text.corrected.txt"
    report_output = report_output or default_dir / "subtitle_corrections.report.md"
    return output_subtitles, readable_output, fulltext_output, report_output


def write_text_outputs(readable_output, fulltext_output, subtitles):
    readable_lines = []
    full_lines = []
    for item in subtitles:
        text = clean_text(item.get("text", ""))
        if not text:
            continue
        readable_lines.append(
            f"{format_time(item['start'])} --> {format_time(item['end'])} | {text}"
        )
        full_lines.append(text)

    readable_output.parent.mkdir(parents=True, exist_ok=True)
    readable_output.write_text(
        "\n".join(readable_lines) + ("\n" if readable_lines else ""),
        encoding="utf-8",
    )
    fulltext_output.parent.mkdir(parents=True, exist_ok=True)
    fulltext_output.write_text(
        " ".join(full_lines).strip() + ("\n" if full_lines else ""),
        encoding="utf-8",
    )


def write_report(report_output, subtitles, correction_map, changed_items):
    lines = [
        "# Subtitle Corrections Report",
        "",
        f"- Total subtitles: {len(subtitles)}",
        f"- Changed subtitles: {len(changed_items)}",
        "",
        "## Changes",
        "",
    ]
    if not changed_items:
        lines.append("- No subtitle text changes were applied.")
    else:
        for item in changed_items:
            lines.append(
                f"- `#{item['id']}` `{format_time(item['start'])} -> {format_time(item['end'])}`"
            )
            lines.append(f"  before: {item['before']}")
            lines.append(f"  after: {item['after']}")
            note = correction_map.get(item["id"], {}).get("note", "")
            if note:
                lines.append(f"  note: {note}")
    report_output.parent.mkdir(parents=True, exist_ok=True)
    report_output.write_text("\n".join(lines) + "\n", encoding="utf-8")


def main():
    args = parse_args()
    subtitles = load_json(args.subtitles_path)
    if not isinstance(subtitles, list):
        raise SystemExit("Expected a normalized subtitles_with_time.json list.")
    corrections = parse_corrections(load_json(args.corrections_json))
    output_subtitles, readable_output, fulltext_output, report_output = default_output_paths(
        args.subtitles_path,
        args.output_subtitles,
        args.readable_output,
        args.fulltext_output,
        args.report_output,
    )

    corrected = []
    changed_items = []
    for item in subtitles:
        updated = dict(item)
        subtitle_id = int(item["id"])
        original_text = clean_text(item.get("text", ""))
        correction = corrections.get(subtitle_id)
        if correction and correction["corrected_text"]:
            updated["text"] = correction["corrected_text"]
        corrected.append(updated)
        updated_text = clean_text(updated.get("text", ""))
        if updated_text != original_text:
            changed_items.append(
                {
                    "id": subtitle_id,
                    "start": float(item["start"]),
                    "end": float(item["end"]),
                    "before": original_text,
                    "after": updated_text,
                }
            )

    write_json(output_subtitles, corrected)
    write_text_outputs(readable_output, fulltext_output, corrected)
    write_report(report_output, corrected, corrections, changed_items)

    print(f"Wrote corrected subtitles JSON: {output_subtitles}")
    print(f"Wrote corrected readable text: {readable_output}")
    print(f"Wrote corrected full text: {fulltext_output}")
    print(f"Wrote correction report: {report_output}")
    print(f"Changed subtitles: {len(changed_items)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
