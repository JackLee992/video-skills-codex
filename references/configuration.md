# Configuration

## Windows Environment Setup

### Install FFmpeg
As of 2026-03-18, the local Codex environment on this machine works with:

```powershell
winget install --id Gyan.FFmpeg --exact --source winget --accept-source-agreements --accept-package-agreements
```

If `ffmpeg` is still not recognized immediately after installation, reopen the terminal or use the WinGet shim path directly:

```text
C:\Users\<YourUser>\AppData\Local\Microsoft\WinGet\Links\ffmpeg.exe
```

Check subtitle support:

```powershell
ffmpeg -hide_banner -filters | Select-String subtitles
```

The `subtitles` filter should exist. If it does not, the build likely lacks `libass` support and subtitle burn-in will fail.

## Transcription Backends

1. For local Apple Silicon usage, `.env` is optional if you place WhisperKit assets in the default repo folders:
```text
.codex/skills/video-skills/models/whisperkit/openai_whisper-base
.codex/skills/video-skills/models/whisperkit/openai_whisper-small
.codex/skills/video-skills/models/whisperkit-tokenizers
```
2. Copy:
```text
.codex/skills/video-skills/.env.example
```
to:
```text
.codex/skills/video-skills/.env
```
3. Fill in overrides only when needed:
```dotenv
TRANSCRIBE_BACKEND=auto
TRANSCRIBE_LANGUAGE=auto

WHISPERKIT_CLI=whisperkit-cli
WHISPERKIT_PROFILE=fast
WHISPERKIT_TOKENIZER_PATH=
WHISPERKIT_FAST_MODEL_PATH=
WHISPERKIT_QUALITY_MODEL_PATH=

FASTER_WHISPER_MODEL=tiny
FASTER_WHISPER_DEVICE=auto
FASTER_WHISPER_COMPUTE_TYPE=int8

WHISPER_CPP_CLI=whisper-cli
WHISPER_CPP_MODEL=

VOSK_MODEL_PATH=

OPENAI_API_KEY=
OPENAI_TRANSCRIBE_MODEL=whisper-1
OPENAI_BASE_URL=https://api.openai.com/v1

VOLCENGINE_APP_ID=
VOLCENGINE_ACCESS_TOKEN=
VOLCENGINE_SECRET=
VOLCENGINE_RESOURCE_ID=volc.bigasr.auc_turbo
```
4. Re-run:
```powershell
python .codex/skills/video-skills/scripts/check_video_env.py
```

5. Optionally inspect backend readiness directly:
```powershell
python .codex/skills/video-skills/scripts/transcribe_audio.py --list-backends
```

## Local Backend Notes

- `whisperkit`: best fit on Apple Silicon when you want a local backend with word timestamps and stronger Chinese subtitle quality. Use `WHISPERKIT_PROFILE=fast` for the `base` model and `WHISPERKIT_PROFILE=quality` for the `small` model.
- `whisperkit` can auto-discover repo-local assets in `models/whisperkit/` and `models/whisperkit-tokenizers/`, so `.env` is not required for the default local path.
- `faster-whisper`: install the optional Python package into the environment used by Codex. The default model is `tiny` so the first local setup is smaller and faster.
- `whisper.cpp`: install `whisper-cli` and set `WHISPER_CPP_MODEL` to a local GGML model file.
- `Vosk`: install the optional Python package and point `VOSK_MODEL_PATH` at an unpacked local model directory.
- `auto` mode prefers local backends in this order: `whisperkit`, `faster-whisper`, `whisper.cpp`, `Vosk`, then the cloud backends.

## WhisperKit Install And Download Notes

- Install tools:
```bash
brew install whisperkit-cli whisper-cpp
```
- Keep tokenizer and model caches in explicit local folders so they can be reused across runs.
- If the default downloader stalls on large CoreML weights, use the proven fallback:
  - `hf-mirror.com` for model files
  - `curl --http1.1 -L --fail` for small files
  - ranged downloads for large `weight.bin` files
  - concatenate `weight.bin.part*` into `weight.bin`
  - retry only the missing parts instead of restarting the whole download
- Recommended current mapping on Apple Silicon:
  - `fast` -> WhisperKit `base`
  - `quality` -> WhisperKit `small`

## Where To Get Volcengine Values

- `VOLCENGINE_APP_ID`: the application key used in the official request header `X-Api-App-Key`
- `VOLCENGINE_ACCESS_TOKEN`: the access key used in the official request header `X-Api-Access-Key`
- `VOLCENGINE_SECRET`: optional to keep alongside the skill for future flows; the current `flash` transcription script does not send it
- `VOLCENGINE_RESOURCE_ID`: optional override; keep `volc.bigasr.auc_turbo` unless you intentionally switch recognition resources

## Validation Checklist

- `ffmpeg` and `ffprobe` resolve successfully
- `ffmpeg -filters` includes `subtitles`
- `.env` exists
- at least one transcription backend shows as ready
- if using `whisperkit`, tokenizer and model folders point to valid local directories
- if using `whisper.cpp`, `WHISPER_CPP_MODEL` points to a valid local file
- if using `Vosk`, `VOSK_MODEL_PATH` points to a valid local directory
