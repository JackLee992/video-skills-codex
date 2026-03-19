#!/usr/bin/env python3

import argparse
import json
import os
import re
import shutil
import subprocess
from difflib import SequenceMatcher
from pathlib import Path


CLAUSE_SPLIT_RE = re.compile(r"[，,。！？!?；;：:]+")
NORMALIZE_RE = re.compile(r"[\s,，。！？!?；;：:\"'`~\-]+")


def parse_args():
    parser = argparse.ArgumentParser(
        description="Generate a conservative first-pass selection JSON focused on semantic de-duplication and smoother talking-head joins."
    )
    parser.add_argument("--video-path", type=Path, required=True, help="Source video path.")
    parser.add_argument(
        "--artifacts-dir",
        type=Path,
        required=True,
        help="Directory containing subtitle and cut candidate artifacts.",
    )
    parser.add_argument("--output-json", type=Path, required=True, help="Output selection JSON path.")
    parser.add_argument(
        "--report-output",
        type=Path,
        help="Optional markdown report path. Defaults next to the output JSON.",
    )
    parser.add_argument(
        "--page-id",
        help="Optional page id written into the output selection JSON.",
    )
    parser.add_argument(
        "--lead-in-threshold",
        type=float,
        default=1.0,
        help="Remove initial silence when the first subtitle starts after this many seconds.",
    )
    parser.add_argument(
        "--tail-threshold",
        type=float,
        default=0.8,
        help="Remove tail silence when the final subtitle ends this many seconds before the video ends.",
    )
    parser.add_argument(
        "--long-gap-threshold",
        type=float,
        default=0.9,
        help="Auto-select silence gaps at or above this duration.",
    )
    parser.add_argument(
        "--linked-gap-threshold",
        type=float,
        default=0.25,
        help="When removing the first clause of an utterance, also remove the preceding gap if it is at or above this duration.",
    )
    parser.add_argument(
        "--utterance-similarity-threshold",
        type=float,
        default=0.6,
        help="Similarity threshold for removing repeated adjacent utterances.",
    )
    parser.add_argument(
        "--clause-similarity-threshold",
        type=float,
        default=0.62,
        help="Similarity threshold for removing repeated adjacent clauses inside one utterance.",
    )
    return parser.parse_args()


def resolve_tool_path(command_name):
    direct = shutil.which(command_name)
    if direct:
        return direct
    if os.name == "nt":
        local_appdata = os.environ.get("LOCALAPPDATA", "")
        if local_appdata:
            winget_link = Path(local_appdata) / "Microsoft" / "WinGet" / "Links" / f"{command_name}.exe"
            if winget_link.exists():
                return str(winget_link)
    return None


def load_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


def write_json(path, payload):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")


def normalize_text(text):
    return NORMALIZE_RE.sub("", text or "").lower()


def format_time(seconds):
    total_ms = max(0, int(round(seconds * 1000)))
    hours, remainder = divmod(total_ms, 3600000)
    minutes, remainder = divmod(remainder, 60000)
    secs, millis = divmod(remainder, 1000)
    return f"{hours:02d}:{minutes:02d}:{secs:02d}.{millis:03d}"


def similarity_ratio(left, right):
    return SequenceMatcher(None, left, right).ratio()


def longest_common_size(left, right):
    matcher = SequenceMatcher(None, left, right)
    return max(block.size for block in matcher.get_matching_blocks())


def is_question_like(text):
    stripped = (text or "").strip()
    return any(mark in stripped for mark in ["?", "？"]) or stripped.endswith(("吗", "呢", "么"))


def split_clauses(text):
    clauses = []
    last_index = 0
    for match in CLAUSE_SPLIT_RE.finditer(text or ""):
        clause = (text[last_index : match.start()] or "").strip()
        if clause:
            clauses.append(clause)
        last_index = match.end()
    tail = (text[last_index:] or "").strip()
    if tail:
        clauses.append(tail)
    return clauses


def ffprobe_duration(video_path):
    ffprobe_path = resolve_tool_path("ffprobe")
    if not ffprobe_path:
        return None
    command = [
        ffprobe_path,
        "-v",
        "error",
        "-show_entries",
        "format=duration",
        "-print_format",
        "json",
        os.fspath(video_path),
    ]
    completed = subprocess.run(command, capture_output=True, text=True, check=False)
    if completed.returncode != 0:
        return None
    payload = json.loads(completed.stdout)
    duration = payload.get("format", {}).get("duration")
    return float(duration) if duration is not None else None


