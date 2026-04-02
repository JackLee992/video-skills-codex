# Benchmarking Notes

## Current Local Chinese Talking-Head Result

The current local benchmark used a few real Chinese talking-head samples, including:

- short news-anchor style speech
- personal daily vlog speech
- lifestyle vlog speech

Observed pattern on this machine:

- `WhisperKit` is now the best Apple Silicon local-first addition when tokenizer and model folders are already cached.
- `WhisperKit base` is the best current default fit for speed plus Chinese subtitle quality.
- `WhisperKit small` is the better second pass when the user wants a slower but stronger local run.
- `whisper.cpp` often gave the best subtitle text.
- `faster-whisper` remained useful, especially when a Python-native backend is easier to deploy than WhisperKit.
- `Vosk` worked reliably as a local fallback, but with weaker text quality.

## Why `auto` Can Prefer `WhisperKit`

This skill is optimized for more than text transcription alone:

- subtitle export
- timestamp review
- cut-candidate generation
- talking-head cleanup

The later steps benefit from word-level timing, which both the current `WhisperKit` and `faster-whisper` integrations provide directly.

## Practical Policy

- Use `auto` for most end-to-end editing tasks.
- Use `whisperkit` on Apple Silicon when local speed and subtitle quality both matter.
- Use `whisperkit --whisperkit-profile quality` for important finals before manual correction.
- Use `whisper-cpp` when text quality is the top priority and precise word timing is less important.
- Use `Vosk` as a fully local fallback.
- For the most stable no-key result, combine a local backend with the Codex manual correction workflow.
