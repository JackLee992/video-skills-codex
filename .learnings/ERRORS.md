## [ERR-20260319-001] volcengine_transcribe

**Logged**: 2026-03-19T16:35:00+08:00
**Priority**: high
**Status**: pending
**Area**: infra

### Summary
Volcengine transcription fails under restricted network sandbox even when credentials are configured correctly.

### Error
```
Volcengine request failed: <urlopen error [WinError 10061] 由于目标计算机积极拒绝，无法连接。>
```

### Context
- Command or operation attempted: end-to-end processing through `scripts/process_video.py`
- Input or parameters used: `--video-path D:\video_cut_test_res.mp4 --overwrite`
- Relevant environment details: local tools were installed and `.env` was valid; rerunning with network escalation succeeded

### Suggested Fix
When the environment blocks outbound access, request escalation immediately instead of retrying local steps. Keep the workflow docs explicit that transcription is the network-dependent stage.

### Metadata
- Reproducible: yes
- Related Files: scripts/process_video.py, scripts/volcengine_transcribe.py
- See Also: LRN-20260319-002

---
