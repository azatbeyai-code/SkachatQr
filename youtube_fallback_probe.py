#!/usr/bin/env python3
"""Isolated public-instance fallback probe. Never imports or changes main.py."""
import concurrent.futures
import json
import sys
import urllib.request

VIDEO_ID = "JFRcXhduO2I"
PIPED = [
    "https://pipedapi.kavin.rocks", "https://pipedapi.leptons.xyz",
    "https://pipedapi.nosebs.ru", "https://pipedapi-libre.kavin.rocks",
    "https://piped-api.privacy.com.de", "https://pipedapi.adminforge.de",
    "https://api.piped.yt", "https://pipedapi.drgns.space",
    "https://pipedapi.owo.si", "https://pipedapi.ducks.party",
    "https://piped-api.codespace.cz", "https://pipedapi.reallyaweso.me",
    "https://api.piped.private.coffee", "https://pipedapi.darkness.services",
    "https://pipedapi.orangenet.cc",
]


def get_json(url, timeout=7):
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 SkachatQr diagnostic"})
    with urllib.request.urlopen(req, timeout=timeout) as response:
        return json.loads(response.read().decode("utf-8"))


def check_stream(url):
    req = urllib.request.Request(url, headers={
        "User-Agent": "Mozilla/5.0", "Range": "bytes=0-0"
    })
    with urllib.request.urlopen(req, timeout=7) as response:
        return bool(response.read(1)), response.status, response.headers.get("Content-Type", "")


def test_piped_one(base):
    try:
        data = get_json(f"{base}/streams/{VIDEO_ID}")
        videos = data.get("videoStreams") or []
        audios = data.get("audioStreams") or []
        video = sorted(videos, key=lambda s: int(s.get("height") or 0), reverse=True)
        audio = sorted(audios, key=lambda s: int(s.get("bitrate") or 0), reverse=True)
        if not video or not audio:
            return base, False, "metadata without both video/audio streams"
        vok, vs, _ = check_stream(video[0]["url"])
        aok, aus, _ = check_stream(audio[0]["url"])
        return base, bool(vok and aok), f"title={data.get('title')!r} video={vs}/{vok} audio={aus}/{aok}"
    except Exception as exc:
        return base, False, f"{type(exc).__name__}: {str(exc)[:180]}"


def test_piped():
    print("\n=== PIPED PUBLIC INSTANCES (15) ===", flush=True)
    with concurrent.futures.ThreadPoolExecutor(max_workers=10) as pool:
        results = list(pool.map(test_piped_one, PIPED))
    for base, ok, detail in results:
        print(f"[{'OK' if ok else 'FAIL'}] {base} {detail}", flush=True)
    return next((base for base, ok, _ in results if ok), None)


def discover_invidious():
    raw = get_json("https://api.invidious.io/instances.json?sort_by=health", timeout=10)
    domains = []
    for item in raw:
        try:
            domain, meta = item[0], item[1]
            if meta.get("api") and meta.get("type") == "https":
                domains.append("https://" + domain.rstrip("/"))
        except (TypeError, IndexError, AttributeError):
            continue
    return domains[:35]


def test_invidious_one(base):
    try:
        data = get_json(f"{base}/api/v1/videos/{VIDEO_ID}")
        streams = data.get("formatStreams") or data.get("adaptiveFormats") or []
        videos = [s for s in streams if "video" in (s.get("type") or "")]
        audios = [s for s in streams if "audio" in (s.get("type") or "")]
        if not videos and not audios:
            videos = [s for s in streams if s.get("quality")]
            audios = [s for s in streams if s.get("container") in ("m4a", "webm")]
        if not videos or not audios:
            return base, False, f"metadata without both streams ({len(streams)} formats)"
        vok, vs, _ = check_stream(videos[0]["url"])
        aok, aus, _ = check_stream(audios[0]["url"])
        return base, bool(vok and aok), f"title={data.get('title')!r} video={vs}/{vok} audio={aus}/{aok}"
    except Exception as exc:
        return base, False, f"{type(exc).__name__}: {str(exc)[:180]}"


def test_invidious():
    print("\n=== DYNAMIC INVIDIOUS INSTANCES ===", flush=True)
    try:
        domains = discover_invidious()
        print(f"Discovered {len(domains)} API instances", flush=True)
    except Exception as exc:
        print(f"Instance discovery failed: {type(exc).__name__}: {str(exc)[:200]}", flush=True)
        domains = [
            "https://inv.nadeko.net", "https://invidious.nerdvpn.de",
            "https://yt.chocolatemoo53.com", "https://invidious.tiekoetter.com",
        ]
    with concurrent.futures.ThreadPoolExecutor(max_workers=12) as pool:
        results = list(pool.map(test_invidious_one, domains))
    for base, ok, detail in results:
        print(f"[{'OK' if ok else 'FAIL'}] {base} {detail}", flush=True)
    return next((base for base, ok, _ in results if ok), None)


if __name__ == "__main__":
    piped = test_piped()
    invidious = test_invidious()
    print(f"\nSUMMARY piped={piped or 'NO_WORKING_INSTANCE'} invidious={invidious or 'NO_WORKING_INSTANCE'}", flush=True)
    sys.exit(0 if piped or invidious else 2)
