# Benchmarking Notes

## Current Local Chinese Talking-Head Result

The current local benchmark used a few real Chinese talking-head samples, including:

- short news-anchor style speech
- personal daily vlog speech
- lifestyle vlog speech

Observed pattern on this machine:

- `whisper.cpp` often gave the best subtitle text.
- `faster-whisper` was close in text quality and remained the best default fit for this skill because it also provides word-level timestamps.
- `Vosk` worked reliably as a local fallback, but with weaker text quality.

## Why `auto` Still Prefers `faster-whisper`

This skill is optimized for more than text transcription alone:

- subtitle export
- timestamp review
- cut-candidate generation
- talking-head cleanup

The later steps benefit from word-level timing, which the current `faster-whisper` integration provides directly.

## Practical Policy

- Use `auto` for most end-to-end editing tasks.
- Use `whisper-cpp` when text quality is the top priority and precise word timing is less important.
- Use `Vosk` as a fully local fallback.
- For the most stable no-key result, combine a local backend with the Codex manual correction workflow.