def build_words_by_utterance(words):
    grouped = {}
    for word in words:
        grouped.setdefault(int(word["utterance_id"]), []).append(word)
    return grouped


def map_clauses_to_ranges(utterance, utterance_words):
    compact_text = "".join(word.get("text", "") for word in utterance_words)
    if not compact_text:
        return []

    char_to_word = []
    for word_index, word in enumerate(utterance_words):
        token = word.get("text", "")
        if not token:
            continue
        for _ in token:
            char_to_word.append(word_index)
    if not char_to_word:
        return []

    clauses = []
    cursor = 0
    for clause_index, raw_clause in enumerate(split_clauses(utterance["text"]), start=1):
        normalized = normalize_text(raw_clause)
        if not normalized:
            continue
        char_start = compact_text.find(normalized, cursor)
        if char_start == -1:
            char_start = compact_text.find(normalized)
        if char_start == -1:
            continue
        char_end = char_start + len(normalized)
        start_word = utterance_words[char_to_word[char_start]]
        end_word = utterance_words[char_to_word[char_end - 1]]
        start_word_index = char_to_word[char_start]
        end_word_index = char_to_word[char_end - 1]
        clauses.append(
            {
                "id": f"utterance-{utterance['id']}-clause-{clause_index}",
                "utterance_id": int(utterance["id"]),
                "text": raw_clause,
                "normalized": normalized,
                "start": float(start_word["start"]),
                "end": float(end_word["end"]),
                "start_word_index": start_word_index,
                "end_word_index": end_word_index,
            }
        )
        cursor = char_end
    return clauses


def detect_stutter_trim_chars(normalized_clause):
    for unit_size in (2, 1):
        if len(normalized_clause) >= unit_size * 2:
            prefix = normalized_clause[:unit_size]
            if normalized_clause.startswith(prefix * 2):
                return unit_size
    return 0


def trim_chars_to_time(clause, utterance_words, trim_chars):
    chars_consumed = 0
    for word_index in range(clause["start_word_index"], clause["end_word_index"] + 1):
        token = utterance_words[word_index].get("text", "")
        token_length = len(token) if token else 1
        chars_consumed += token_length
        if chars_consumed >= trim_chars:
            return float(utterance_words[word_index]["end"])
    return clause["start"]


def make_segment(segment_id, kind, start, end, text, reasons, source_ids):
    return {
        "id": segment_id,
        "kind": kind,
        "start": round(float(start), 3),
        "end": round(float(end), 3),
        "text": text,
        "reasons": reasons,
        "source_ids": source_ids,
    }


def gap_before_utterance(gap_index, utterance_id):
    for gap in gap_index.values():
        if int(gap["before_id"]) == int(utterance_id):
            return gap
    return None


def build_gap_index(cut_candidates):
    return {
        f"gap-{gap['after_id']}-{gap['before_id']}": gap
        for gap in cut_candidates.get("utterance_gaps", [])
    }


def add_linked_gap_if_needed(selected_segments, seen_ids, gap_index, utterance_id, linked_gap_threshold):
    gap = gap_before_utterance(gap_index, utterance_id)
    if not gap or float(gap["gap"]) < linked_gap_threshold:
        return
    segment_id = f"gap-{gap['after_id']}-{gap['before_id']}"
    if segment_id in seen_ids:
        return
    selected_segments.append(
        make_segment(
            segment_id=segment_id,
            kind="gap",
            start=gap["start"],
            end=gap["end"],
            text=f"静音 {float(gap['gap']):.2f}s，位于台词 {gap['after_id']} 与 {gap['before_id']} 之间",
            reasons=["silence_gap"],
            source_ids=[int(gap["after_id"]), int(gap["before_id"])],
        )
    )
    seen_ids.add(segment_id)


