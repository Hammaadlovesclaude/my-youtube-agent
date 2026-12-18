"""Air step: download the photos the writer chose (URLs and credits are already in the EDL).

  python -m agent.explainer.assets --edl content/explainer/2026-12-19.json --work workdir/explainer/2026-12-19

A photo that will not download becomes a motion graphic built from the beat's own words, so the render never
meets a missing file. Writes <work>/assets/photo_NN.jpg and <work>/edl_resolved.json (the EDL the next steps use).
"""
import argparse
import json
import os
import sys
import time
from urllib.parse import urlparse

from ..longform import media
from . import schema


RETRY_WAITS = tuple(int(x) for x in os.getenv("EXPLAINER_PHOTO_RETRY", "30,90,180").split(",") if x)


def fetch(url: str, path: str) -> str | None:
    """media._download, but a host that answered 429/403 is asked again later instead of being written off for the run."""
    host = urlparse(url).hostname or ""
    for wait in (0,) + RETRY_WAITS:
        if wait:
            time.sleep(wait)
            media._host_refused.discard(host)
            media._url_failed.discard(url)
        got = media._download(url, path)
        if got or host not in media._host_refused:
            return got
    return None


def prepare(edl: dict, assets_dir: str, download=None) -> list[str]:
    download = download or fetch
    os.makedirs(assets_dir, exist_ok=True)
    flat = schema.beats(edl)
    log = []
    for i, b in enumerate(flat):
        v = b["visual"]
        if v.get("type") != "photo":
            continue
        name = v.get("asset") or f"photo_{i:02d}"
        path = os.path.join(assets_dir, f"{name}.jpg")
        ok = bool(v.get("url")) and (os.path.exists(path) or download(v["url"], path) or download(v["url"], path))
        if ok:
            v["asset"] = name
            continue
        before = flat[i - 1]["visual"] if i else None
        after = flat[i + 1]["visual"] if i + 1 < len(flat) else None
        b["visual"] = schema.fallback_visual(b["say"], before, after)
        log.append(f"beat {i}: photo {v.get('query')!r} not downloadable; used {b['visual']['kind']}")
    return log


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--edl", required=True)
    ap.add_argument("--work", required=True)
    args = ap.parse_args(argv)
    with open(args.edl) as f:
        edl = json.load(f)
    log = prepare(edl, os.path.join(args.work, "assets"))
    for line in log:
        print(f"::warning::{line}")
    os.makedirs(args.work, exist_ok=True)
    with open(os.path.join(args.work, "edl_resolved.json"), "w") as f:
        json.dump(edl, f, indent=1, ensure_ascii=False)
    n = sum(1 for b in schema.beats(edl) if b["visual"].get("type") == "photo")
    print(f"[assets] {n} photos ready, {len(log)} replaced by motion graphics")
    return 0


if __name__ == "__main__":
    sys.exit(main())
