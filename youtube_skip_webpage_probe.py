#!/usr/bin/env python3
"""Test yt-dlp's documented webpage-skip path against blocked anonymous YouTube."""
import yt_dlp

VIDEOS = [
    "https://www.youtube.com/watch?v=JFRcXhduO2I",
    "https://www.youtube.com/watch?v=jNQXAC9IVRw",
]
PROFILES = [
    ("tv", ["tv"]),
    ("web_safari", ["web_safari"]),
    ("mweb", ["mweb"]),
    ("android_vr", ["android_vr"]),
    ("default", None),
]

for url in VIDEOS:
    print(f"\nVIDEO={url}", flush=True)
    for name, clients in PROFILES:
        args = {"player_skip": ["webpage"]}
        if clients:
            args["player_client"] = clients
        opts = {
            "quiet": True, "no_warnings": True, "skip_download": True,
            "noplaylist": True, "socket_timeout": 15,
            "retries": 0, "extractor_retries": 0,
            "extractor_args": {"youtube": args},
        }
        try:
            with yt_dlp.YoutubeDL(opts) as ydl:
                info = ydl.extract_info(url, download=False)
            formats = [f for f in (info.get("formats") or []) if f.get("url") and not f.get("has_drm")]
            print(f"[OK] {name}+skip-webpage: {len(formats)} formats title={info.get('title')!r}", flush=True)
        except Exception as exc:
            msg = " ".join(str(exc).split())
            print(f"[FAIL] {name}+skip-webpage: {type(exc).__name__}: {msg[:180]}", flush=True)
