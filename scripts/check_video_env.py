#!/usr/bin/env python3

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

from env_utils import load_dotenv
from transcription_backends import get_backend_statuses


def resolve_python_path():
    if sys.executable:
        return sys.executable
    return shutil.which("python") or shutil.which("py")


def resolve_tool_path(command_name):
    direct = shutil.which(command_name)
    if direct:
        return direct

    if os.name == "nt":
        local_appdata = os.environ.get("LOCALAPPDATA", "")
        if local_appdata:
            winget_link = Path(local_appdata) / "Microsoft" / "WinGet" / "Links" / f"{command_name}.exe"
            if winget_link.exists():
                return str(winget_link)
    return None


def probe_version(command, version_args):
    try:
        completed = subprocess.run(
            [command, *version_args],
            capture_output=True,
            text=True,
            timeout=5,
            check=False,
        )
    except (FileNotFoundError, subprocess.TimeoutExpired, OSError):
        return ""

    output = (completed.stdout or completed.stderr).strip()
    if not output:
        return ""
    return output.splitlines()[0]


def probe_ffmpeg_features(ffmpeg_path):
    features = {
        "subtitles_filter": False,
        "ass_filter": False,
        "libass_enabled": False,
    }
    if not ffmpeg_path:
        return features

    try:
        filters = subprocess.run(
            [ffmpeg_path, "-hide_banner", "-filters"],
            capture_output=True,
            text=True,
            timeout=10,
            check=False,
        )
        combined = f"{filters.stdout}\n{filters.stderr}".lower()
        features["subtitles_filter"] = bool(
            re.search(r"^\s*\S+\s+subtitles\s+\S+", combined, re.MULTILINE)
        )
        features["ass_filter"] = bool(
            re.search(r"^\s*\S+\s+ass\s+\S+", combined, re.MULTILINE)
        )
    except (FileNotFoundError, subprocess.TimeoutExpired, OSError):
        pass

    try:
        buildconf = subprocess.run(
            [ffmpeg_path, "-buildconf"],
            capture_output=True,
            text=True,
            timeout=10,
            check=False,
        )
        combined = f"{buildconf.stdout}\n{buildconf.stderr}".lower()
        features["libass_enabled"] = "libass" in combined
    except (FileNotFoundError, subprocess.TimeoutExpired, OSError):
        pass

    return features


def probe_platform():
    machine = ""
    chip = ""
    if shutil.which("uname"):
        try:
            completed = subprocess.run(
                ["uname", "-m"],
                capture_output=True,
                text=True,
                timeout=5,
                check=False,
            )
            machine = (completed.stdout or "").strip()
        except (FileNotFoundError, subprocess.TimeoutExpired, OSError):
            pass

    if sys.platform == "darwin":
        try:
            completed = subprocess.run(
                ["sysctl", "-n", "machdep.cpu.brand_string"],
                capture_output=True,
                text=True,
                timeout=5,
                check=False,
            )
            chip = (completed.stdout or "").strip()
        except (FileNotFoundError, subprocess.TimeoutExpired, OSError):
            pass

    is_apple_silicon = sys.platform == "darwin" and machine == "arm64"
    chip_name = chip or machine
    is_m_series = is_apple_silicon and bool(re.search(r"\bM\d\b", chip_name, re.IGNORECASE))
    return {
        "platform": sys.platform,
        "machine": machine,
        "chip": chip,
        "is_apple_silicon": is_apple_silicon,
        "is_m_series": is_m_series,
    }


def build_acceleration_recommendation(platform_info, transcription_backends):
    whisperkit = next((item for item in transcription_backends if item["name"] == "whisperkit"), None)
    recommendation = {
        "recommended": False,
        "backend": "",
        "reason": "",
        "next_steps": [],
    }
    if not platform_info["is_m_series"]:
        recommendation["reason"] = "Current device is not detected as Apple M-series, so the WhisperKit fast path is not the primary recommendation."
        return recommendation

    recommendation["backend"] = "whisperkit"
    if whisperkit and whisperkit.get("ready"):
        recommendation["recommended"] = True
        recommendation["reason"] = "Apple M-series chip detected and WhisperKit is ready. This machine can use the skill's local fast path for efficient transcription."
        recommendation["next_steps"] = [
            "Use auto mode or set --transcription-backend whisperkit.",
            "Use --whisperkit-profile fast for the default base model.",
            "Use --whisperkit-profile quality for a slower but stronger second pass.",
        ]
        return recommendation

    recommendation["reason"] = "Apple M-series chip detected, but WhisperKit is not fully configured yet."
    recommendation["next_steps"] = [
        "Install whisperkit-cli.",
        "Either set WHISPERKIT_TOKENIZER_PATH and WHISPERKIT_FAST_MODEL_PATH, or place models under models/whisperkit/ and models/whisperkit-tokenizers.",
        "Optionally set WHISPERKIT_QUALITY_MODEL_PATH for the stronger quality profile.",
    ]
    return recommendation


