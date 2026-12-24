#!/usr/bin/env python3
"""Isolated cookies-free VISIONOS/visitorData test. Never imports the bot."""
import json
import os
import re
import sys
import tempfile
from pathlib import Path

import requests
import yt_dlp
from yt_dlp.version import __version__

URLS = [
    "https://www.youtube.com/watch?v=JFRcXhduO2I",
    "https://www.youtube.com/watch?v=dQw4w9WgXcQ",
]

def probe_sw_js_data():
    print("[sw.js_data] requesting anonymous visitor session...", flush=True)
    try:
        r = requests.get(
            "https://www.youtube.com/sw.js_data",
            headers={"User-Agent": "Mozilla/5.0 (Macintosh; Apple Vision Pro) AppleWebKit/605.1.15 Version/26.0 Safari/605.1.15"},
            timeout=20,
        )
        print(f"  HTTP={r.status_code} bytes={len(r.content)}")
        # The response is Google's XSSI-prefixed JSON; only report whether visitorData-like data exists.
        body = r.text.lstrip()
        body = re.sub(r"^\\)\\]}'?\\s*", "", body)
        found = bool(re.search(r"visitorData|VISITOR_DATA|visitor_data", body, re.I))
        print(f"  visitor_data_field={'FOUND' if found else 'NOT_FOUND'}")
        return r.status_code, found
    except Exception as e:
        print(f"  REQUEST_FAIL={type(e).__name__}: {str(e)[:220]}")
        return None, False

def extract(url, client):
    opts = {
        "quiet": True, "no_warnings": True, "noplaylist": True,
        "skip_download": True, "socket_timeout": 25,
        "retries": 1, "extractor_retries": 1,
    }
    if client:
        opts["extractor_args"] = {"youtube": {"player_client": [client]}}
    with yt_dlp.YoutubeDL(opts) as ydl:
        return ydl.extract_info(url, download=False)

def main():
    print(f"yt_dlp_version={__version__}")
    print("cookies=DISABLED")
    print("proxy=DISABLED")
    sw_status, sw_visitor = probe_sw_js_data()
    any_ok = False
    download_ok = False
    for url in URLS:
        video_id = url.rsplit("v=", 1)[-1]
        print(f"\\nVIDEO={video_id}", flush=True)
        for client in ("visionos", None):
            label = client or "yt-dlp-default"
            print(f"[{label}] extracting...", flush=True)
            try:
                info = extract(url, client)
                formats = [f for f in (info.get("formats") or []) if f.get("url") and not f.get("has_drm")]
                video = [f for f in formats if f.get("vcodec") not in (None, "none")]
                audio = [f for f in formats if f.get("acodec") not in (None, "none")]
                print(f"  EXTRACT=OK title={info.get('title','')[:80]!r} formats={len(formats)} video={len(video)} audio={len(audio)}")
                any_ok = any_ok or bool(formats)
                if formats and not download_ok:
                    with tempfile.TemporaryDirectory(prefix="visionos-ytdlp-") as td:
                        opts = {
                            "quiet": True, "no_warnings": True, "noplaylist": True,
                            "outtmpl": str(Path(td) / "%(id)s.%(ext)s"),
                            "format": "best[height<=360]/worst",
                            "max_filesize": 15 * 1024 * 1024,
                            "socket_timeout": 30, "retries": 1, "fragment_retries": 1,
                        }
                        if client:
                            opts["extractor_args"] = {"youtube": {"player_client": [client]}}
                        try:
                            with yt_dlp.YoutubeDL(opts) as ydl:
                                ydl.download([url])
                            files = list(Path(td).glob("*"))
                            total = sum(p.stat().st_size for p in files if p.is_file())
                            download_ok = bool(files and total > 0)
                            print(f"  REAL_DOWNLOAD={'OK' if download_ok else 'NO_FILE'} bytes={total}")
                        except Exception as de:
                            print(f"  REAL_DOWNLOAD=FAIL {type(de).__name__}: {' '.join(str(de).split())[:240]}")
                if download_ok:
                    break
            except Exception as e:
                print(f"  EXTRACT=FAIL {type(e).__name__}: {' '.join(str(e).split())[:260]}")
    print("\\nSUMMARY")
    print(f"sw_js_data_http={sw_status} visitor_data_field={sw_visitor}")
    print(f"format_extraction={any_ok} real_download={download_ok}")
    return 0 if download_ok else 2

if __name__ == "__main__":
    sys.exit(main())
