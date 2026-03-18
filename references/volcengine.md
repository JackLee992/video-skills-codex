# Volcengine / Doubao Speech Notes

This skill's transcription script is based on the official Volcengine docs reviewed on 2026-03-18 for the "大模型录音文件极速版识别 API".

## Environment Variables

- `VOLCENGINE_APP_ID`
  Maps to request header `X-Api-App-Key`.
- `VOLCENGINE_ACCESS_TOKEN`
  Maps to request header `X-Api-Access-Key`.
- `VOLCENGINE_RESOURCE_ID`
  Optional. Defaults to `volc.bigasr.auc_turbo`.

## Endpoint
```text
POST https://openspeech.bytedance.com/api/v3/auc/bigmodel/recognize/flash
```

## Required Headers
```text
X-Api-App-Key: <VOLCENGINE_APP_ID>
X-Api-Access-Key: <VOLCENGINE_ACCESS_TOKEN>
X-Api-Resource-Id: volc.bigasr.auc_turbo
X-Api-Request-Id: <uuid>
X-Api-Sequence: -1
```

## Request Body Shape
```json
{
  "user": {
    "uid": "your-app-id"
  },
  "audio": {
    "url": "https://example.com/audio.mp3"
  },
  "request": {
    "model_name": "bigmodel"
  }
}
```

`audio.url` and `audio.data` are alternatives. The bundled script supports both.

## Output Fields Used By This Skill

- `result.text`
  Full recognized text.
- `result.utterances[]`
  Subtitle-sized segments with `start_time`, `end_time`, and `text`.
- `result.utterances[].words[]`
  Word-level timestamps used to build review artifacts and cut candidates.

## Limits Called Out In The Official Doc

- Audio duration: up to 2 hours
- Audio size: up to 100 MB
- Audio format: WAV / MP3 / OGG OPUS
- Resource ID: `volc.bigasr.auc_turbo`

## Hotword Note
The official flash-recognition page reviewed for this adaptation documents App ID, Access Token, Resource ID, `audio.url` or `audio.data`, and the returned `utterances` structure. It does not show a hotword field in the example request body.

Inference from the docs:
- Direct hotword injection may require a different API, a separate self-learning configuration, or a newer parameter not shown in the flash endpoint example.
- For this Codex skill, treat domain dictionaries and recurring corrections as a post-transcription review step unless you re-check the current official docs and confirm the supported request fields.
