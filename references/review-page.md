# Review Page Workflow

Use the local review page when transcript artifacts exist and the user wants manual control over which lines or silence gaps should be removed.

## Generate The Review Page

```powershell
python .codex/skills/video-skills/scripts/generate_review_page.py `
  --video-path "output/20260318_demo/1_source/input.mp4" `
  --artifacts-dir "output/20260318_demo/2_transcript/transcript_artifacts" `
  --output-html "output/20260318_demo/3_review/review.html" `
  --page-title "口播审核页"
```

This writes:

- `review.html`
- `review.auto-selected.json`

The HTML is self-contained: transcript data is embedded directly in the page, so opening it does not require separate JSON fetches.

If you want a more natural first pass before manual review, generate a semantic helper file too:

```powershell
python .codex/skills/video-skills/scripts/semantic_cut_review_helper.py `
  --video-path "output/20260318_demo/1_source/input.mp4" `
  --artifacts-dir "output/20260318_demo/2_transcript/transcript_artifacts" `
  --output-json "output/20260318_demo/3_review/review.semantic-selected.json"
```

For the all-in-one flow, `process_video.py` also generates this file automatically. Pass `--selection-strategy semantic` only when you want the final render to use it directly instead of the page's literal auto suggestions.

## Review Interactively

Inside the page:

- Click a card to seek the video
- Tick a card to mark it for deletion
- Use `仅候选` to focus on AI suggestions
- Use `仅静音` to review silence gaps separately
- Use `导出删除清单` to save the final selection JSON

The page also overlays subtitles on the video and lets you adjust preview style without changing the final `srt`.
You can import either the page's own `review.auto-selected.json` or the helper-generated `review.semantic-selected.json` as your starting point.

## If Direct File Playback Fails

Some browsers behave better when the review folder is served over HTTP instead of opened as `file://`.

Run:

```powershell
python .codex/skills/video-skills/scripts/serve_review.py --root "output/20260318_demo/3_review"
```

Then open:

```text
http://127.0.0.1:8765/
```

## Execute The Final Cut

After exporting the reviewed JSON:

```powershell
python .codex/skills/video-skills/scripts/execute_cut_plan.py `
  --video-path "output/20260318_demo/1_source/input.mp4" `
  --selection-json "output/20260318_demo/3_review/review.selected.json" `
  --output-video "output/20260318_demo/4_output/output_cleaned.mp4" `
  --audio-fade 0.04 `
  --overwrite
```

Useful flags:

- `--dry-run`
  Write the plan and ffmpeg filter graph without rendering.
- `--pad-before 0.05 --pad-after 0.08`
  Extend delete ranges to absorb tiny mouth-noise or trailing silence.
- `--audio-fade 0.04`
  Add a short fade-in and fade-out to each kept audio segment so spoken edits feel less abrupt.

## Generated Plan Files

`execute_cut_plan.py` writes a companion plan folder containing:

- `cut_plan.json`
- `filter_complex.txt`
- `run_ffmpeg.txt`

This makes the final edit reproducible and reviewable.
