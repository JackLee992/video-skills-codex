#!/usr/bin/env python3

import os
from pathlib import Path


def load_dotenv(dotenv_path=None):
    if dotenv_path is None:
        dotenv_path = Path(__file__).resolve().parents[1] / ".env"
    else:
        dotenv_path = Path(dotenv_path)

    loaded = {}
    if not dotenv_path.exists():
        return loaded

    for raw_line in dotenv_path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip().strip("'\"")
        if key and key not in os.environ:
            os.environ[key] = value
            loaded[key] = value
    return loaded
