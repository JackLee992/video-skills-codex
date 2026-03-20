#!/usr/bin/env python3

import argparse
import json
import os
from pathlib import Path


HTML_TEMPLATE = """<!doctype html>
<html lang="zh-CN">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>{page_title}</title>
  <style>
    :root {{
      --bg: #0d1117;
      --panel: #161b22;
      --panel-soft: #1f2630;
      --line: #30363d;
      --text: #e6edf3;
      --muted: #8b949e;
      --accent: #2f81f7;
      --danger: #ff7b72;
      --warn: #d29922;
      --good: #3fb950;
    }}
    * {{ box-sizing: border-box; }}
    body {{
      margin: 0;
      font-family: "Microsoft YaHei", "PingFang SC", sans-serif;
      background: radial-gradient(circle at top, #152238 0%, var(--bg) 45%);
      color: var(--text);
    }}
    a {{ color: #9ecbff; }}
    .app {{
      display: grid;
      grid-template-columns: minmax(360px, 1.2fr) minmax(360px, 0.9fr);
      min-height: 100vh;
    }}
    .left, .right {{
      padding: 20px;
    }}
    .sticky {{
      position: sticky;
      top: 0;
    }}
    .panel {{
      background: rgba(22, 27, 34, 0.88);
      border: 1px solid rgba(255,255,255,0.08);
      border-radius: 18px;
      backdrop-filter: blur(8px);
      box-shadow: 0 20px 40px rgba(0,0,0,0.25);
    }}
    .hero {{
      padding: 20px;
      margin-bottom: 16px;
    }}
    .hero h1 {{
      margin: 0 0 8px;
      font-size: 28px;
    }}
    .hero p {{
      margin: 0;
      color: var(--muted);
      line-height: 1.55;
    }}
    .video-panel {{
      padding: 16px;
    }}
    .video-wrap {{
      position: relative;
      border-radius: 16px;
      overflow: hidden;
      background: #000;
      border: 1px solid rgba(255,255,255,0.08);
    }}
    video {{
      width: 100%;
      display: block;
      max-height: 70vh;
      background: #000;
    }}
    .subtitle-overlay {{
      position: absolute;
      left: 6%;
      right: 6%;
      bottom: 10%;
      text-align: center;
      pointer-events: none;
      color: #ffffff;
      font-size: 28px;
      line-height: 1.45;
      font-weight: 700;
      text-shadow: 0 4px 18px rgba(0, 0, 0, 0.9);
    }}
    .subtitle-chip {{
      display: inline-block;
      padding: 8px 14px;
      border-radius: 14px;
      background: rgba(0, 0, 0, 0.42);
    }}
    .controls {{
      display: grid;
      grid-template-columns: repeat(2, minmax(0, 1fr));
      gap: 12px;
      margin-top: 16px;
    }}
    .control-card {{
      padding: 14px;
      background: var(--panel-soft);
      border: 1px solid rgba(255,255,255,0.05);
      border-radius: 14px;
    }}
    .control-card h3 {{
      margin: 0 0 10px;
      font-size: 14px;
      color: var(--muted);
      text-transform: uppercase;
      letter-spacing: 0.04em;
    }}
    .stack {{
      display: flex;
      flex-wrap: wrap;
      gap: 10px;
    }}
    button, .button-like {{
      border: 0;
      border-radius: 12px;
      padding: 10px 14px;
      font-weight: 700;
      cursor: pointer;
      color: white;
      background: #2f81f7;
      transition: transform .15s ease, opacity .15s ease;
    }}
    button:hover, .button-like:hover {{ transform: translateY(-1px); }}
    button.secondary {{
      background: #30363d;
      color: var(--text);
    }}
    button.warn {{
      background: #7d5f17;
    }}
    button.good {{
      background: #238636;
    }}
    input[type="range"] {{
      width: 100%;
    }}
    input[type="color"] {{
      width: 100%;
      height: 40px;
      padding: 0;
      border: 0;
      background: transparent;
    }}
    .meta {{
      display: flex;
      flex-wrap: wrap;
      gap: 10px;
      margin-top: 14px;
    }}
    .badge {{
      display: inline-flex;
      align-items: center;
      gap: 6px;
      padding: 6px 10px;
      border-radius: 999px;
      background: rgba(255,255,255,0.06);
      color: var(--muted);
      font-size: 12px;
    }}
    .list-panel {{
      padding: 16px;
    }}
    .toolbar {{
      display: flex;
      flex-wrap: wrap;
      gap: 10px;
      align-items: center;
      margin-bottom: 14px;
    }}
    .toolbar .pill {{
      padding: 8px 12px;
      border-radius: 999px;
      background: rgba(255,255,255,0.06);
      color: var(--text);
      cursor: pointer;
      border: 1px solid transparent;
    }}
    .toolbar .pill.active {{
      border-color: rgba(47, 129, 247, 0.6);
      background: rgba(47, 129, 247, 0.18);
    }}
    .stats {{
      color: var(--muted);
      font-size: 14px;
      margin-left: auto;
    }}
    .segment-list {{
      display: grid;
      gap: 10px;
      max-height: calc(100vh - 180px);
      overflow: auto;
      padding-right: 4px;
    }}
    .segment {{
      border: 1px solid rgba(255,255,255,0.06);
      border-radius: 14px;
      padding: 12px;
      background: rgba(255,255,255,0.03);
      cursor: pointer;
    }}
    .segment.current {{
      border-color: rgba(47, 129, 247, 0.55);
      background: rgba(47, 129, 247, 0.10);
    }}
    .segment.selected {{
      border-color: rgba(255, 123, 114, 0.55);
      background: rgba(255, 123, 114, 0.10);
    }}
    .segment-head {{
      display: flex;
      gap: 10px;
      align-items: center;
      margin-bottom: 8px;
    }}
    .segment-time {{
      color: var(--muted);
      font-size: 12px;
      min-width: 92px;
    }}
    .segment-text {{
      line-height: 1.5;
      white-space: pre-wrap;
    }}
    .segment-tags {{
      display: flex;
      flex-wrap: wrap;
      gap: 8px;
      margin-top: 10px;
    }}
    .tag {{
      display: inline-block;
      padding: 4px 8px;
      border-radius: 999px;
      font-size: 12px;
      background: rgba(255,255,255,0.07);
      color: var(--muted);
    }}
    .tag.reason {{
      color: #ffd8b0;
      background: rgba(210, 153, 34, 0.18);
    }}
    .tag.kind-gap {{
      color: #c9d1d9;
      background: rgba(139, 148, 158, 0.14);
    }}
    .tag.kind-utterance {{
      color: #c7f0d8;
      background: rgba(63, 185, 80, 0.12);
    }}
    .hint {{
      margin-top: 14px;
      padding: 12px;
      border-radius: 14px;
      background: rgba(255,255,255,0.04);
      color: var(--muted);
      line-height: 1.55;
      font-size: 13px;
    }}
    code {{
      display: block;
      margin-top: 8px;
      padding: 10px;
      border-radius: 10px;
      background: rgba(0,0,0,0.24);
      overflow-x: auto;
      color: #d2e4ff;
    }}
    @media (max-width: 1100px) {{
      .app {{ grid-template-columns: 1fr; }}
      .segment-list {{ max-height: none; }}
      .sticky {{ position: static; }}
    }}
  </style>
</head>
<body>
  <div class="app">
    <div class="left">
      <div class="sticky">
        <section class="panel hero">
          <h1>{page_title}</h1>
          <p>先审核，再执行剪辑。单击卡片可跳转播放，勾选表示删除该段，导出后交给执行脚本生成最终视频。</p>
          <div class="meta">
            <span class="badge">视频源: {video_label}</span>
            <span class="badge">总候选: <strong id="badge-suggested">0</strong></span>
            <span class="badge">已选删除: <strong id="badge-selected">0</strong></span>
          </div>
        </section>

        <section class="panel video-panel">
          <div class="video-wrap">
            <video id="video" controls preload="metadata" src="{video_src}"></video>
            <div id="subtitle-overlay" class="subtitle-overlay"><span class="subtitle-chip"></span></div>
          </div>

          <div class="controls">
            <div class="control-card">
              <h3>审核动作</h3>
              <div class="stack">
                <button id="select-suggested">选中 AI 候选</button>
                <button id="clear-selected" class="secondary">清空选择</button>
                <button id="export-json" class="good">导出删除清单</button>
                <label class="button-like secondary">
                  导入删除清单
                  <input id="import-json" type="file" accept="application/json" hidden>
                </label>
              </div>
            </div>

            <div class="control-card">
              <h3>字幕预览样式</h3>
              <label>字号 <input id="font-size" type="range" min="18" max="44" value="28"></label>
              <label>颜色 <input id="font-color" type="color" value="#ffffff"></label>
              <label>底色 <input id="bg-color" type="color" value="#000000"></label>
              <label>底边距 <input id="bottom-offset" type="range" min="4" max="20" value="10"></label>
            </div>
          </div>

          <div class="hint">
            如果浏览器直接打开本地文件时无法正常播放视频，改用本技能附带的本地服务器：
            <code>{serve_hint}</code>
            导出的 JSON 可直接交给执行脚本：
            <code>{execute_hint}</code>
          </div>
        </section>
      </div>
    </div>

    <div class="right">
      <section class="panel list-panel">
        <div class="toolbar">
          <span class="pill active" data-filter="all">全部</span>
          <span class="pill" data-filter="suggested">仅候选</span>
          <span class="pill" data-filter="selected">仅已选</span>
          <span class="pill" data-filter="gaps">仅静音</span>
          <span class="pill" data-filter="utterances">仅台词</span>
          <span class="stats" id="stats-line"></span>
        </div>
        <div id="segment-list" class="segment-list"></div>
      </section>
    </div>
  </div>

  <script>
    const DATA = {embedded_json};
    const storageKey = "video-skills-review:" + DATA.page_id;
    const video = document.getElementById("video");
    const overlay = document.querySelector("#subtitle-overlay .subtitle-chip");
    const listEl = document.getElementById("segment-list");
    const statsEl = document.getElementById("stats-line");
    const badgeSuggested = document.getElementById("badge-suggested");
    const badgeSelected = document.getElementById("badge-selected");
    const pills = Array.from(document.querySelectorAll(".pill"));
    let activeFilter = "all";
    let lastChangedIndex = null;

    function loadSelectionState() {{
      try {{
        const raw = localStorage.getItem(storageKey);
        if (!raw) return;
        const parsed = JSON.parse(raw);
        const selectedIds = new Set(parsed.selected_ids || []);
        for (const item of DATA.segments) {{
          item.selected = selectedIds.has(item.id);
        }}
      }} catch (error) {{
        console.warn("Failed to load selection state", error);
      }}
    }}

    function saveSelectionState() {{
      const payload = {{
        page_id: DATA.page_id,
        selected_ids: DATA.segments.filter(item => item.selected).map(item => item.id)
      }};
      localStorage.setItem(storageKey, JSON.stringify(payload));
    }}

    function formatTime(seconds) {{
      const totalMs = Math.max(0, Math.round(seconds * 1000));
      const hours = Math.floor(totalMs / 3600000);
      const minutes = Math.floor((totalMs % 3600000) / 60000);
      const secs = Math.floor((totalMs % 60000) / 1000);
      const millis = totalMs % 1000;
      return `${{hours.toString().padStart(2, "0")}}:${{minutes.toString().padStart(2, "0")}}:${{secs.toString().padStart(2, "0")}}.${{millis.toString().padStart(3, "0")}}`;
    }}

    function updateOverlay() {{
      const currentTime = video.currentTime || 0;
      const cue = DATA.subtitle_cues.find(item => currentTime >= item.start && currentTime <= item.end);
      overlay.textContent = cue ? cue.text : "";
      highlightCurrentCue(currentTime);
    }}

    function highlightCurrentCue(currentTime) {{
      for (const node of listEl.querySelectorAll(".segment")) {{
        const start = Number(node.dataset.start);
        const end = Number(node.dataset.end);
        const isCurrent = currentTime >= start && currentTime <= end;
        node.classList.toggle("current", isCurrent);
      }}
    }}

    function applySubtitleStyle() {{
      const fontSize = document.getElementById("font-size").value;
      const fontColor = document.getElementById("font-color").value;
      const bgColor = document.getElementById("bg-color").value;
      const bottomOffset = document.getElementById("bottom-offset").value;
      overlay.style.fontSize = `${{fontSize}}px`;
      overlay.style.color = fontColor;
      overlay.parentElement.style.bottom = `${{bottomOffset}}%`;
      overlay.style.background = hexToRgba(bgColor, 0.42);
    }}

    function hexToRgba(hex, alpha) {{
      const value = hex.replace("#", "");
      const expanded = value.length === 3 ? value.split("").map(ch => ch + ch).join("") : value;
      const r = parseInt(expanded.slice(0, 2), 16);
      const g = parseInt(expanded.slice(2, 4), 16);
      const b = parseInt(expanded.slice(4, 6), 16);
      return `rgba(${{r}}, ${{g}}, ${{b}}, ${{alpha}})`;
    }}

    function exportSelected() {{
      const selectedSegments = DATA.segments
        .filter(item => item.selected)
        .map(item => ({{
          id: item.id,
          kind: item.kind,
          start: item.start,
          end: item.end,
          text: item.text,
          reasons: item.reasons,
          source_ids: item.source_ids || []
        }}));

      const payload = {{
        page_id: DATA.page_id,
        source_video: DATA.source_video,
        exported_at: new Date().toISOString(),
        selected_count: selectedSegments.length,
        selected_segments: selectedSegments
      }};

      const blob = new Blob([JSON.stringify(payload, null, 2)], {{ type: "application/json" }});
      const url = URL.createObjectURL(blob);
      const anchor = document.createElement("a");
      anchor.href = url;
      anchor.download = DATA.default_export_name;
      document.body.appendChild(anchor);
      anchor.click();
      anchor.remove();
      URL.revokeObjectURL(url);
    }}

    function importSelected(file) {{
      const reader = new FileReader();
      reader.onload = () => {{
        const payload = JSON.parse(reader.result);
        const entries = Array.isArray(payload) ? payload : (payload.selected_segments || []);
        const selectedIds = new Set(entries.map(item => item.id));
        for (const segment of DATA.segments) {{
          segment.selected = selectedIds.has(segment.id);
        }}
        saveSelectionState();
        render();
      }};
      reader.readAsText(file, "utf-8");
    }}

    function selectSuggested() {{
      for (const segment of DATA.segments) {{
        if (segment.reasons && segment.reasons.length) {{
          segment.selected = true;
        }}
      }}
      saveSelectionState();
      render();
    }}

    function clearSelected() {{
      for (const segment of DATA.segments) {{
        segment.selected = false;
      }}
      saveSelectionState();
      render();
    }}

    function matchesFilter(segment) {{
      if (activeFilter === "all") return true;
      if (activeFilter === "suggested") return segment.reasons && segment.reasons.length > 0;
      if (activeFilter === "selected") return segment.selected;
      if (activeFilter === "gaps") return segment.kind === "gap";
      if (activeFilter === "utterances") return segment.kind === "utterance";
      return true;
    }}

    function toggleSelection(index, shiftKey) {{
      const visibleItems = DATA.segments.filter(matchesFilter);
      const segment = visibleItems[index];
      if (!segment) return;
      const targetValue = !segment.selected;

      if (shiftKey && lastChangedIndex !== null) {{
        const start = Math.min(lastChangedIndex, index);
        const end = Math.max(lastChangedIndex, index);
        for (let i = start; i <= end; i += 1) {{
          visibleItems[i].selected = targetValue;
        }}
      }} else {{
        segment.selected = targetValue;
      }}
      lastChangedIndex = index;
      saveSelectionState();
      render();
    }}

    function render() {{
      const visibleItems = DATA.segments.filter(matchesFilter);
      const selectedCount = DATA.segments.filter(item => item.selected).length;
      const suggestedCount = DATA.segments.filter(item => item.reasons && item.reasons.length).length;
      badgeSelected.textContent = String(selectedCount);
      badgeSuggested.textContent = String(suggestedCount);
      statsEl.textContent = `显示 ${{visibleItems.length}} / ${{DATA.segments.length}} 项`;

      listEl.innerHTML = "";
      visibleItems.forEach((segment, index) => {{
        const item = document.createElement("article");
        item.className = "segment" + (segment.selected ? " selected" : "");
        item.dataset.start = String(segment.start);
        item.dataset.end = String(segment.end);

        const tags = [];
        tags.push(`<span class="tag kind-${{segment.kind}}">${{segment.kind === "gap" ? "静音" : "台词"}}</span>`);
        for (const reason of segment.reasons || []) {{
          tags.push(`<span class="tag reason">${{reason}}</span>`);
        }}

        item.innerHTML = `
          <div class="segment-head">
            <input type="checkbox" ${{segment.selected ? "checked" : ""}} aria-label="select segment">
            <div class="segment-time">${{formatTime(segment.start)}}<br>${{formatTime(segment.end)}}</div>
            <div><strong>${{segment.label}}</strong></div>
          </div>
          <div class="segment-text">${{escapeHtml(segment.text)}}</div>
          <div class="segment-tags">${{tags.join("")}}</div>
        `;

        item.addEventListener("click", event => {{
          if (event.target.tagName.toLowerCase() === "input") {{
            toggleSelection(index, event.shiftKey);
            event.stopPropagation();
            return;
          }}
          video.currentTime = segment.start;
          video.play().catch(() => null);
        }});

        item.querySelector("input").addEventListener("click", event => {{
          event.stopPropagation();
          toggleSelection(index, event.shiftKey);
        }});

        listEl.appendChild(item);
      }});
    }}

    function escapeHtml(text) {{
      return text
        .replaceAll("&", "&amp;")
        .replaceAll("<", "&lt;")
        .replaceAll(">", "&gt;");
    }}

    document.getElementById("select-suggested").addEventListener("click", selectSuggested);
    document.getElementById("clear-selected").addEventListener("click", clearSelected);
    document.getElementById("export-json").addEventListener("click", exportSelected);
    document.getElementById("import-json").addEventListener("change", event => {{
      const [file] = event.target.files || [];
      if (file) importSelected(file);
      event.target.value = "";
    }});
    document.getElementById("font-size").addEventListener("input", applySubtitleStyle);
    document.getElementById("font-color").addEventListener("input", applySubtitleStyle);
    document.getElementById("bg-color").addEventListener("input", applySubtitleStyle);
    document.getElementById("bottom-offset").addEventListener("input", applySubtitleStyle);
    video.addEventListener("timeupdate", updateOverlay);
    video.addEventListener("seeked", updateOverlay);
    pills.forEach(pill => pill.addEventListener("click", () => {{
      activeFilter = pill.dataset.filter;
      pills.forEach(node => node.classList.toggle("active", node === pill));
      lastChangedIndex = null;
      render();
    }}));

    loadSelectionState();
    applySubtitleStyle();
    render();
    updateOverlay();
  </script>
</body>
</html>
"""