def build_report(hotwords_path):
    dotenv_path = Path(__file__).resolve().parents[1] / ".env"
    loaded_env = load_dotenv(dotenv_path)
    python_path = resolve_python_path()
    ffmpeg_path = resolve_tool_path("ffmpeg")
    ffprobe_path = resolve_tool_path("ffprobe")
    ffmpeg_features = probe_ffmpeg_features(ffmpeg_path)
    tools = [
        {
            "name": "python",
            "required": True,
            "path": python_path,
            "version": probe_version(python_path, ["--version"]) if python_path else "",
        },
        {
            "name": "ffmpeg",
            "required": True,
            "path": ffmpeg_path,
            "version": probe_version(ffmpeg_path, ["-version"]) if ffmpeg_path else "",
            "features": ffmpeg_features,
        },
        {
            "name": "ffprobe",
            "required": True,
            "path": ffprobe_path,
            "version": probe_version(ffprobe_path, ["-version"]) if ffprobe_path else "",
        },
        {
            "name": "node",
            "required": False,
            "path": shutil.which("node"),
            "version": probe_version("node", ["--version"]),
        },
    ]

    platform_info = probe_platform()
    transcription_backends = get_backend_statuses()
    acceleration = build_acceleration_recommendation(platform_info, transcription_backends)

    hotwords = {
        "path": str(hotwords_path) if hotwords_path else "",
        "exists": False,
        "term_count": 0,
    }
    if hotwords_path:
        hotwords["exists"] = hotwords_path.exists()
        if hotwords_path.exists():
            terms = [
                line.strip()
                for line in hotwords_path.read_text(encoding="utf-8").splitlines()
                if line.strip()
            ]
            hotwords["term_count"] = len(terms)

    report = {
        "ok": True,
        "tools": tools,
        "transcription_backends": transcription_backends,
        "auto_selected_backend": next(
            (item["name"] for item in transcription_backends if item["ready"]),
            "",
        ),
        "platform": platform_info,
        "acceleration_recommendation": acceleration,
        "hotwords": hotwords,
        "dotenv": {
            "path": str(dotenv_path),
            "exists": dotenv_path.exists(),
            "loaded_keys": sorted(loaded_env.keys()),
        },
    }

    for tool in tools:
        if tool["required"] and not tool["path"]:
            report["ok"] = False
    if ffmpeg_path and not ffmpeg_features["subtitles_filter"]:
        report["ok"] = False
    if not any(item["ready"] for item in transcription_backends):
        report["ok"] = False
    if hotwords_path and not hotwords["exists"]:
        report["ok"] = False

    return report


def print_human_report(report):
    print("Video skill environment report")
    print("")
    platform = report.get("platform", {})
    if platform:
        print("[INFO] platform")
        if platform.get("platform"):
            print(f"  os: {platform['platform']}")
        if platform.get("machine"):
            print(f"  machine: {platform['machine']}")
        if platform.get("chip"):
            print(f"  chip: {platform['chip']}")
        print(
            "  apple_m_series: "
            + ("yes" if platform.get("is_m_series") else "no")
        )
    for tool in report["tools"]:
        state = "OK" if tool["path"] else "MISSING"
        print(f"[{state}] tool: {tool['name']}")
        if tool["path"]:
            print(f"  path: {tool['path']}")
        if tool["version"]:
            print(f"  version: {tool['version']}")
        if tool["name"] == "ffmpeg" and tool.get("features"):
            print(
                "  subtitle_filter: "
                + ("yes" if tool["features"]["subtitles_filter"] else "no")
            )
            print(
                "  libass: "
                + ("yes" if tool["features"]["libass_enabled"] else "unknown/no")
            )
    dotenv = report.get("dotenv", {})
    if dotenv.get("path"):
        state = "OK" if dotenv.get("exists") else "INFO"
        label = "dotenv override" if dotenv.get("exists") else "dotenv override (optional)"
        print(f"[{state}] {label}: {dotenv['path']}")
        if dotenv.get("loaded_keys"):
            print(f"  loaded: {', '.join(dotenv['loaded_keys'])}")
    print("")
    for item in report.get("transcription_backends", []):
        state = "OK" if item["ready"] else "MISSING"
        print(f"[{state}] backend: {item['name']} ({item['kind']})")
        for key, value in item.get("details", {}).items():
            if value not in ("", None, []):
                print(f"  {key}: {value}")
        for reason in item.get("reasons", []):
            print(f"  note: {reason}")
    if report.get("auto_selected_backend"):
        print(f"Auto backend: {report['auto_selected_backend']}")
    recommendation = report.get("acceleration_recommendation", {})
    if recommendation:
        state = "OK" if recommendation.get("recommended") else "INFO"
        print(f"[{state}] apple-silicon recommendation")
        if recommendation.get("backend"):
            print(f"  backend: {recommendation['backend']}")
        if recommendation.get("reason"):
            print(f"  reason: {recommendation['reason']}")
        for step in recommendation.get("next_steps", []):
            print(f"  next: {step}")
    if report["hotwords"]["path"]:
        state = "OK" if report["hotwords"]["exists"] else "MISSING"
        print(f"[{state}] hotwords: {report['hotwords']['path']}")
        if report["hotwords"]["exists"]:
            print(f"  terms: {report['hotwords']['term_count']}")


def parse_args():
    parser = argparse.ArgumentParser(
        description="Check the local environment used by the video-skills Codex skill."
    )
    parser.add_argument(
        "--hotwords",
        type=Path,
        help="Optional dictionary file to verify for later review use.",
    )
    parser.add_argument(
        "--json",
        action="store_true",
        help="Print the report as JSON.",
    )
    return parser.parse_args()


def main():
    args = parse_args()
    report = build_report(args.hotwords)
    if args.json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
    else:
        print_human_report(report)
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
