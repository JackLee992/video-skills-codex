#!/usr/bin/env python3

import argparse
import os
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path


def parse_args():
    parser = argparse.ArgumentParser(
        description="Serve a local review folder so the HTML page and video assets load over HTTP."
    )
    parser.add_argument("--root", type=Path, required=True, help="Folder to serve.")
    parser.add_argument("--host", default="127.0.0.1", help="Bind host.")
    parser.add_argument("--port", type=int, default=8765, help="Bind port.")
    return parser.parse_args()


def main():
    args = parse_args()
    root = args.root.resolve()
    if not root.exists():
        raise SystemExit(f"Serve root does not exist: {root}")
    if not root.is_dir():
        raise SystemExit(f"Serve root is not a directory: {root}")

    handler = partial(SimpleHTTPRequestHandler, directory=os.fspath(root))
    server = ThreadingHTTPServer((args.host, args.port), handler)
    print(f"Serving review folder: {root}")
    print(f"Open: http://{args.host}:{args.port}/")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("")
        print("Server stopped.")
    finally:
        server.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