def parse_args():
    parser = argparse.ArgumentParser(
        description="Generate a self-contained local HTML review page for transcript-guided video cuts."
    )
    parser.add_argument("--video-path", type=Path, required=True, help="Source video path.")
    parser.add_argument(
        "--artifacts-dir",
        type=Path,
        required=True,
        help="Directory containing subtitles_with_time.json and cut_candidates.json.",
    )
    parser.add_argument(
        "--subtitles-path",
        type=Path,
        help="Optional subtitle JSON path. Defaults to artifacts_dir/subtitles_with_time.json.",
    )
    parser.add_argument("--output-html", type=Path, required=True, help="Output HTML file.")
    parser.add_argument("--page-title", default="视频审核页", help="HTML page title.")
    parser.add_argument(
        "--auto-selection-output",
        type=Path,
        help="Optional path for the auto-selected JSON written next to the HTML page.",
    )
    return parser.parse_args()


def load_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


def to_relative_url(video_path, output_html):
    try:
        relative = os.path.relpath(video_path.resolve(), output_html.parent.resolve())
        return Path(relative).as_posix()
    except ValueError:
        return video_path.resolve().as_uri()


def index_reasons(cut_candidates):
    reason_map = {}
    for key, reason in [
        ("filler_only_utterances", "filler"),
        ("very_short_utterances", "very_short"),
        ("duplicate_prefix_utterances", "duplicate_prefix"),
    ]:
        for item in cut_candidates.get(key, []):
            reason_map.setdefault(int(item["id"]), []).append(reason)
    return reason_map


