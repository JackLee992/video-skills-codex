---
name: video-skills
description: "Transcript-first local video editing, subtitle generation, and talking-head cleanup for Codex. Use when Codex needs to prepare a video-editing environment, transcribe audio or video with Volcengine/Doubao Speech, generate or revise subtitles and SRT files, analyze pauses, fillers, and restarts for talking-head cuts, burn subtitles with ffmpeg, or turn recurring review feedback into reusable video-processing rules."
---

# Video Skills

Use this skill for local short-video workflows where text artifacts drive the edit. Start from transcript and timestamps first, then decide whether the task is subtitle-only or also requires spoken-video cleanup.

## Quick Start
1. Run the environment check first:
```bash
python .codex/skills/video-skills/scripts/check_video_env.py
```
2. Copy `.codex/skills/video-skills/.env.example` to `.codex/skills/video-skills/.env` and fill in:
   - `VOLCENGINE_APP_ID`
   - `VOLCENGINE_ACCESS_TOKEN`
   - optional `VOLCENGINE_RESOURCE_ID`
3. For a one-command end-to-end run, use:
```bash
python .codex/skills/video-skills/scripts/process_video.py --video-path input.mp4 --overwrite
```
This creates a dated working folder under `output/`, extracts audio, transcribes it, prepares review artifacts, exports `srt`, generates `review.html`, builds a semantic first-pass delete list, and renders `output_cleaned.mp4`.
Use `--selection-strategy semantic` if you want the one-command flow to render directly from the helper-generated semantic selection instead of the page's default auto selection.
4. Extract audio manually when you need a more customized flow:
```bash
ffmpeg -i input.mp4 -vn -ac 1 -ar 16000 -c:a libmp3lame -b:a 128k -y audio.mp3
```
5. Transcribe with Volcengine/Doubao Speech:
```bash
python .codex/skills/video-skills/scripts/volcengine_transcribe.py --audio-path audio.mp3 --output volcengine_result.json
```
6. Prepare reusable artifacts for review:
```bash
python .codex/skills/video-skills/scripts/prepare_video_artifacts.py volcengine_result.json --output-dir transcript_artifacts
```
7. Generate a local review page when a human should approve deletions:
```bash
python .codex/skills/video-skills/scripts/generate_review_page.py --video-path input.mp4 --artifacts-dir transcript_artifacts --output-html review.html
```
8. Export `srt` after review:
```bash
python .codex/skills/video-skills/scripts/export_srt.py transcript_artifacts/subtitles_with_time.json --output video.srt
```
9. Generate a conservative semantic first-pass delete list when the default page suggestions are too literal:
```bash
python .codex/skills/video-skills/scripts/semantic_cut_review_helper.py --video-path input.mp4 --artifacts-dir transcript_artifacts --output-json review.semantic-selected.json
```

## Working Conventions
- Prefer a transcript-first workflow. Do not start cutting blindly from waveform or preview alone.
- Keep originals untouched. Write derived files into a dated working folder.
- Default folder layout:
```text
output/YYYYMMDD_project/
  1_source/
  2_transcript/
  3_review/
  4_output/
```
- Save machine-generated artifacts before manual edits so the pipeline can be rerun.
- If a task needs network access or external APIs and the environment blocks it, request approval instead of silently failing.
- `scripts/volcengine_transcribe.py` will auto-read `.codex/skills/video-skills/.env` if present.
- Before burning subtitles, ensure `ffmpeg -filters` includes `subtitles`; missing support usually means the build lacks `libass`.
- On Windows, if `ffmpeg` was installed by WinGet in the current session and the bare command still fails, reopen the terminal or use `%LOCALAPPDATA%\\Microsoft\\WinGet\\Links\\ffmpeg.exe`.

## Subtitle Workflow
1. Produce or locate a clean audio source.
2. Run transcription with `scripts/volcengine_transcribe.py`.
3. Run `scripts/prepare_video_artifacts.py` to generate:
   - `subtitles_with_time.json`
   - `subtitles_words.json`
   - `readable.txt`
   - `cut_candidates.json`
   Reuse these same artifacts for subtitle review and talking-head cleanup; do not call ASR a second time unless the user explicitly asks for a fresh transcript.
4. If manual review is needed, generate `review.html` with `scripts/generate_review_page.py`.
5. Review text with `references/correction-rules.md`.
6. Export `srt` with `scripts/export_srt.py`.
7. Burn subtitles only after the reviewed `srt` is approved:
```bash
ffmpeg -i input.mp4 -vf "subtitles='video.srt':force_style='FontName=Microsoft YaHei,FontSize=22,Bold=1,PrimaryColour=&H0000DEFF,OutlineColour=&H00000000,Outline=2,Alignment=2,MarginV=30'" -c:a copy -y output_subtitled.mp4
```

## Talking-Head Cleanup Workflow
1. Use `scripts/process_video.py` when you want the full default pipeline in one command.
2. Complete the subtitle workflow first so every decision has timestamps.
3. Read `cut_candidates.json` and build an explicit delete list before editing.
4. Separate two kinds of deletions:
   - content fixes: false starts, repeated starts, fillers, obvious self-corrections
   - rhythm fixes: long silence, empty pause, dead air between clauses
5. Do not remove meaningful pauses used for emphasis unless the user asks for a faster cadence.
6. When content deletions change wording, show the exact before/after text and affected timestamps.
7. Export the reviewed deletion list from the HTML page and pass it to `scripts/execute_cut_plan.py`.
8. Prefer frame-accurate re-encode commands for final trims over `-c copy` when precision matters.
9. If the first pass still feels repetitive, run `scripts/semantic_cut_review_helper.py` and review that output before doing manual micro-edits.

## Review Rules
- Use the spoken meaning as source of truth, not the raw ASR text.
- Preserve names, product terms, English tokens, slash commands, and letter-number combinations exactly.
- If the user provides a script or published copy, use it as a reference for correction but do not auto-align blindly.
- Keep subtitle lines compact and readable. Default to one line per cue unless the user wants broadcast-style multi-line captions.
- Promote repeated lessons into `references/correction-rules.md` only when the user explicitly wants the skill updated.

## References
- `references/configuration.md` for Windows install commands and `.env` setup.
- `references/review-page.md` for the local HTML review page and final cut execution flow.
- `references/workflow.md` for directory conventions, command patterns, and review checkpoints.
- `references/correction-rules.md` for subtitle correction heuristics and talking-head cut rules.
- `references/volcengine.md` for the official Volcengine/Doubao Speech API fields used by the included script.
