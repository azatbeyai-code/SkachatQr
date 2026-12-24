#!/usr/bin/env python3
"""Isolated public-instance fallback probe. Never imports or changes main.py."""
import json
import sys
import urllib.error
import urllib.request

VIDEO_ID = "JFRcXhduO2I"
PIPED = [
    "https://pipedapi.kavin.rocks",
    "https://pipedapi.leptons.xyz",
    "https://pipedapi.nosebs.ru",
]
INVIDIOUS = [
    "inv.nadeko.net",
    "invidious.nerdvpn.de",
    "yt.chocolatemoo53.com",
    "invidious.tiekoetter.com",
]


def get_json(url, timeout=15):
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 SkachatQr diagnostic"})
    with urllib.request.urlopen(req, timeout=timeout) as response:
        return json.loads(response.read().decode("utf-8"))


def check_stream_url(url):
    req = urllib.request.Request(
        url, headers={"User-Agent": "Mozilla/5.0", "Range": "bytes=0-0"}
    )
    with urllib.request.urlopen(req, timeout=15) as response:
        chunk = response.read(1)
        return bool(chunk), response.status, response.headers.get("Content-Type", "")


def test_piped():
    print("\n=== PIPED PUBLIC API ===", flush=True)
    for base in PIPED:
        try:
            data = get_json(f"{base}/streams/{VIDEO_ID}")
            title = data.get("title") or "(no title)"
            videos = data.get("videoStreams") or []
            audios = data.get("audioStreams") or []
            print(f"[{base}] metadata OK title={title!r} video={len(videos)} audio={len(audios)}", flush=True)
            candidates = [s for s in videos if not s.get("videoOnly")] or videos
            if candidates:
                candidates.sort(key=lambda s: int(s.get("height") or 0), reverse=True)
                ok, status, ctype = check_stream_url(candidates[0]["url"])
                print(f"  video_stream={'OK' if ok else 'FAIL'} status={status} type={ctype}", flush=True)
            if audios:
                audios.sort(key=lambda s: int(s.get("bitrate") or 0), reverse=True)
                ok, status, ctype = check_stream_url(audios[0]["url"])
                print(f"  audio_stream={'OK' if ok else 'FAIL'} status={status} type={ctype}", flush=True)
            if candidates and audios:
                return True
        except Exception as exc:
            print(f"[{base}] FAIL {type(exc).__name__}: {str(exc)[:350]}", flush=True)
    return False


def test_invidious():
    print("\n=== INVIDIOUS yt-dlp PLUGIN ===", flush=True)
    try:
        import yt_dlp
    except Exception as exc:
        print(f"yt_dlp import failed: {exc}", flush=True)
        return False
    for instance in INVIDIOUS:
        opts = {
            "quiet": True,
            "no_warnings": True,
            "skip_download": True,
            "noplaylist": True,
            "socket_timeout": 20,
            "retries": 1,
            "extractor_args": {
                "invidious": {"preferred_instance": [instance], "max_retries": ["1"]},
            },
        }
        try:
            with yt_dlp.YoutubeDL(opts) as ydl:
                info = ydl.extract_info(f"https://www.youtube.com/watch?v={VIDEO_ID}", download=False)
            if info and (info.get("url") or info.get("formats")):
                print(f"[{instance}] SUCCESS title={info.get('title')!r} formats={len(info.get('formats') or [])}", flush=True)
                return True
            print(f"[{instance}] NO_FORMATS", flush=True)
        except Exception as exc:
            print(f"[{instance}] FAIL {type(exc).__name__}: {str(exc)[:350]}", flush=True)
    return False


if __name__ == "__main__":
    piped_ok = test_piped()
    invidious_ok = test_invidious()
    print(f"\nSUMMARY piped={'OK' if piped_ok else 'FAIL'} invidious={'OK' if invidious_ok else 'FAIL'}", flush=True)
    sys.exit(0 if piped_ok or invidious_ok else 2)
