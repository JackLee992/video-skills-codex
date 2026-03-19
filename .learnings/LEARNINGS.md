## [LRN-20260319-001] best_practice

**Logged**: 2026-03-19T16:35:00+08:00
**Priority**: high
**Status**: promoted
**Area**: docs

### Summary
Short rhetorical lines in talking-head videos should not be auto-deleted just because they are brief.

### Details
During cleanup of a 93-second spoken promo, cues such as `差别在哪？`, `新政策到底有啥？`, and `一问三不知。` were initially flagged by length-only heuristics. In context, they carried emphasis, pacing, and CTA energy. Removing them made the delivery flatter and weakened transitions.

### Suggested Action
Treat short cues as review candidates, not automatic deletions. Keep them when they function as emphasis, pacing, or a CTA bridge.

### Metadata
- Source: user_feedback
- Related Files: references/correction-rules.md
- Tags: talking-head, review, heuristics, rhetoric
- Pattern-Key: preserve.rhetorical_short_cues

### Resolution
- **Resolved**: 2026-03-19T16:35:00+08:00
- **Commit/PR**: pending
- **Notes**: Promoted into `references/correction-rules.md`.

---

## [LRN-20260319-002] best_practice

**Logged**: 2026-03-19T16:35:00+08:00
**Priority**: high
**Status**: promoted
**Area**: docs

### Summary
Talking-head cleanup needs a semantic de-duplication pass after the first timestamp-based cut pass.

### Details
Even after obvious false starts and silence gaps were removed, the edit still contained semantic repetition such as repeated setup clauses and looped CTA phrasing. Re-reading the kept transcript as continuous prose exposed these overlaps faster than timeline-only inspection.

### Suggested Action
After generating a first cut, read the kept transcript straight through, remove adjacent meaning-level duplicates, and prefer the clearer complete sentence over repeated setup fragments.

### Metadata
- Source: conversation
- Related Files: references/correction-rules.md
- Tags: semantic-editing, deduplication, review
- Pattern-Key: review.semantic_dedup_pass

### Resolution
- **Resolved**: 2026-03-19T16:35:00+08:00
- **Commit/PR**: pending
- **Notes**: Promoted into `references/correction-rules.md`.

---

## [LRN-20260319-003] best_practice

**Logged**: 2026-03-19T16:35:00+08:00
**Priority**: medium
**Status**: promoted
**Area**: docs

### Summary
Very small audio fades improve perceived smoothness on hard-spliced talking-head cuts.

### Details
The edit remained audibly abrupt even when the retained transcript looked correct. Adding a short fade-in and fade-out to each kept audio segment reduced the hard-cut feeling without changing transcript boundaries.

### Suggested Action
Expose a per-segment audio fade flag on the final cut executor and document a default like `--audio-fade 0.04` to `0.05` for spoken-video cleanup.

### Metadata
- Source: conversation
- Related Files: scripts/execute_cut_plan.py, references/review-page.md, references/workflow.md
- Tags: audio, smoothing, ffmpeg, spoken-video
- Pattern-Key: edit.audio_fade_for_splices

### Resolution
- **Resolved**: 2026-03-19T16:35:00+08:00
- **Commit/PR**: pending
- **Notes**: Implemented in `scripts/execute_cut_plan.py` and documented.

---
