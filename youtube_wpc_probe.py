#!/usr/bin/env python3
"""Isolated test of the browser-based yt-dlp WebPoClient PO token provider."""
import sys
import urllib.request
import yt_dlp

URL = sys.argv[1] if len(sys.argv) > 1 else "https://www.youtube.com/watch?v=JFRcXhduO2I"
opts = {
    "quiet": False,
    "no_warnings": False,
    "skip_download": True,
    "noplaylist": True,
    "extractor_args": {"youtube": {"player_client": ["mweb"]}},
    "format": "best[height<=360]/best",
    "socket_timeout": 20,
    "retries": 1,
}
print("cookies=DISABLED", flush=True)
print("provider=yt-dlp-getpot-wpc; client=mweb", flush=True)
try:
    with yt_dlp.YoutubeDL(opts) as ydl:
        info = ydl.extract_info(URL, download=False)
    formats = info.get("formats") or []
    usable = [f for f in formats if f.get("url") and f.get("vcodec") != "none"]
    print(f"TITLE={info.get('title')!r}", flush=True)
    print(f"FORMATS={len(formats)} VIDEO_FORMATS={len(usable)}", flush=True)
    if not usable:
        raise RuntimeError("No video stream formats returned")
    chosen = sorted(usable, key=lambda f: (f.get("height") or 0, f.get("tbr") or 0), reverse=True)[0]
    req = urllib.request.Request(chosen["url"], headers={"User-Agent": "Mozilla/5.0", "Range": "bytes=0-1023"})
    with urllib.request.urlopen(req, timeout=20) as response:
        data = response.read(1024)
        print(f"STREAM_HTTP={response.status} BYTES={len(data)} TYPE={response.headers.get('Content-Type')}", flush=True)
        if not data:
            raise RuntimeError("Stream returned no bytes")
    print("SUMMARY=WPC_TOKEN_AND_STREAM_OK", flush=True)
except Exception as exc:
    print(f"SUMMARY=FAIL {type(exc).__name__}: {str(exc)[:500]}", flush=True)
    raise