def build_segments(subtitles, cut_candidates):
    reason_map = index_reasons(cut_candidates)
    segments = []

    for item in subtitles:
        utterance_id = int(item["id"])
        reasons = reason_map.get(utterance_id, [])
        segments.append(
            {
                "id": f"utterance-{utterance_id}",
                "kind": "utterance",
                "label": f"台词 #{utterance_id}",
                "start": float(item["start"]),
                "end": float(item["end"]),
                "text": item["text"],
                "reasons": reasons,
                "selected": bool(reasons),
                "source_ids": [utterance_id],
            }
        )

    for gap in cut_candidates.get("utterance_gaps", []):
        segments.append(
            {
                "id": f"gap-{gap['after_id']}-{gap['before_id']}",
                "kind": "gap",
                "label": f"静音 gap {gap['after_id']}->{gap['before_id']}",
                "start": float(gap["start"]),
                "end": float(gap["end"]),
                "text": f"静音 {gap['gap']:.2f}s，位于台词 {gap['after_id']} 与 {gap['before_id']} 之间",
                "reasons": ["silence_gap"],
                "selected": True,
                "source_ids": [gap["after_id"], gap["before_id"]],
            }
        )

    segments.sort(key=lambda item: (item["start"], item["end"], item["kind"] != "gap"))
    return segments


