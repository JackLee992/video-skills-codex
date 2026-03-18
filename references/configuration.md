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

## Volcengine Credentials

1. Copy:
```text
.codex/skills/video-skills/.env.example
```
to:
```text
.codex/skills/video-skills/.env
```
2. Fill in:
```dotenv
VOLCENGINE_APP_ID=your_app_id_here
VOLCENGINE_ACCESS_TOKEN=your_access_token_here
VOLCENGINE_SECRET=optional_secret_here
VOLCENGINE_RESOURCE_ID=volc.bigasr.auc_turbo
```
3. Re-run:
```powershell
python .codex/skills/video-skills/scripts/check_video_env.py
```

## Where To Get Volcengine Values

- `VOLCENGINE_APP_ID`: the application key used in the official request header `X-Api-App-Key`
- `VOLCENGINE_ACCESS_TOKEN`: the access key used in the official request header `X-Api-Access-Key`
- `VOLCENGINE_SECRET`: optional to keep alongside the skill for future flows; the current `flash` transcription script does not send it
- `VOLCENGINE_RESOURCE_ID`: optional override; keep `volc.bigasr.auc_turbo` unless you intentionally switch recognition resources

## Validation Checklist

- `ffmpeg` and `ffprobe` resolve successfully
- `ffmpeg -filters` includes `subtitles`
- `.env` exists
- `VOLCENGINE_APP_ID` is configured
- `VOLCENGINE_ACCESS_TOKEN` is configured
