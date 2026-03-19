# Correction Rules

Use these rules when reviewing ASR output, preparing subtitles, or drafting a cut list for talking-head videos.

## Preserve Exact Tokens
Do not "normalize" these into approximate speech-like spellings:

- Product names and person names
- English tool names such as `ffmpeg`, `GitHub`, `Docker`, `Node.js`
- Slash commands and API paths such as `/v1/chat/completions`
- Letter-number combinations such as `GPT-5.4`, `API Key`, `16k`, `1080p`

When a token appears in user-provided notes, treat that spelling as authoritative unless the user corrects it.

## Common ASR Failure Modes

### 1. Homophone substitutions
- Chinese names often become same-sound common words.
- Product terms often become phonetically similar but semantically wrong text.
- Re-check any unusual noun that appears only once.

### 2. Mixed-language tokens
- English words may be split, lowercased, or replaced with similar-sounding Chinese text.
- Version labels and model names are easy to corrupt.
- Reconstruct the exact token when context is clear.

### 3. Missing short function words
- ASR often drops short fillers and short connectors, but it also drops meaningful words such as "第", "是", "个", "先", or "再".
- Compare odd grammar against the surrounding utterances before assuming the speaker misspoke.

### 4. False restarts and double starts
- Phrases like "我我我", "然后然后", or a repeated first clause often signal a restart.
- Keep the final fluent clause and mark the broken start as a review candidate.
- Do not delete both halves without checking the timeline.

## Subtitle Cleanup Style

### Safe defaults
- Keep each cue short and readable.
- Prefer one cue per line.
- Collapse repeated whitespace.
- Preserve meaningful commas and clause breaks.

### Optional style changes
- Remove terminal `。`, `！`, `？`, `.`, `!`, `?` only if the target platform style prefers cleaner subtitle endings.
- Keep terminal punctuation for educational, dramatic, or quote-heavy videos when it improves clarity.

### Do not over-edit
- Preserve the speaker's meaning and tone.
- Do not rewrite spoken language into polished article prose unless the user asks for a rewrite.

## Talking-Head Cut Heuristics

### Usually safe to remove
- Filler-only cues such as `嗯`, `呃`, `啊`, `那个`, `就是`
- Clear false starts immediately replaced by the corrected phrase
- Long dead air with no rhetorical purpose
- Empty mouth-noise gaps before the sentence truly starts

### Usually keep unless asked otherwise
- Deliberate pause before a key point
- Pause after a joke or punchline
- Short breath that keeps the cadence natural
- Hesitation that carries emotional meaning
- Very short rhetorical cues such as `差别在哪？`, `新政策到底有啥？`, or `一问三不知。` when they function as emphasis, pacing, or a CTA bridge

### Semantic de-duplication pass
- After the first cleanup pass, re-read the kept transcript as continuous prose and look for adjacent clauses that say the same thing twice.
- When two nearby clauses overlap semantically, keep the clearer and more complete version instead of blindly keeping both because the timestamps differ.
- Repeated setup lines are usually safer to remove than repeated payoff lines.
- If removing a duplicate causes an awkward jump, restore the fuller sentence and trim a neighboring restart instead.

### Smoothness pass
- Prefer cuts on sentence boundaries or natural pauses over cuts inside a clause.
- Avoid building a final line from too many tiny kept islands unless the user explicitly wants a fast, punchy cadence.
- If a cut is semantically correct but still sounds abrupt, add a short per-segment audio fade such as `--audio-fade 0.04`.

### Always review manually
- Technical terms near a pause
- Pauses around numbers, versions, prices, or names
- Clauses where deleting a restart changes the grammar

## Review Checklist
- Does each subtitle still match the spoken meaning?
- Are all names and branded terms spelled exactly right?
- Did a silence cut accidentally remove the first consonant or syllable of the next clause?
- Did a word-level correction drift away from the actual timestamp boundaries?
- Is the final subtitle style consistent across the whole video?