def suggest_lead_and_tail(selected_segments, seen_ids, subtitles, duration, args):
    if not subtitles:
        return
    first = subtitles[0]
    if float(first["start"]) >= args.lead_in_threshold:
        segment_id = "semantic-lead-in"
        selected_segments.append(
            make_segment(
                segment_id=segment_id,
                kind="manual",
                start=0.0,
                end=first["start"],
                text="删除开头静音或未进入正文前的空白",
                reasons=["lead_in_silence"],
                source_ids=[int(first["id"])],
            )
        )
        seen_ids.add(segment_id)

    last = subtitles[-1]
    if duration is not None and duration - float(last["end"]) >= args.tail_threshold:
        segment_id = "semantic-tail"
        selected_segments.append(
            make_segment(
                segment_id=segment_id,
                kind="manual",
                start=last["end"],
                end=duration,
                text="删除结尾尾静音",
                reasons=["tail_silence"],
                source_ids=[int(last["id"])],
            )
        )
        seen_ids.add(segment_id)


def suggest_long_gaps(selected_segments, seen_ids, cut_candidates, long_gap_threshold):
    for gap in cut_candidates.get("utterance_gaps", []):
        if float(gap["gap"]) < long_gap_threshold:
            continue
        segment_id = f"gap-{gap['after_id']}-{gap['before_id']}"
        if segment_id in seen_ids:
            continue
        selected_segments.append(
            make_segment(
                segment_id=segment_id,
                kind="gap",
                start=gap["start"],
                end=gap["end"],
                text=f"静音 {float(gap['gap']):.2f}s，位于台词 {gap['after_id']} 与 {gap['before_id']} 之间",
                reasons=["silence_gap"],
                source_ids=[int(gap["after_id"]), int(gap["before_id"])],
            )
        )
        seen_ids.add(segment_id)


def suggest_adjacent_utterance_repeats(selected_segments, seen_ids, subtitles, gap_index, args):
    for previous, current in zip(subtitles, subtitles[1:]):
        previous_text = normalize_text(previous["text"])
        current_text = normalize_text(current["text"])
        if min(len(previous_text), len(current_text)) < 6:
            continue

        ratio = similarity_ratio(previous_text, current_text)
        contained = previous_text in current_text or current_text in previous_text
        if ratio < args.utterance_similarity_threshold and not contained:
            continue

        if is_question_like(previous["text"]) != is_question_like(current["text"]):
            continue

        drop = previous if len(previous_text) <= len(current_text) else current
        keep = current if drop is previous else previous
        segment_id = f"semantic-repeat-utterance-{drop['id']}"
        if segment_id in seen_ids:
            continue

        selected_segments.append(
            make_segment(
                segment_id=segment_id,
                kind="manual",
                start=drop["start"],
                end=drop["end"],
                text=f"删除与相邻句语义重复的表达，保留更完整版本：{drop['text']}",
                reasons=["semantic_repeat"],
                source_ids=[int(drop["id"]), int(keep["id"])],
            )
        )
        seen_ids.add(segment_id)
        add_linked_gap_if_needed(
            selected_segments,
            seen_ids,
            gap_index,
            drop["id"],
            args.linked_gap_threshold,
        )


def should_remove_previous_clause(previous_clause, current_clause, args):
    previous_text = previous_clause["normalized"]
    current_text = current_clause["normalized"]
    if not previous_text or not current_text:
        return False
    if is_question_like(previous_clause["text"]) or is_question_like(current_clause["text"]):
        return False

    ratio = similarity_ratio(previous_text, current_text)
    longest_common = longest_common_size(previous_text, current_text)

    if (
        len(previous_text) >= 5
        and ratio >= args.clause_similarity_threshold
        and len(previous_text) <= len(current_text)
    ):
        return True

    if (
        len(previous_text) <= 4
        and len(current_text) >= len(previous_text) + 3
        and longest_common >= 2
    ):
        return True

    return False


