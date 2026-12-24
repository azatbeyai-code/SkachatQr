#!/usr/bin/env python3
"""Broad cookies-free YouTube client matrix on two public videos."""
import yt_dlp

VIDEOS = [
    "https://www.youtube.com/watch?v=JFRcXhduO2I",
    "https://www.youtube.com/watch?v=jNQXAC9IVRw",
]
CLIENTS = [
    "web", "web_safari", "web_embedded", "web_music",
    "mweb", "tv", "tv_embedded", "tv_simply",
    "android", "android_vr", "ios",
]

for url in VIDEOS:
    print(f"\nVIDEO={url}", flush=True)
    for client in CLIENTS:
        opts = {
            "quiet": True, "no_warnings": True, "skip_download": True,
            "noplaylist": True, "socket_timeout": 15,
            "retries": 0, "extractor_retries": 0,
            "extractor_args": {"youtube": {"player_client": [client]}},
        }
        try:
            with yt_dlp.YoutubeDL(opts) as ydl:
                info = ydl.extract_info(url, download=False)
            formats = [f for f in (info.get("formats") or []) if f.get("url") and not f.get("has_drm")]
            print(f"[OK] {client}: {len(formats)} formats title={info.get('title')!r}", flush=True)
        except Exception as exc:
            msg = " ".join(str(exc).split())
            print(f"[FAIL] {client}: {type(exc).__name__}: {msg[:180]}", flush=True)
