#!/usr/bin/env python3

import argparse
import base64
import json
import os
import urllib.error
import urllib.request
import uuid
from pathlib import Path

from env_utils import load_dotenv


DEFAULT_ENDPOINT = "https://openspeech.bytedance.com/api/v3/auc/bigmodel/recognize/flash"
DEFAULT_RESOURCE_ID = "volc.bigasr.auc_turbo"


def read_json_bytes(payload):
    return json.dumps(payload, ensure_ascii=False).encode("utf-8")


def load_audio_payload(audio_path, audio_url):
    if audio_url:
        return {"url": audio_url}, None

    size_bytes = audio_path.stat().st_size
    encoded = base64.b64encode(audio_path.read_bytes()).decode("ascii")
    return {"data": encoded}, size_bytes


def apply_optional_flag(target, field_name, value):
    if value is not None:
        target[field_name] = value


def parse_args():
    parser = argparse.ArgumentParser(
        description="Transcribe local audio or a remote audio URL with Volcengine/Doubao Speech."
    )
    source_group = parser.add_mutually_exclusive_group(required=True)
    source_group.add_argument("--audio-path", type=Path, help="Local audio path.")
    source_group.add_argument("--audio-url", help="Remote audio URL.")

    parser.add_argument("--output", type=Path, required=True, help="Output JSON file.")
    parser.add_argument(
        "--metadata-output",
        type=Path,
        help="Optional sidecar metadata JSON path. Defaults to <output>.meta.json.",
    )
    parser.add_argument("--appid", default=os.environ.get("VOLCENGINE_APP_ID", ""))
    parser.add_argument(
        "--access-token",
        default=os.environ.get("VOLCENGINE_ACCESS_TOKEN", ""),
    )
    parser.add_argument(
        "--resource-id",
        default=os.environ.get("VOLCENGINE_RESOURCE_ID", DEFAULT_RESOURCE_ID),
    )
    parser.add_argument("--uid", help="Optional UID in the request body. Defaults to app id.")
    parser.add_argument("--model-name", default="bigmodel")
    parser.add_argument("--endpoint", default=DEFAULT_ENDPOINT)
    parser.add_argument("--timeout", type=int, default=300)

    parser.add_argument("--enable-itn", dest="enable_itn", action="store_true")
    parser.add_argument("--disable-itn", dest="enable_itn", action="store_false")
    parser.add_argument("--enable-punc", dest="enable_punc", action="store_true")
    parser.add_argument("--disable-punc", dest="enable_punc", action="store_false")
    parser.add_argument("--enable-ddc", dest="enable_ddc", action="store_true")
    parser.add_argument("--disable-ddc", dest="enable_ddc", action="store_false")
    parser.add_argument(
        "--enable-speaker-info",
        dest="enable_speaker_info",
        action="store_true",
    )
    parser.add_argument(
        "--disable-speaker-info",
        dest="enable_speaker_info",
        action="store_false",
    )
    parser.set_defaults(
        enable_itn=None,
        enable_punc=None,
        enable_ddc=None,
        enable_speaker_info=None,
    )

    return parser.parse_args()


def build_request_body(args):
    audio_payload, size_bytes = load_audio_payload(args.audio_path, args.audio_url)

    request_body = {
        "user": {"uid": args.uid or args.appid},
        "audio": audio_payload,
        "request": {"model_name": args.model_name},
    }
    apply_optional_flag(request_body["request"], "enable_itn", args.enable_itn)
    apply_optional_flag(request_body["request"], "enable_punc", args.enable_punc)
    apply_optional_flag(request_body["request"], "enable_ddc", args.enable_ddc)
    apply_optional_flag(
        request_body["request"],
        "enable_speaker_info",
        args.enable_speaker_info,
    )
    return request_body, size_bytes


