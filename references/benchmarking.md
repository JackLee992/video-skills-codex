# Benchmarking Notes

## Current Local Chinese Talking-Head Result

Benchmarks below were recorded on `2026-04-02` on an Apple Silicon machine (`Apple M1 Pro 16GB`).

### Short Sample: `sample_cn_16k.wav` (`23.69s`)

The short sample uses the fixed reference text in [`ground_truth.txt`](/Users/elainelee999/Documents/Playground/asr-bench/ground_truth.txt), so we can compare speed and normalized CER together.

All Chinese-oriented runs below used `--language zh`.

| Backend | Model/Profile | Command time | Pipeline time | Realtime factor | CER | Notes |
| --- | --- | ---: | ---: | ---: | ---: | --- |
| `whisperkit` | `fast` (`base`) | `3.37s` | `2.31s` | `10.2x` | `0.535` | Fast and stable, but proper nouns were still weak. |
| `whisperkit` | `quality` (`small`) | `4.00s` | `2.76s` | `9.9x` | `0.167` | Best overall text quality on the Chinese sample. |
| `whisper-cpp` | `tiny` | `1.26s` | n/a | `18.8x` | `0.553` | Fastest local fallback, but weaker Chinese text. |
| `whisper-cpp` | `base` | failed | failed | n/a | n/a | `ggml-metal` context initialization failed on this machine/build. |

### Important Note About Language Hinting

`WhisperKit quality` is strong on Chinese once we pass `--language zh`.

Without the language hint, the same short sample drifted into English on this machine:

- `whisperkit quality` without `--language zh`: `CER ≈ 2.272`
- `whisperkit quality` with `--language zh`: `CER ≈ 0.167`

For Chinese subtitle jobs, the practical default should be:

- use `--language zh`
- use `--whisperkit-profile fast` for the first pass
- use `--whisperkit-profile quality` when the user wants a slower but better second pass

### Real Video: `c在中央美术学院上学是怎样的一种体验？.mp4` (`396.62s`)

Both runs below used `--language zh`.

| Backend | Profile | Command time | Pipeline time | Realtime factor | Keyword quality signal |
| --- | --- | ---: | ---: | ---: | --- |
| `whisperkit` | `fast` (`base`) | `42.08s` | `40.69s` | `9.4x` | `美术馆=4`, `就业=5`, `雕塑=10`, `设计学院=2`, `中央美院=0` |
| `whisperkit` | `quality` (`small`) | `42.46s` | `41.05s` | `9.3x` | `美术馆=6`, `就业=6`, `雕塑=12`, `设计学院=2`, `中央美院=6` |

Observed pattern on this machine:

- `WhisperKit` is the best current Apple Silicon local-first fit for this repo.
- `WhisperKit fast` remains the safest default because it is quick and stable.
- `WhisperKit quality` gives clearly better Chinese keyword recovery once the language is pinned to Chinese.
- On this long sample, `quality` did not meaningfully hurt throughput compared with `fast`.
- `quality` still introduced some proper-noun hallucinations such as `朱扬美娅`, so it is better treated as a stronger draft than a final corrected transcript.
- `whisper.cpp tiny` is still useful as a lightweight fallback, but it is not the preferred Chinese default.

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
- Use `whisperkit --whisperkit-profile fast --language zh` as the current default for Chinese jobs.
- Use `whisperkit --whisperkit-profile quality --language zh` for important finals before manual correction.
- Use `whisper-cpp` as a lightweight fallback when WhisperKit is unavailable.
- Use `Vosk` as a fully local fallback.
- For the most stable no-key result, combine a local backend with the Codex manual correction workflow.
