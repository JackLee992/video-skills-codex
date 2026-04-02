#!/usr/bin/env python3

import argparse
import datetime as dt
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path


def parse_args():
    parser = argparse.ArgumentParser(
        description="Run the end-to-end video skill workflow for one source video."
    )
    parser.add_argument("--video-path", type=Path, required=True, help="Source video path.")
    parser.add_argument(
        "--output-root",
        type=Path,
        default=Path.cwd() / "output",
        help="Root folder for dated workflow output.",
    )
    parser.add_argument(
        "--project-name",
        help="Optional project folder name. Defaults to YYYYMMDD_<video_stem>.",
    )
    parser.add_argument(
        "--selection-json",
        type=Path,
        help="Optional reviewed selection JSON. Defaults to the generated selection from --selection-strategy.",
    )
    parser.add_argument(
        "--selection-strategy",
        choices=["auto", "semantic"],
        default="auto",
        help="Generated selection to use when --selection-json is not provided.",
    )
    parser.add_argument(
        "--page-title",
        help="Optional review page title. Defaults to the source video stem.",
    )
    parser.add_argument(
        "--review-only",
        action="store_true",
        help="Stop after transcript artifacts, review HTML, and SRT are generated.",
    )
    parser.add_argument(
        "--no-copy-source",
        action="store_true",
        help="Reference the original video directly instead of copying it into 1_source.",
    )
    parser.add_argument(
        "--overwrite",
        action="store_true",
        help="Overwrite existing outputs inside the chosen project folder.",
    )
    parser.add_argument(
        "--silence-threshold",
        type=float,
        default=0.35,
        help="Gap in seconds that becomes a cut review candidate.",
    )
    parser.add_argument(
        "--pad-before",
        type=float,
        default=0.0,
        help="Seconds to extend each delete range backward during final cut render.",
    )
    parser.add_argument(
        "--pad-after",
        type=float,
        default=0.0,
        help="Seconds to extend each delete range forward during final cut render.",
    )
    parser.add_argument(
        "--trim-terminal-punctuation",
        action="store_true",
        help="Remove sentence-ending punctuation when exporting SRT.",
    )
    parser.add_argument(
        "--transcription-backend",
        choices=["auto", "whisperkit", "faster-whisper", "whisper-cpp", "vosk", "volcengine", "openai"],
        default=os.environ.get("TRANSCRIBE_BACKEND", "auto"),
        help="Transcription backend. auto prefers local backends before cloud backends.",
    )
    parser.add_argument(
        "--whisperkit-profile",
        choices=["fast", "quality"],
        default=os.environ.get("WHISPERKIT_PROFILE", "fast"),
        help="Profile passed through to the WhisperKit backend.",
    )
    parser.add_argument(
        "--language",
        default=os.environ.get("TRANSCRIBE_LANGUAGE", "auto"),
        help="Language hint passed to supported transcription backends.",
    )
    parser.add_argument(
        "--transcribe-timeout",
        type=int,
        default=300,
        help="Timeout in seconds passed through to cloud transcription backends.",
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


def safe_slug(value):
    slug = re.sub(r"[^A-Za-z0-9._-]+", "_", value.strip())
    slug = slug.strip("._-")
    return slug or "video"


def default_project_name(video_path):
    return f"{dt.datetime.now().strftime('%Y%m%d')}_{safe_slug(video_path.stem)}"


def ensure_project_dir(output_root, requested_name, video_path, overwrite):
    if requested_name:
        project_dir = output_root / requested_name
        if project_dir.exists() and not overwrite:
            raise SystemExit(
                f"Project folder already exists: {project_dir}. Use --overwrite or choose --project-name."
            )
        return project_dir

    base_name = default_project_name(video_path)
    project_dir = output_root / base_name
    if not project_dir.exists() or overwrite:
        return project_dir

    for index in range(2, 1000):
        candidate = output_root / f"{base_name}_{index:02d}"
        if not candidate.exists():
            return candidate
    raise SystemExit("Could not find an available project folder name.")


def quote_command(command):
    return subprocess.list2cmdline([os.fspath(part) for part in command])


def run_command(command):
    print(f"$ {quote_command(command)}", flush=True)
    completed = subprocess.run(command, check=False)
    if completed.returncode != 0:
        raise SystemExit(f"Command failed with exit code {completed.returncode}: {command[0]}")


def copy_source(video_path, target_path, overwrite):
    if target_path.exists():
        if overwrite:
            target_path.unlink()
        else:
            return
    target_path.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(video_path, target_path)


def write_summary(path, payload):
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")


def main():
    args = parse_args()
    source_video = args.video_path.resolve()
    if not source_video.exists():
        raise SystemExit(f"Missing source video: {source_video}")
    if not source_video.is_file():
        raise SystemExit(f"Source video is not a file: {source_video}")

    ffmpeg_path = resolve_tool_path("ffmpeg")
    if not ffmpeg_path:
        raise SystemExit("ffmpeg is not available.")

    output_root = args.output_root.resolve()
    project_dir = ensure_project_dir(output_root, args.project_name, source_video, args.overwrite)
    source_dir = project_dir / "1_source"
    transcript_dir = project_dir / "2_transcript"
    artifacts_dir = transcript_dir / "transcript_artifacts"
    review_dir = project_dir / "3_review"
    output_dir = project_dir / "4_output"

    for folder in (source_dir, transcript_dir, review_dir, output_dir):
        folder.mkdir(parents=True, exist_ok=True)

    working_video = source_video
    if not args.no_copy_source:
        working_video = source_dir / source_video.name
        copy_source(source_video, working_video, args.overwrite)

    scripts_dir = Path(__file__).resolve().parent
    python_exe = Path(sys.executable).resolve()

    audio_path = transcript_dir / "audio.mp3"
    transcript_json = transcript_dir / "transcript_result.json"
    transcript_meta_json = transcript_dir / "transcript_result.meta.json"
    subtitles_json = artifacts_dir / "subtitles_with_time.json"
    corrected_subtitles_json = artifacts_dir / "subtitles_with_time.corrected.json"
    cut_candidates_json = artifacts_dir / "cut_candidates.json"
    review_html = review_dir / "review.html"
    auto_selection_json = review_dir / "review.auto-selected.json"
    semantic_selection_json = review_dir / "review.semantic-selected.json"
    semantic_report_md = review_dir / "review.semantic-report.md"
    srt_path = review_dir / "video.srt"
    output_video = output_dir / "output_cleaned.mp4"
    summary_path = project_dir / "pipeline_summary.json"

    if args.overwrite or not audio_path.exists():
        run_command(
            [
                ffmpeg_path,
                "-y" if args.overwrite else "-n",
                "-i",
                os.fspath(working_video),
                "-vn",
                "-ac",
                "1",
                "-ar",
                "16000",
                "-c:a",
                "libmp3lame",
                "-b:a",
                "128k",
                os.fspath(audio_path),
            ]
        )
    else:
        print(f"Reuse existing audio: {audio_path}")

    if args.overwrite or not transcript_json.exists():
        run_command(
            [
                os.fspath(python_exe),
                os.fspath(scripts_dir / "transcribe_audio.py"),
                "--audio-path",
                os.fspath(audio_path),
                "--output",
                os.fspath(transcript_json),
                "--metadata-output",
                os.fspath(transcript_meta_json),
                "--backend",
                args.transcription_backend,
                "--whisperkit-profile",
                args.whisperkit_profile,
                "--language",
                args.language,
                "--timeout",
                str(args.transcribe_timeout),
            ]
        )
    else:
        print(f"Reuse existing transcript JSON: {transcript_json}")

    if args.overwrite or not subtitles_json.exists() or not cut_candidates_json.exists():
        run_command(
            [
                os.fspath(python_exe),
                os.fspath(scripts_dir / "prepare_video_artifacts.py"),
                os.fspath(transcript_json),
                "--output-dir",
                os.fspath(artifacts_dir),
                "--silence-threshold",
                str(args.silence_threshold),
            ]
        )
    else:
        print(f"Reuse existing transcript artifacts: {artifacts_dir}")

    subtitles_for_output = corrected_subtitles_json if corrected_subtitles_json.exists() else subtitles_json
    if subtitles_for_output == corrected_subtitles_json:
        print(f"Use corrected subtitles: {corrected_subtitles_json}")

    if args.overwrite or not srt_path.exists():
        command = [
            os.fspath(python_exe),
            os.fspath(scripts_dir / "export_srt.py"),
            os.fspath(subtitles_for_output),
            "--output",
            os.fspath(srt_path),
        ]
        if args.trim_terminal_punctuation:
            command.append("--trim-terminal-punctuation")
        run_command(command)
    else:
        print(f"Reuse existing SRT: {srt_path}")

    if args.overwrite or not review_html.exists() or not auto_selection_json.exists():
        review_command = [
            os.fspath(python_exe),
            os.fspath(scripts_dir / "generate_review_page.py"),
            "--video-path",
            os.fspath(working_video),
            "--artifacts-dir",
            os.fspath(artifacts_dir),
            "--subtitles-path",
            os.fspath(subtitles_for_output),
            "--output-html",
            os.fspath(review_html),
        ]
        if args.page_title:
            review_command.extend(["--page-title", args.page_title])
        else:
            review_command.extend(["--page-title", f"{source_video.stem} 审核页"])
        run_command(review_command)
    else:
        print(f"Reuse existing review page: {review_html}")

    if args.overwrite or not semantic_selection_json.exists():
        run_command(
            [
                os.fspath(python_exe),
                os.fspath(scripts_dir / "semantic_cut_review_helper.py"),
                "--video-path",
                os.fspath(working_video),
                "--artifacts-dir",
                os.fspath(artifacts_dir),
                "--output-json",
                os.fspath(semantic_selection_json),
                "--report-output",
                os.fspath(semantic_report_md),
                "--page-id",
                "review-semantic",
            ]
        )
    else:
        print(f"Reuse existing semantic selection JSON: {semantic_selection_json}")

    if args.selection_json:
        selection_json = args.selection_json.resolve()
    elif args.selection_strategy == "semantic":
        selection_json = semantic_selection_json
    else:
        selection_json = auto_selection_json
    if not selection_json.exists():
        raise SystemExit(f"Missing selection JSON: {selection_json}")

    if not args.review_only:
        cut_command = [
            os.fspath(python_exe),
            os.fspath(scripts_dir / "execute_cut_plan.py"),
            "--video-path",
            os.fspath(working_video),
            "--selection-json",
            os.fspath(selection_json),
            "--output-video",
            os.fspath(output_video),
            "--pad-before",
            str(args.pad_before),
            "--pad-after",
            str(args.pad_after),
        ]
        if args.overwrite:
            cut_command.append("--overwrite")
        run_command(cut_command)

    summary = {
        "source_video": str(source_video),
        "working_video": str(working_video),
        "project_dir": str(project_dir),
        "review_only": args.review_only,
        "transcription_backend_requested": args.transcription_backend,
        "language_requested": args.language,
        "selection_json_used": str(selection_json),
        "artifacts": {
            "audio": str(audio_path),
            "transcript_json": str(transcript_json),
            "transcript_meta_json": str(transcript_meta_json),
            "subtitles_json": str(subtitles_json),
            "subtitles_json_used": str(subtitles_for_output),
            "corrected_subtitles_json": str(corrected_subtitles_json) if corrected_subtitles_json.exists() else "",
            "cut_candidates_json": str(cut_candidates_json),
            "review_html": str(review_html),
            "auto_selection_json": str(auto_selection_json),
            "semantic_selection_json": str(semantic_selection_json),
            "semantic_report": str(semantic_report_md),
            "srt": str(srt_path),
        },
    }
    if not args.review_only:
        summary["artifacts"]["output_video"] = str(output_video)

    write_summary(summary_path, summary)

    print(f"Project folder: {project_dir}")
    print(f"Review page: {review_html}")
    print(f"Selection JSON: {selection_json}")
    print(f"SRT: {srt_path}")
    if not args.review_only:
        print(f"Output video: {output_video}")
    print(f"Summary JSON: {summary_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