def suggest_intra_utterance_clauses(selected_segments, seen_ids, subtitles, words_by_utterance, gap_index, args):
    for utterance in subtitles:
        utterance_words = words_by_utterance.get(int(utterance["id"]), [])
        if not utterance_words:
            continue
        clauses = map_clauses_to_ranges(utterance, utterance_words)
        for previous_clause, current_clause in zip(clauses, clauses[1:]):
            if should_remove_previous_clause(previous_clause, current_clause, args):
                segment_id = f"semantic-clause-repeat-{previous_clause['id']}"
                if segment_id not in seen_ids:
                    selected_segments.append(
                        make_segment(
                            segment_id=segment_id,
                            kind="manual",
                            start=previous_clause["start"],
                            end=previous_clause["end"],
                            text=f"删除句内重复铺垫，保留后面的完整分句：{previous_clause['text']}",
                            reasons=["semantic_repeat", "false_start"],
                            source_ids=[int(utterance["id"])],
                        )
                    )
                    seen_ids.add(segment_id)
                    if abs(previous_clause["start"] - float(utterance["start"])) < 1e-6:
                        add_linked_gap_if_needed(
                            selected_segments,
                            seen_ids,
                            gap_index,
                            utterance["id"],
                            args.linked_gap_threshold,
                        )

            trim_chars = detect_stutter_trim_chars(current_clause["normalized"])
            if trim_chars > 0:
                trim_end = trim_chars_to_time(current_clause, utterance_words, trim_chars)
                if trim_end - current_clause["start"] >= 0.05:
                    segment_id = f"semantic-stutter-trim-{current_clause['id']}"
                    if segment_id not in seen_ids:
                        selected_segments.append(
                            make_segment(
                                segment_id=segment_id,
                                kind="manual",
                                start=current_clause["start"],
                                end=trim_end,
                                text=f"删除句首卡顿或重复起字：{current_clause['text']}",
                                reasons=["stutter_prefix"],
                                source_ids=[int(utterance["id"])],
                            )
                        )
                        seen_ids.add(segment_id)


def sort_segments(segments):
    return sorted(segments, key=lambda item: (float(item["start"]), float(item["end"]), item["id"]))


def build_report(report_path, payload):
    lines = [
        "# Semantic Cut Review Helper Report",
        "",
        f"- Source video: `{payload['source_video']}`",
        f"- Selected segments: `{payload['selected_count']}`",
        "",
        "## Suggestions",
        "",
    ]
    for item in payload["selected_segments"]:
        lines.append(
            f"- `{format_time(item['start'])} -> {format_time(item['end'])}` `{','.join(item['reasons'])}` {item['text']}"
        )
    lines.append("")
    lines.append("## Notes")
    lines.append("")
    lines.append("- This helper is conservative and aims to create a reviewable first pass, not a final locked cut.")
    lines.append("- Review any segment that rewrites wording, CTA phrasing, or adjacent sentence boundaries.")
    report_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def main():
    args = parse_args()
    subtitles_path = args.artifacts_dir / "subtitles_with_time.json"
    words_path = args.artifacts_dir / "subtitles_words.json"
    cut_candidates_path = args.artifacts_dir / "cut_candidates.json"

    subtitles = load_json(subtitles_path)
    words = load_json(words_path) if words_path.exists() else []
    cut_candidates = load_json(cut_candidates_path)

    duration = ffprobe_duration(args.video_path.resolve())
    if duration is None and subtitles:
        duration = float(subtitles[-1]["end"])

    words_by_utterance = build_words_by_utterance(words)
    gap_index = build_gap_index(cut_candidates)
    selected_segments = []
    seen_ids = set()

    suggest_lead_and_tail(selected_segments, seen_ids, subtitles, duration, args)
    suggest_long_gaps(selected_segments, seen_ids, cut_candidates, args.long_gap_threshold)
    suggest_adjacent_utterance_repeats(selected_segments, seen_ids, subtitles, gap_index, args)
    suggest_intra_utterance_clauses(
        selected_segments,
        seen_ids,
        subtitles,
        words_by_utterance,
        gap_index,
        args,
    )

    payload = {
        "page_id": args.page_id or args.output_json.stem,
        "source_video": str(args.video_path.resolve()),
        "selected_count": len(selected_segments),
        "selected_segments": sort_segments(selected_segments),
        "default_export_name": f"{args.output_json.stem}.selected.json",
    }
    payload["selected_count"] = len(payload["selected_segments"])

    write_json(args.output_json, payload)

    report_output = args.report_output or args.output_json.with_suffix(".report.md")
    build_report(report_output, payload)

    print(f"Wrote semantic selection JSON: {args.output_json}")
    print(f"Wrote semantic report: {report_output}")
    print(f"Selected segments: {payload['selected_count']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
