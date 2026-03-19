# video-skills-codex

Transcript-first local video editing for Codex.

This skill is designed for short talking-head and spoken videos where the safest workflow is:

1. extract audio
2. transcribe it
3. review text and timestamps
4. decide cuts from transcript artifacts
5. render the cleaned video

It now includes:

- environment checks for `ffmpeg`, `ffprobe`, Python, Node, and Volcengine credentials
- Volcengine / Doubao Speech transcription
- normalized transcript artifacts for review
- a local HTML review page
- `srt` export
- final cut execution with optional per-segment audio fades
- a semantic first-pass review helper for smoother, less repetitive talking-head edits

## Repo Layout

```text
.
├─ SKILL.md
├─ README.md
├─ .env.example
├─ scripts/
├─ references/
├─ agents/
└─ .learnings/
```

## Main Scripts

| Script | Purpose |
| --- | --- |
| `scripts/check_video_env.py` | Validate local tooling and `.env` configuration |
| `scripts/volcengine_transcribe.py` | Send audio to Volcengine speech recognition |
| `scripts/prepare_video_artifacts.py` | Generate normalized subtitle and cut-candidate artifacts |
| `scripts/generate_review_page.py` | Build a self-contained local HTML review page |
| `scripts/semantic_cut_review_helper.py` | Generate a conservative semantic first-pass delete list |
| `scripts/export_srt.py` | Export `srt` subtitles from normalized JSON |
| `scripts/execute_cut_plan.py` | Render the final cleaned video from a reviewed selection JSON |
| `scripts/process_video.py` | Run the end-to-end workflow for one source video |

## Quick Start

Run the environment check first:

```bash
python .codex/skills/video-skills/scripts/check_video_env.py
```

Then run the default end-to-end workflow:

```bash
python .codex/skills/video-skills/scripts/process_video.py --video-path input.mp4 --overwrite
```

This will:

- create a dated working folder under `output/`
- copy the source video into `1_source/` by default
- extract mono 16k audio
- transcribe the audio
- generate transcript artifacts
- export `video.srt`
- generate `review.html`
- generate `review.semantic-selected.json`
- render `4_output/output_cleaned.mp4`

If you want the final render to use the semantic helper output by default, add:

```bash
--selection-strategy semantic
```

## Recommended Workflow

### 1. Check environment

```bash
python .codex/skills/video-skills/scripts/check_video_env.py
```

### 2. One-command workflow

```bash
python .codex/skills/video-skills/scripts/process_video.py --video-path input.mp4 --overwrite
```

### 3. Manual review workflow

Generate the HTML review page:

```bash
python .codex/skills/video-skills/scripts/generate_review_page.py --video-path input.mp4 --artifacts-dir transcript_artifacts --output-html review.html
```

Generate the semantic helper selection:

```bash
python .codex/skills/video-skills/scripts/semantic_cut_review_helper.py --video-path input.mp4 --artifacts-dir transcript_artifacts --output-json review.semantic-selected.json
```

Execute the reviewed cut plan:

```bash
python .codex/skills/video-skills/scripts/execute_cut_plan.py --video-path input.mp4 --selection-json review.selected.json --output-video output_cleaned.mp4 --audio-fade 0.04 --overwrite
```

## Output Structure

```text
output/YYYYMMDD_project/
  1_source/
    input.mp4
  2_transcript/
    audio.mp3
    volcengine_result.json
    volcengine_result.meta.json
    transcript_artifacts/
      subtitles_with_time.json
      subtitles_words.json
      readable.txt
      full_text.txt
      cut_candidates.json
      manifest.json
  3_review/
    review.html
    review.auto-selected.json
    review.semantic-selected.json
    review.semantic-selected.report.md
    video.srt
  4_output/
    output_cleaned.mp4
```

## Editing Notes

- Keep originals untouched.
- Prefer transcript-guided decisions over waveform-only cutting.
- Short rhetorical lines are often useful pacing devices and should be reviewed, not auto-deleted blindly.
- After removing obvious silence and false starts, do a semantic de-duplication pass.
- If cuts sound too abrupt, use `--audio-fade 0.04` to `0.05`.

## Credentials

Copy `.env.example` to `.env` and fill in:

```dotenv
VOLCENGINE_APP_ID=...
VOLCENGINE_ACCESS_TOKEN=...
VOLCENGINE_SECRET=optional
VOLCENGINE_RESOURCE_ID=volc.bigasr.auc_turbo
```

## References

- `SKILL.md`
- `references/workflow.md`
- `references/review-page.md`
- `references/correction-rules.md`
- `references/configuration.md`

