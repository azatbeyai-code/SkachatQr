#!/usr/bin/env python3
"""Isolated, cookies-free YouTube extractor probe. Does not import or modify the bot."""
from __future__ import annotations

import argparse
import os
import sys
import tempfile
from pathlib import Path

import yt_dlp
from yt_dlp.version import __version__ as YT_DLP_VERSION

REPO_ROOT = Path(__file__).resolve().parent
POT_SERVER = REPO_ROOT / "bgutil-ytdlp-pot-provider" / "server"

PROFILES = (
    ("yt-dlp-default", None),
    ("android_vr", ["android_vr"]),
    ("web_embedded", ["web_embedded"]),
    ("current-bot-clients", ["mweb", "tv", "web_safari"]),
)


def make_options(profile: list[str] | None, output_dir: str, download: bool) -> dict:
    opts = {
        "quiet": True,
        "no_warnings": True,
        "noplaylist": True,
        "skip_download": not download,
        "outtmpl": str(Path(output_dir) / "%(id)s.%(ext)s"),
        "socket_timeout": 20,
        "retries": 1,
        "fragment_retries": 1,
        "extractor_retries": 1,
    }
    if profile:
        opts["extractor_args"] = {"youtube": {"player_client": profile}}
    if POT_SERVER.is_dir():
        opts.setdefault("extractor_args", {}).setdefault(
            "youtubepot-bgutilscript", {}
        )["server_home"] = [str(POT_SERVER)]
    return opts


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "url",
        nargs="?",
        default="https://www.youtube.com/watch?v=JFRcXhduO2I",
        help="YouTube video URL (defaults to the URL from the reported failure)",
    )
    parser.add_argument(
        "--download",
        action="store_true",
        help="also attempt a real download for the first profile that exposes formats",
    )
    args = parser.parse_args()

    print(f"yt-dlp={YT_DLP_VERSION}")
    print("cookies=DISABLED")
    print(f"bgutil_server={'FOUND' if POT_SERVER.is_dir() else 'NOT_FOUND'}")
    print("This probe is separate from main.py; it does not change bot settings.\n")

    any_formats = False
    with tempfile.TemporaryDirectory(prefix="youtube-free-probe-") as temp_root:
        for name, clients in PROFILES:
            profile_dir = os.path.join(temp_root, name)
            os.makedirs(profile_dir, exist_ok=True)
            print(f"[{name}] testing...", flush=True)
            opts = make_options(clients, profile_dir, download=False)
            try:
                with yt_dlp.YoutubeDL(opts) as ydl:
                    info = ydl.extract_info(args.url, download=False)
                formats = info.get("formats") or []
                usable = [
                    f for f in formats
                    if f.get("url")
                    and not f.get("has_drm")
                    and f.get("protocol") != "mhtml"
                ]
                video = [f for f in usable if f.get("vcodec") not in (None, "none")]
                audio = [f for f in usable if f.get("acodec") not in (None, "none")]
                print(
                    f"  RESULT=OK title={info.get('title', '')[:100]!r} "
                    f"formats={len(usable)} video={len(video)} audio={len(audio)}"
                )
                any_formats = any_formats or bool(usable)
                if args.download and usable:
                    download_opts = make_options(clients, profile_dir, download=True)
                    download_opts["format"] = "best[filesize<25M]/best"
                    try:
                        with yt_dlp.YoutubeDL(download_opts) as ydl:
                            ydl.download([args.url])
                        print("  DOWNLOAD=OK")
                    except Exception as exc:
                        print(f"  DOWNLOAD=FAIL {type(exc).__name__}: {str(exc)[:240]}")
                    break
            except Exception as exc:
                message = " ".join(str(exc).split())
                print(f"  RESULT=FAIL {type(exc).__name__}: {message[:300]}")

    print("\nSUMMARY=" + ("FORMATS_FOUND" if any_formats else "NO_USABLE_FORMATS"))
    print("No cookies, account data, or bot code were read or changed.")
    return 0 if any_formats else 2


if __name__ == "__main__":
    sys.exit(main())
