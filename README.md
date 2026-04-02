# video-skills-codex

Transcript-first local video editing for Codex.

This skill is designed for short talking-head and spoken videos where the safest workflow is:

1. extract audio
2. transcribe it
3. review text and timestamps
4. decide cuts from transcript artifacts
5. render the cleaned video

It now includes:

- environment checks for `ffmpeg`, `ffprobe`, Python, Node, and transcription backend readiness
- multi-backend transcription with local-first auto selection
- `WhisperKit`, `faster-whisper`, `whisper.cpp`, `Vosk`, OpenAI, and Volcengine backend support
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
| `scripts/transcribe_audio.py` | Pick a transcription backend and write normalized transcript JSON |
| `scripts/apply_subtitle_corrections.py` | Apply human-reviewed subtitle text fixes and write corrected subtitle artifacts |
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

On Apple M-series Macs, this check now also detects whether the current device can use the WhisperKit local fast path for efficient transcription and tells you what is still missing if it is not fully configured yet.

Then run the default end-to-end workflow:

```bash
python .codex/skills/video-skills/scripts/process_video.py --video-path input.mp4 --overwrite
```

The default transcription backend is now `auto`, which prefers local backends before cloud backends. On Apple Silicon, `auto` can now use `WhisperKit` when it is configured. To force a specific backend, add for example:

```bash
python .codex/skills/video-skills/scripts/process_video.py --video-path input.mp4 --transcription-backend faster-whisper --overwrite
```

To use the new WhisperKit profiles explicitly:

```bash
python .codex/skills/video-skills/scripts/process_video.py --video-path input.mp4 --transcription-backend whisperkit --whisperkit-profile fast --overwrite
python .codex/skills/video-skills/scripts/process_video.py --video-path input.mp4 --transcription-backend whisperkit --whisperkit-profile quality --overwrite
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

List backend readiness:

```bash
python .codex/skills/video-skills/scripts/transcribe_audio.py --list-backends
```

On Apple Silicon, the recommended split is:

- `fast` -> WhisperKit `base`
- `quality` -> WhisperKit `small`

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

### 4. Codex manual correction workflow

If you want Codex to do a second-pass typo review without any API key:

1. Run the local transcription workflow first.
2. Ask Codex to review:
   - `transcript_artifacts/subtitles_with_time.json`
   - `transcript_artifacts/readable.txt`
   - optional `transcript_artifacts/subtitles_words.json`
3. Save the reviewed fixes in a JSON file such as:

```json
[
  {"id": 3, "corrected_text": "正确字幕文本", "note": "修正专有名词"},
  {"id": 7, "corrected_text": "另一条修正后的字幕"}
]
```

4. Apply the corrections:

```bash
python .codex/skills/video-skills/scripts/apply_subtitle_corrections.py \
  --subtitles-path transcript_artifacts/subtitles_with_time.json \
  --corrections-json subtitle_corrections.json
```

This writes:

- `subtitles_with_time.corrected.json`
- `readable.corrected.txt`
- `full_text.corrected.txt`
- `subtitle_corrections.report.md`

If the corrected subtitle JSON exists, `process_video.py` and `generate_review_page.py` will automatically prefer it for SRT export and review-page display.

This also fits the new local-first flow well:

1. run `whisperkit` with `fast` for the first pass
2. rerun with `quality` only when the video matters enough to justify a slower pass
3. ask Codex to do manual subtitle correction on the resulting artifacts

## Real Benchmark

The current Apple Silicon benchmark was measured on `2026-04-02` on an `Apple M1 Pro 16GB` machine using this real Chinese video:

- `c在中央美术学院上学是怎样的一种体验？.mp4`
- duration: `396.57s`
- command style: `transcribe_audio.py --backend whisperkit --language zh`

| Backend/Profile | Model | Real command time | Effective speed | Estimated time for 1h video | Notes |
| --- | --- | ---: | ---: | ---: | --- |
| `whisper-cpp tiny` | `ggml-tiny` | `13.79s` | `28.76x realtime` | `125.2s` (`2m 05s`) | Fastest by far, but much weaker on Chinese keywords and proper nouns. |
| `whisperkit fast` | WhisperKit `base` | `41.54s` | `9.55x realtime` | `377.1s` (`6m 17s`) | Best default tradeoff for speed and acceptable Chinese quality. |
| `whisperkit quality` | WhisperKit `small` | `42.23s` | `9.39x realtime` | `383.4s` (`6m 23s`) | Similar speed, but stronger Chinese keyword recovery. |
| `whisper-cpp base` | `ggml-base` | failed | n/a | n/a | `ggml-metal` context initialization failed on this `M1 Pro` setup. |

Quality notes from this same video:

- `whisper.cpp tiny` was much faster, but it missed `中央美院`, `美术馆`, `就业`, and `设计学院` completely in this sample.
- `quality` recovered `中央美院` `6` times, while `fast` recovered `0` times.
- `quality` also recovered more `美术馆`, `就业`, and `雕塑` mentions than `fast`.
- `quality` still produced some proper-noun hallucinations, so it is best treated as a stronger draft before Codex manual correction.

Practical takeaway:

- Use `fast` as the default profile for everyday local work.
- Use `quality` when the video matters enough to justify a second pass.
- Use `whisper-cpp tiny` only when speed matters much more than Chinese text quality.
- On this machine, both profiles suggest that a `1h` Chinese talking-head video will usually finish in about `6.3` to `6.4` minutes.

## Output Structure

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

## Backend Configuration

`.env` is optional for local-first use. If you put WhisperKit assets in the repo default folders below, the local backend can work without any `.env` file:

```text
models/
  whisperkit/
    openai_whisper-base/
    openai_whisper-small/
  whisperkit-tokenizers/