def build_auto_selection_payload(source_video, segments, output_name):
    selected = [
        {
            "id": item["id"],
            "kind": item["kind"],
            "start": item["start"],
            "end": item["end"],
            "text": item["text"],
            "reasons": item["reasons"],
            "source_ids": item.get("source_ids", []),
        }
        for item in segments
        if item["selected"]
    ]
    return {
        "source_video": str(source_video),
        "selected_count": len(selected),
        "selected_segments": selected,
        "default_export_name": output_name,
    }


def main():
    args = parse_args()
    subtitles_path = args.subtitles_path or (args.artifacts_dir / "subtitles_with_time.json")
    cut_candidates_path = args.artifacts_dir / "cut_candidates.json"

    if not subtitles_path.exists():
        raise SystemExit(f"Missing subtitles file: {subtitles_path}")
    if not cut_candidates_path.exists():
        raise SystemExit(f"Missing cut candidates file: {cut_candidates_path}")
    if not args.video_path.exists():
        raise SystemExit(f"Missing source video: {args.video_path}")

    subtitles = load_json(subtitles_path)
    cut_candidates = load_json(cut_candidates_path)
    segments = build_segments(subtitles, cut_candidates)

    args.output_html.parent.mkdir(parents=True, exist_ok=True)
    auto_selection_output = args.auto_selection_output
    if auto_selection_output is None:
        auto_selection_output = args.output_html.with_name(
            f"{args.output_html.stem}.auto-selected.json"
        )

    default_export_name = f"{args.output_html.stem}.selected.json"
    auto_payload = build_auto_selection_payload(
        args.video_path.resolve(), segments, default_export_name
    )
    auto_selection_output.write_text(
        json.dumps(auto_payload, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )

    page_payload = {
        "page_id": args.output_html.stem,
        "source_video": str(args.video_path.resolve()),
        "default_export_name": default_export_name,
        "subtitle_cues": subtitles,
        "segments": segments,
    }

    video_src = to_relative_url(args.video_path, args.output_html)
    serve_hint = (
        f"python .codex/skills/video-skills/scripts/serve_review.py --root \"{args.output_html.parent}\""
    )
    execute_hint = (
        "python .codex/skills/video-skills/scripts/execute_cut_plan.py "
        f"--video-path \"{args.video_path.resolve()}\" "
        f"--selection-json \"{default_export_name}\" "
        "--output-video \"output_cleaned.mp4\""
    )

    html = HTML_TEMPLATE.format(
        page_title=args.page_title,
        video_src=video_src,
        video_label=args.video_path.name,
        serve_hint=serve_hint,
        execute_hint=execute_hint,
        embedded_json=json.dumps(page_payload, ensure_ascii=False),
    )
    args.output_html.write_text(html, encoding="utf-8")

    print(f"Wrote review page: {args.output_html}")
    print(f"Wrote auto-selected JSON: {auto_selection_output}")
    print(f"Segments available for review: {len(segments)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
