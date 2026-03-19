## [FEAT-20260319-001] semantic_cut_review_helper

**Logged**: 2026-03-19T16:35:00+08:00
**Priority**: medium
**Status**: resolved
**Area**: docs

### Requested Capability
Add a helper that converts transcript artifacts into a first-pass "smooth" selection JSON focused on semantic de-duplication and natural joins.

### User Context
The current pipeline can detect silence gaps and obvious short cues, but repeated meaning-level clauses still need manual review. This shows up most in spoken promos and CTA-heavy scripts.

### Complexity Estimate
medium

### Suggested Implementation
Add a post-processing script that reads `subtitles_with_time.json`, `cut_candidates.json`, and optionally word timings, then emits a conservative review file that favors sentence-boundary cuts, repeated setup removal, and CTA smoothness hints instead of aggressive micro-trims.

### Metadata
- Frequency: recurring
- Related Features: execute_cut_plan, generate_review_page, process_video

### Resolution
- **Resolved**: 2026-03-19T16:55:00+08:00
- **Commit/PR**: pending
- **Notes**: Implemented as `scripts/semantic_cut_review_helper.py` and integrated into `scripts/process_video.py`.

---