```

Use `.env` only when you want to override paths, choose cloud keys, or change defaults globally.

Example `.env`:

```dotenv
TRANSCRIBE_BACKEND=auto
TRANSCRIBE_LANGUAGE=auto

WHISPERKIT_CLI=whisperkit-cli
WHISPERKIT_PROFILE=fast
WHISPERKIT_TOKENIZER_PATH=/absolute/path/to/whisperkit-tokenizers
WHISPERKIT_FAST_MODEL_PATH=/absolute/path/to/openai_whisper-base
WHISPERKIT_QUALITY_MODEL_PATH=/absolute/path/to/openai_whisper-small

FASTER_WHISPER_MODEL=tiny
FASTER_WHISPER_DEVICE=auto
FASTER_WHISPER_COMPUTE_TYPE=int8

WHISPER_CPP_CLI=whisper-cli
WHISPER_CPP_MODEL=/absolute/path/to/ggml-model.bin

VOSK_MODEL_PATH=/absolute/path/to/vosk-model

OPENAI_API_KEY=...
OPENAI_TRANSCRIBE_MODEL=whisper-1

VOLCENGINE_APP_ID=...
VOLCENGINE_ACCESS_TOKEN=...
VOLCENGINE_RESOURCE_ID=volc.bigasr.auc_turbo
```

Backend notes:

- `auto` prefers `faster-whisper`, then `whisper.cpp`, then `Vosk`, then the cloud backends.
- `faster-whisper` and `Vosk` need optional Python packages installed in the active environment.
- The default `faster-whisper` model is `tiny` to keep first-run local setup lightweight. Increase it later if you want better accuracy.
- `whisper.cpp` needs `whisper-cli` plus a local GGML model file.
- OpenAI defaults to `whisper-1` because timestamp support fits this pipeline best.

## Current Local Backend Guidance

Current real-world Chinese talking-head tests on this machine showed a clear pattern:

- `whisper.cpp` usually gave the best subtitle text among the local backends on short Chinese talking-head and vlog samples.
- `faster-whisper` was very close, and was usually the best overall fit for this skill because it also provides word-level timestamps.
- `Vosk` worked as a fully local fallback, but text quality was noticeably weaker.

That is why the default `auto` mode still prefers `faster-whisper` first:

- this skill is not only a subtitle exporter; it also builds cut suggestions and review artifacts
- `faster-whisper` currently gives the best balance of text quality plus word-level timing for later edit steps
- `whisper.cpp` is a strong text-first fallback and is often worth forcing when you care more about subtitle text than word-level edit precision

Practical recommendation:

- Use `auto` for the normal editing workflow.
- Use `--transcription-backend whisper-cpp` when subtitle text quality matters more than word-level timing.
- Use the Codex manual correction workflow after local ASR when you want the most stable no-key result.

## References

- `SKILL.md`
- `references/benchmarking.md`
- `references/workflow.md`
- `references/review-page.md`
- `references/correction-rules.md`
- `references/configuration.md`
