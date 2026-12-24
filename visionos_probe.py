#!/usr/bin/env python3
"""Isolated cookies-free VISIONOS extraction and real-download test."""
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

def main():
    print(f"yt_dlp_version={__version__}")
    print("cookies=DISABLED proxy=DISABLED")
    try:
        r = requests.get("https://www.youtube.com/sw.js_data", timeout=20)
        body = r.text.lstrip()
        if body.startswith(")]}'"):
            body = body[4:]
        print(f"sw.js_data_http={r.status_code} bytes={len(r.content)} visitorData_field={('visitorData' in body or 'VISITOR_DATA' in body)}")
    except Exception as e:
        print(f"sw.js_data_FAIL={type(e).__name__}: {str(e)[:160]}")
    download_ok = False
    for url in URLS:
        video_id = url.rsplit("v=", 1)[-1]
        print(f"\nVIDEO={video_id}", flush=True)
        for client in ("visionos", None):
            label = client or "yt-dlp-default"
            print(f"[{label}] extracting...", flush=True)
            opts = {"quiet": True, "no_warnings": True, "noplaylist": True, "socket_timeout": 25, "retries": 1}
            if client:
                opts["extractor_args"] = {"youtube": {"player_client": [client]}}
            try:
                with yt_dlp.YoutubeDL(opts) as ydl:
                    info = ydl.extract_info(url, download=False)
                formats = [x for x in info.get("formats", []) if x.get("url") and not x.get("has_drm")]
                video = [x for x in formats if x.get("vcodec") not in (None, "none")]
                audio = [x for x in formats if x.get("acodec") not in (None, "none")]
                print(f"EXTRACT=OK formats={len(formats)} video={len(video)} audio={len(audio)} title={info.get('title','')[:70]!r}")
                if formats and not download_ok:
                    with tempfile.TemporaryDirectory(prefix="visionos-test-") as td:
                        dopt = {"quiet": True, "no_warnings": True, "noplaylist": True, "outtmpl": str(Path(td) / "%(id)s.%(ext)s"), "format": "worst", "max_filesize": 15*1024*1024, "socket_timeout": 30, "retries": 1}
                        if client:
                            dopt["extractor_args"] = {"youtube": {"player_client": [client]}}
                        try:
                            with yt_dlp.YoutubeDL(dopt) as ydl:
                                ydl.download([url])
                            files = [p for p in Path(td).glob("*") if p.is_file()]
                            size = sum(p.stat().st_size for p in files)
                            download_ok = bool(files and size > 0)
                            print(f"REAL_DOWNLOAD={'OK' if download_ok else 'NO_FILE'} bytes={size}")
                        except Exception as e:
                            print(f"REAL_DOWNLOAD=FAIL {type(e).__name__}: {' '.join(str(e).split())[:200]}")
                if download_ok:
                    break
            except Exception as e:
                print(f"EXTRACT=FAIL {type(e).__name__}: {' '.join(str(e).split())[:220]}")
    print(f"\nSUMMARY real_download={download_ok}")
    return 0 if download_ok else 2

if __name__ == "__main__":
    sys.exit(main())
