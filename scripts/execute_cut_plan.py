#!/usr/bin/env python3

import argparse
import json
import os
import shutil
import subprocess
from pathlib import Path


def parse_args():
    parser = argparse.ArgumentParser(
        description="Turn a reviewed deletion list into a concrete ffmpeg cut plan and optionally render the cleaned video."
    )
    parser.add_argument("--video-path", type=Path, required=True, help="Source video path.")
    parser.add_argument(
        "--selection-json",
        type=Path,
        required=True,
        help="Selected segments JSON exported from the review page.",
    )
    parser.add_argument("--output-video", type=Path, required=True, help="Output video path.")
    parser.add_argument(
        "--work-dir",
        type=Path,
        help="Directory for generated plan files. Defaults next to the output video.",
    )
    parser.add_argument(
        "--pad-before",
        type=float,
        default=0.0,
        help="Seconds to extend each delete range backward.",
    )
    parser.add_argument(
        "--pad-after",
        type=float,
        default=0.0,
        help="Seconds to extend each delete range forward.",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Write the plan and ffmpeg script without executing ffmpeg.",
    )
    parser.add_argument(
        "--overwrite",
        action="store_true",
        help="Overwrite the output video if it already exists.",
    )
    parser.add_argument("--video-codec", default="libx264")
    parser.add_argument("--audio-codec", default="aac")
    parser.add_argument("--crf", default="18")
    parser.add_argument("--preset", default="medium")
    parser.add_argument("--audio-bitrate", default="192k")
    parser.add_argument(
        "--audio-fade",
        type=float,
        default=0.0,
        help="Seconds of fade-in and fade-out applied to each kept audio segment before concatenation.",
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


def load_selected_segments(path):
    payload = load_json(path)
    if isinstance(payload, list):
        return payload
    if isinstance(payload, dict):
        segments = payload.get("selected_segments")
        if isinstance(segments, list):
            return segments
    raise SystemExit("Unsupported selection JSON format.")


def ffprobe_metadata(ffprobe_path, video_path):
    command = [
        ffprobe_path,
        "-v",
        "error",
        "-print_format",
        "json",
        "-show_format",
        "-show_streams",
        os.fspath(video_path),
    ]
    completed = subprocess.run(
        command,
        capture_output=True,
        text=True,
        timeout=20,
        check=False,
    )
    if completed.returncode != 0:
        raise SystemExit(f"ffprobe failed: {completed.stderr.strip()}")
    return json.loads(completed.stdout)


def normalize_delete_ranges(segments, duration, pad_before, pad_after):
    ranges = []
    for item in segments:
        start = max(0.0, float(item["start"]) - pad_before)
        end = min(duration, float(item["end"]) + pad_after)
        if end <= start:
            continue
        ranges.append(
            {
                "start": round(start, 3),
                "end": round(end, 3),
                "reasons": item.get("reasons", []),
                "kind": item.get("kind", ""),
                "id": item.get("id", ""),
                "text": item.get("text", ""),
            }
        )

    ranges.sort(key=lambda item: (item["start"], item["end"]))
    merged = []
    for current in ranges:
        if not merged:
            merged.append(current)
            continue
        last = merged[-1]
        if current["start"] <= last["end"] + 1e-6:
            last["end"] = round(max(last["end"], current["end"]), 3)
            last["reasons"] = sorted(set(last["reasons"]) | set(current["reasons"]))
            if current["id"]:
                last["id"] = ",".join(filter(None, [last.get("id", ""), current["id"]]))
        else:
            merged.append(current)
    return merged


def build_keep_ranges(delete_ranges, duration):
    keep = []
    cursor = 0.0
    for item in delete_ranges:
        if item["start"] > cursor:
            keep.append({"start": round(cursor, 3), "end": round(item["start"], 3)})
        cursor = max(cursor, item["end"])
    if cursor < duration:
        keep.append({"start": round(cursor, 3), "end": round(duration, 3)})
    return [item for item in keep if item["end"] - item["start"] >= 0.02]


def build_filter_script(keep_ranges, has_audio, audio_fade):
    lines = []
    concat_inputs = []
    for index, item in enumerate(keep_ranges):
        lines.append(
            f"[0:v]trim=start={item['start']}:end={item['end']},setpts=PTS-STARTPTS[v{index}]"
        )
        concat_inputs.append(f"[v{index}]")
        if has_audio:
            duration = round(item["end"] - item["start"], 3)
            audio_chain = (
                f"[0:a]atrim=start={item['start']}:end={item['end']},asetpts=PTS-STARTPTS"
            )
            if audio_fade > 0:
                fade_duration = min(audio_fade, max(0.0, duration / 2.0 - 0.001))
                if fade_duration > 0:
                    fade_out_start = max(0.0, duration - fade_duration)
                    audio_chain += (
                        f",afade=t=in:st=0:d={fade_duration:.3f}"
                        f",afade=t=out:st={fade_out_start:.3f}:d={fade_duration:.3f}"
                    )
            audio_chain += f"[a{index}]"
            lines.append(audio_chain)
            concat_inputs.append(f"[a{index}]")

    if has_audio:
        lines.append(
            "".join(concat_inputs) + f"concat=n={len(keep_ranges)}:v=1:a=1[vout][aout]"
        )
    else:
        lines.append(
            "".join(concat_inputs) + f"concat=n={len(keep_ranges)}:v=1:a=0[vout]"
        )
    return ";\n".join(lines) + "\n"


def write_plan(work_dir, args, metadata, delete_ranges, keep_ranges, filter_script):
    work_dir.mkdir(parents=True, exist_ok=True)
    plan_path = work_dir / "cut_plan.json"
    filter_path = work_dir / "filter_complex.txt"
    command_path = work_dir / "run_ffmpeg.txt"

    plan_payload = {
        "source_video": str(args.video_path.resolve()),
        "selection_json": str(args.selection_json.resolve()),
        "output_video": str(args.output_video.resolve()),
        "duration_seconds": metadata["duration"],
        "has_audio": metadata["has_audio"],
        "delete_ranges": delete_ranges,
        "keep_ranges": keep_ranges,
        "pad_before": args.pad_before,
        "pad_after": args.pad_after,
        "audio_fade": args.audio_fade,
    }
    plan_path.write_text(
        json.dumps(plan_payload, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    filter_path.write_text(filter_script, encoding="utf-8")

    ffmpeg_path = resolve_tool_path("ffmpeg")
    command_parts = [
        f"\"{ffmpeg_path}\"",
        "-y" if args.overwrite else "-n",
        f"-i \"{args.video_path.resolve()}\"",
        f"-/filter_complex \"{filter_path.resolve()}\"",
        "-map \"[vout]\"",
    ]
    if metadata["has_audio"]:
        command_parts.append("-map \"[aout]\"")
    command_parts.extend(
        [
            f"-c:v {args.video_codec}",
            f"-preset {args.preset}",
            f"-crf {args.crf}",
        ]
    )
    if metadata["has_audio"]:
        command_parts.extend(
            [
                f"-c:a {args.audio_codec}",
                f"-b:a {args.audio_bitrate}",
            ]
        )
    command_parts.append(f"\"{args.output_video.resolve()}\"")
    command_path.write_text(" ".join(command_parts) + "\n", encoding="utf-8")
    return plan_path, filter_path, command_path


def run_ffmpeg(args, metadata, filter_path):
    ffmpeg_path = resolve_tool_path("ffmpeg")
    if not ffmpeg_path:
        raise SystemExit("ffmpeg is not available.")

    command = [
        ffmpeg_path,
        "-y" if args.overwrite else "-n",
        "-i",
        os.fspath(args.video_path.resolve()),
        "-/filter_complex",
        os.fspath(filter_path.resolve()),
        "-map",
        "[vout]",
    ]
    if metadata["has_audio"]:
        command.extend(["-map", "[aout]"])
    command.extend(
        [
            "-c:v",
            args.video_codec,
            "-preset",
            args.preset,
            "-crf",
            args.crf,
        ]
    )
    if metadata["has_audio"]:
        command.extend(["-c:a", args.audio_codec, "-b:a", args.audio_bitrate])
    command.append(os.fspath(args.output_video.resolve()))

    completed = subprocess.run(command, check=False)
    if completed.returncode != 0:
        raise SystemExit(f"ffmpeg failed with exit code {completed.returncode}")


def copy_passthrough_output(args):
    args.output_video.parent.mkdir(parents=True, exist_ok=True)
    if args.output_video.exists():
        if args.overwrite:
            args.output_video.unlink()
        else:
            raise SystemExit(f"Output video already exists: {args.output_video}")
    shutil.copy2(args.video_path.resolve(), args.output_video.resolve())
    print(f"No delete ranges selected. Copied source video to: {args.output_video.resolve()}")


def main():
    args = parse_args()
    if not args.video_path.exists():
        raise SystemExit(f"Missing source video: {args.video_path}")
    if not args.selection_json.exists():
        raise SystemExit(f"Missing selection JSON: {args.selection_json}")

    ffprobe_path = resolve_tool_path("ffprobe")
    if not ffprobe_path:
        raise SystemExit("ffprobe is not available.")

    selected_segments = load_selected_segments(args.selection_json)
    if not selected_segments:
        copy_passthrough_output(args)
        return 0

    probe = ffprobe_metadata(ffprobe_path, args.video_path.resolve())
    duration = float(probe["format"]["duration"])
    streams = probe.get("streams", [])
    has_audio = any(stream.get("codec_type") == "audio" for stream in streams)

    delete_ranges = normalize_delete_ranges(
        selected_segments, duration, args.pad_before, args.pad_after
    )
    if not delete_ranges:
        copy_passthrough_output(args)
        return 0

    keep_ranges = build_keep_ranges(delete_ranges, duration)
    if not keep_ranges:
        raise SystemExit("Delete ranges would remove the entire video.")

    filter_script = build_filter_script(keep_ranges, has_audio, args.audio_fade)
    work_dir = args.work_dir or args.output_video.with_name(f"{args.output_video.stem}_plan")
    metadata = {"duration": round(duration, 3), "has_audio": has_audio}
    plan_path, filter_path, command_path = write_plan(
        work_dir, args, metadata, delete_ranges, keep_ranges, filter_script
    )

    print(f"Wrote cut plan: {plan_path}")
    print(f"Wrote filter graph: {filter_path}")
    print(f"Wrote ffmpeg command: {command_path}")
    print(f"Delete ranges: {len(delete_ranges)}")
    print(f"Keep ranges: {len(keep_ranges)}")

    if not args.dry_run:
        args.output_video.parent.mkdir(parents=True, exist_ok=True)
        run_ffmpeg(args, metadata, filter_path)
        print(f"Wrote output video: {args.output_video}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