def ensure_args(args):
    if not args.appid:
        raise SystemExit("Missing app id. Set VOLCENGINE_APP_ID or pass --appid.")
    if not args.access_token:
        raise SystemExit(
            "Missing access token. Set VOLCENGINE_ACCESS_TOKEN or pass --access-token."
        )
    if args.audio_path and not args.audio_path.exists():
        raise SystemExit(f"Audio file not found: {args.audio_path}")
    if args.audio_path and not args.audio_path.is_file():
        raise SystemExit(f"Audio path is not a file: {args.audio_path}")


def send_request(args, request_body, request_id):
    headers = {
        "Content-Type": "application/json",
        "X-Api-App-Key": args.appid,
        "X-Api-Access-Key": args.access_token,
        "X-Api-Resource-Id": args.resource_id,
        "X-Api-Request-Id": request_id,
        "X-Api-Sequence": "-1",
    }
    request = urllib.request.Request(
        args.endpoint,
        data=read_json_bytes(request_body),
        headers=headers,
        method="POST",
    )

    try:
        with urllib.request.urlopen(request, timeout=args.timeout) as response:
            body_bytes = response.read()
            response_headers = dict(response.headers.items())
    except urllib.error.HTTPError as exc:
        error_body = exc.read().decode("utf-8", errors="replace")
        raise SystemExit(
            f"Volcengine request failed with HTTP {exc.code}: {error_body}"
        ) from exc
    except urllib.error.URLError as exc:
        raise SystemExit(f"Volcengine request failed: {exc}") from exc

    try:
        response_json = json.loads(body_bytes.decode("utf-8"))
    except json.JSONDecodeError as exc:
        raise SystemExit(f"Failed to parse JSON response: {exc}") from exc

    return response_json, response_headers


def summarize_response(response_json):
    result = response_json.get("result", {})
    utterances = result.get("utterances", [])
    duration = response_json.get("audio_info", {}).get("duration")
    text = result.get("text", "")
    preview = text[:120] + ("..." if len(text) > 120 else "")
    return {
        "utterance_count": len(utterances),
        "duration_ms": duration,
        "preview": preview,
    }


def write_outputs(args, response_json, response_headers, request_body, request_id, source_size):
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(
        json.dumps(response_json, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )

    metadata_output = args.metadata_output
    if metadata_output is None:
        metadata_output = args.output.with_name(f"{args.output.stem}.meta.json")

    metadata = {
        "endpoint": args.endpoint,
        "request_id": request_id,
        "request_headers": {
            "X-Api-App-Key": args.appid,
            "X-Api-Resource-Id": args.resource_id,
        },
        "request_body_summary": {
            "user": request_body["user"],
            "audio_source": "url" if "url" in request_body["audio"] else "data",
            "source_size_bytes": source_size,
            "request": request_body["request"],
        },
        "response_headers": {
            key: value
            for key, value in response_headers.items()
            if key.lower().startswith("x-api") or key.lower() == "x-tt-logid"
        },
    }
    metadata_output.write_text(
        json.dumps(metadata, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    return metadata_output


def main():
    load_dotenv()
    args = parse_args()
    ensure_args(args)
    request_body, source_size = build_request_body(args)
    request_id = str(uuid.uuid4())
    response_json, response_headers = send_request(args, request_body, request_id)
    metadata_output = write_outputs(
        args, response_json, response_headers, request_body, request_id, source_size
    )

    summary = summarize_response(response_json)
    print(f"Wrote transcript JSON: {args.output}")
    print(f"Wrote metadata JSON: {metadata_output}")
    print(f"Utterances: {summary['utterance_count']}")
    if summary["duration_ms"] is not None:
        print(f"Duration (ms): {summary['duration_ms']}")
    if summary["preview"]:
        print(f"Preview: {summary['preview']}")
    status_code = response_headers.get("X-Api-Status-Code") or response_headers.get("x-api-status-code")
    status_message = response_headers.get("X-Api-Message") or response_headers.get("x-api-message")
    if status_code:
        print(f"API status: {status_code}")
    if status_message:
        print(f"API message: {status_message}")
    log_id = response_headers.get("X-Tt-Logid") or response_headers.get("x-tt-logid")
    if log_id:
        print(f"Log ID: {log_id}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
