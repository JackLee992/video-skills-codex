#!/usr/bin/env python3

import argparse
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

from env_utils import load_dotenv


DEFAULT_RESOURCE_ID = "volc.bigasr.auc_turbo"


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
        features["subtitles_filter"] = " subtitles " in combined or "\n... subtitles" in combined
        features["ass_filter"] = " ass " in combined or "\n... ass " in combined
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

    env_checks = []
    for name, required in [
        ("VOLCENGINE_APP_ID", True),
        ("VOLCENGINE_ACCESS_TOKEN", True),
        ("VOLCENGINE_RESOURCE_ID", False),
    ]:
        value = os.environ.get(name, "")
        preview = ""
        if value:
            if len(value) <= 8:
                preview = value
            else:
                preview = f"{value[:4]}...{value[-4:]}"
        env_checks.append(
            {
                "name": name,
                "required": required,
                "configured": bool(value) or (name == "VOLCENGINE_RESOURCE_ID"),
                "value_preview": preview or (DEFAULT_RESOURCE_ID if name == "VOLCENGINE_RESOURCE_ID" else ""),
            }
        )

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
        "environment": env_checks,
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
    for item in env_checks:
        if item["required"] and not item["configured"]:
            report["ok"] = False
    if ffmpeg_path and not ffmpeg_features["subtitles_filter"]:
        report["ok"] = False
    if hotwords_path and not hotwords["exists"]:
        report["ok"] = False

    return report


def print_human_report(report):
    print("Video skill environment report")
    print("")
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
        state = "OK" if dotenv.get("exists") else "MISSING"
        print(f"[{state}] dotenv: {dotenv['path']}")
        if dotenv.get("loaded_keys"):
            print(f"  loaded: {', '.join(dotenv['loaded_keys'])}")
    for item in report["environment"]:
        state = "OK" if item["configured"] else "MISSING"
        print(f"[{state}] env: {item['name']}")
        if item["value_preview"]:
            print(f"  value: {item['value_preview']}")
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
