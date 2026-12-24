#!/usr/bin/env python3
"""Test an unauthenticated remote YouTube download API without sending cookies."""
import json
import sys
import time
import urllib.error
import urllib.request

BASE = "https://newisty.com/api/video-downloader"
URL = sys.argv[1] if len(sys.argv) > 1 else "https://www.youtube.com/watch?v=JFRcXhduO2I"


def post(path, payload):
    req = urllib.request.Request(
        BASE + path,
        data=json.dumps(payload).encode(),
        headers={"Content-Type": "application/json", "User-Agent": "SkachatQr diagnostic"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=25) as response:
        return json.loads(response.read().decode())


def get_json(path):
    req = urllib.request.Request(BASE + path, headers={"User-Agent": "SkachatQr diagnostic"})
    with urllib.request.urlopen(req, timeout=20) as response:
        return json.loads(response.read().decode())


print("cookies=DISABLED", flush=True)
try:
    info = post("/info", {"url": URL})
    if not info.get("status"):
        raise RuntimeError("info rejected: " + str(info.get("message")))
    data = info.get("data") or {}
    print(f"INFO_OK title={data.get('title')!r} duration={data.get('duration')}", flush=True)

    started = post("/start", {"url": URL, "format": "best-mp4"})
    if not started.get("status"):
        raise RuntimeError("start rejected: " + str(started.get("message")))
    job = started.get("data") or {}
    mode = job.get("mode")
    print(f"START_MODE={mode}", flush=True)

    if mode == "direct":
        download_url = job.get("download_url")
        if not download_url:
            raise RuntimeError("direct mode without download_url")
        req = urllib.request.Request(download_url, headers={"Range": "bytes=0-4095"})
        with urllib.request.urlopen(req, timeout=25) as response:
            sample = response.read(4096)
            print(f"DOWNLOAD_HTTP={response.status} SAMPLE_BYTES={len(sample)} TYPE={response.headers.get('Content-Type')}", flush=True)
            if not sample:
                raise RuntimeError("empty direct stream")
    elif mode == "queued":
        job_id = job.get("job_id")
        if not job_id:
            raise RuntimeError("queued mode without job_id")
        state = None
        for attempt in range(30):
            time.sleep(3)
            try:
                result = get_json("/progress/" + job_id)
                state = result.get("data") or {}
                status = state.get("status")
                print(f"PROGRESS={status} percent={state.get('percent')}", flush=True)
                if status == "done":
                    break
                if status == "failed":
                    raise RuntimeError("remote worker failed: " + str(state.get("message")))
            except urllib.error.HTTPError as exc:
                if exc.code != 404:
                    raise
                print("PROGRESS=not-visible-yet", flush=True)
        else:
            raise RuntimeError("remote job did not finish within 90 seconds")
        req = urllib.request.Request(BASE + "/download/" + job_id, headers={"Range": "bytes=0-4095"})
        with urllib.request.urlopen(req, timeout=25) as response:
            sample = response.read(4096)
            print(f"DOWNLOAD_HTTP={response.status} SAMPLE_BYTES={len(sample)} TYPE={response.headers.get('Content-Type')}", flush=True)
            if not sample:
                raise RuntimeError("empty downloaded file")
    else:
        raise RuntimeError("unknown start mode: " + str(mode))
    print("SUMMARY=NEWISTY_REMOTE_DOWNLOAD_OK", flush=True)
except Exception as exc:
    print(f"SUMMARY=FAIL {type(exc).__name__}: {str(exc)[:400]}", flush=True)
    raise
