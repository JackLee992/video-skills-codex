# Video Workflow Reference

## Adaptation Map
This skill folds the original `videocut-skills` ideas into one Codex-friendly workflow:

- `安装` -> `scripts/check_video_env.py` plus `references/volcengine.md`
- `剪口播` -> transcript-first cleanup with `cut_candidates.json`
- `字幕` -> transcript prep, subtitle review, `srt` export, and `ffmpeg` burn-in
- `自进化` -> update `references/correction-rules.md` only when the user explicitly asks to keep a reusable lesson

The original repo leans on several Claude-specific folders and local review servers. This Codex adaptation keeps the reusable parts that matter most in terminal-driven work: environment checks, transcription, normalized artifacts, review heuristics, and export helpers.

## Backend Selection Notes

- `auto` now prefers `whisperkit` first when it is configured, then falls back to `faster-whisper`, `whisper.cpp`, `Vosk`, and the cloud backends.
- On Apple Silicon, `whisperkit` is the strongest local-first fit because it keeps word timestamps while improving Chinese subtitle quality.
- Use `--transcription-backend whisperkit --whisperkit-profile fast` for the recommended default local pass.
- Use `--transcription-backend whisperkit --whisperkit-profile quality` when the clip matters enough to justify a slower second pass.
- On current Chinese talking-head samples, `whisper.cpp` often produces slightly better subtitle text than the default `faster-whisper` setup.
- Use `--transcription-backend whisper-cpp` when text quality matters more than word-level timing.
- Use `--transcription-backend faster-whisper` when you want the best balance between subtitle quality and word-level edit support.
- Keep `Vosk` as an offline fallback when you need a fully local backup path and can tolerate lower subtitle accuracy.

## Recommended Output Layout
```text
output/YYYYMMDD_project/
  1_source/
    input.mp4
  2_transcript/
    audio.mp3
    transcript_result.json
    transcript_result.meta.json
    transcript_artifacts/
      subtitles_with_time.json
      subtitles_with_time.corrected.json
      subtitles_words.json
      readable.txt
      readable.corrected.txt
      full_text.txt
      full_text.corrected.txt
      cut_candidates.json
      manifest.json
      subtitle_corrections.report.md
  3_review/
    reviewed_subtitles.json
    video.srt
    cut_plan.md
  4_output/
    output_subtitled.mp4
    output_cleaned.mp4
```

## Command Cookbook

### Run the default end-to-end workflow
```bash
python .codex/skills/video-skills/scripts/process_video.py --video-path input.mp4 --overwrite
```

This creates a dated working folder, copies the source video into `1_source/` by default, generates transcript artifacts and `review.html`, exports `video.srt`, generates `review.semantic-selected.json`, and renders `4_output/output_cleaned.mp4`.
Add `--selection-strategy semantic` if you want the final render to use the helper-generated semantic selection by default.

### Extract mono 16k audio for transcription
```bash
ffmpeg -i input.mp4 -vn -ac 1 -ar 16000 -c:a libmp3lame -b:a 128k -y audio.mp3
```

### Generate a preview clip for fast review
```bash
ffmpeg -i input.mp4 -ss 00:00:00 -to 00:00:30 -c:v libx264 -preset veryfast -crf 23 -c:a aac -b:a 128k -y preview.mp4
```

### Burn subtitles after review
```bash
ffmpeg -i input.mp4 -vf "subtitles='video.srt':force_style='FontName=Microsoft YaHei,FontSize=22,Bold=1,PrimaryColour=&H0000DEFF,OutlineColour=&H00000000,Outline=2,Alignment=2,MarginV=30'" -c:a copy -y output_subtitled.mp4
```

### Generate a local HTML review page
```bash
python .codex/skills/video-skills/scripts/generate_review_page.py --video-path input.mp4 --artifacts-dir transcript_artifacts --output-html review.html
```

If `subtitles_with_time.corrected.json` exists, the review page and later subtitle export steps should prefer that corrected file.

### Build a semantic first-pass delete list
```bash
python .codex/skills/video-skills/scripts/semantic_cut_review_helper.py --video-path input.mp4 --artifacts-dir transcript_artifacts --output-json review.semantic-selected.json
```

Use this when the literal timestamp candidates are not enough and you need a more conservative pass that removes repeated setup clauses and obvious restarts before manual review.

### Serve the review folder over HTTP when needed
```bash
python .codex/skills/video-skills/scripts/serve_review.py --root output/20260318_demo/3_review
```

### Execute the reviewed cut plan
```bash
python .codex/skills/video-skills/scripts/execute_cut_plan.py --video-path input.mp4 --selection-json review.selected.json --output-video output_cleaned.mp4 --audio-fade 0.04 --overwrite
```

When the selected segment list is empty, the current workflow will copy the source video through to the output path instead of failing.

### Export a frame-accurate cleaned clip
```bash
ffmpeg -i input.mp4 -ss START -to END -c:v libx264 -preset medium -crf 18 -c:a aac -b:a 192k -y cleaned_clip.mp4
```

### Concatenate reviewed keep-segments
Create `concat.txt`:
```text
file 'part-001.mp4'
file 'part-002.mp4'
file 'part-003.mp4'
```
Then run:
```bash
ffmpeg -f concat -safe 0 -i concat.txt -c copy -y merged.mp4
```

Re-encode instead of `-c copy` if segment boundaries drift or subtitle timing becomes inaccurate.

## Review Checkpoints

### Stage 1: Transcript sanity
- Confirm the source audio is the correct file and not a cached export from another take.
- Check names, jargon, product terms, code tokens, and number/version strings first.
- Compare with any user script only as a reference, not as an automatic replacement source.

### Stage 2: Subtitle quality
- Keep one cue on one line unless the user explicitly asks for multi-line captions.
- Remove obvious terminal punctuation only if it improves subtitle rhythm for this video style.
- Preserve commas and pauses that improve readability.

### Stage 3: Edit decisions
- Turn every proposed deletion into a timestamped item.
- Separate "delete words" from "delete silence" so the user can approve them independently.
- Keep rhetorical pauses, comic timing, and emphasis unless the user wants a faster cadence.

### Stage 4: Final render check
- Verify subtitle alignment on the rendered output, not just in `srt`.
- Watch for font fallback, clipped text, outline color issues, and unsafe bottom margins on mobile crops.
- If the render is intended for vertical platforms, inspect the safe area before delivery.
