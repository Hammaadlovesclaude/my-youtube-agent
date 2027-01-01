"""Runs only inside the owner's existing YouTube upload Action.
All metadata and media are decrypted in the temporary runner. No credentials printed.
Uploads are PRIVATE by design until rights/ratings/processing are verified by the owner.
Never uses an alternate account or credentials.
"""
import json
import os
import re
import sys
from pathlib import Path
from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build
from googleapiclient.http import MediaFileUpload
from secure_transport import decrypt, encrypt, unpack

CHANNEL = "UCy08BE9WoAWv-CYDxIYr6Yw"
READ_SCOPE = "https://www.googleapis.com/auth/youtube.readonly"
UPLOAD_SCOPE = "https://www.googleapis.com/auth/youtube.upload"
MARKER_RE = re.compile(r"^tfref-[a-z0-9]{28}$")
RELEASE_RE = re.compile(r"^transfer-[a-f0-9]{32}$")

def api(scope):
    cr = Credentials(None, refresh_token=os.environ["YT_REFRESH_TOKEN"],
                     client_id=os.environ["YT_CLIENT_ID"],
                     client_secret=os.environ["YT_CLIENT_SECRET"],
                     token_uri="https://oauth2.googleapis.com/token", scopes=[scope])
    return build("youtube", "v3", credentials=cr, cache_discovery=False)

def own_channel(yt):
    response = yt.channels().list(part="id,snippet,contentDetails", mine=True, maxResults=50).execute()
    results = response.get("items", [])
    if len(results) != 1 or results[0]["id"] != CHANNEL:
        raise ValueError("YouTube account does not match the locked channel")
    return results[0]

def validate_meta(m):
    if m.get("channel") != CHANNEL or m.get("privacy") != "private":
        raise ValueError("unexpected target or privacy")
    if not MARKER_RE.fullmatch(m.get("marker", "")):
        raise ValueError("invalid idempotency marker")
    if not isinstance(m.get("title"), str) or not 1 <= len(m["title"]) <= 100:
        raise ValueError("invalid title")
    if not isinstance(m.get("description"), str) or len(m["description"].encode("utf-8")) > 5000:
        raise ValueError("invalid description")

class InventoryError(ValueError):
    """Fixed, non-sensitive diagnostic code from the inventory guard."""

def norm(s):
    return " ".join(s.split()).casefold()

def existing_upload(read, channel, meta):
    """Require two independent, complete, identical upload inventories.
    A pagination overlap never establishes absence. Retry a full scan with a
    different documented page size, and only succeed if two strict scans agree.
    Neither a partial scan nor deduplicating an overlapping page is sufficient.
    """
    playlist = channel["contentDetails"]["relatedPlaylists"]["uploads"]
    def scan(batch):
        token = None
        seen_tokens = set()
        seen_ids = set()
        found = []
        conflicts = []
        counts = set()
        while True:
            if token in seen_tokens:
                raise InventoryError("pagination_cycle")
            seen_tokens.add(token)
            res = read.playlistItems().list(part="contentDetails", playlistId=playlist, maxResults=batch,
                                            **({"pageToken": token} if token else {})).execute()
            total = res.get("pageInfo",{}).get("totalResults")
            if isinstance(total,int):
                counts.add(total)
            ids = [x["contentDetails"]["videoId"] for x in res.get("items", [])]
            if len(set(ids))!=len(ids) or set(ids)&seen_ids:
                raise InventoryError("duplicate_ids")
            seen_ids.update(ids)
            if ids:
                videos = read.videos().list(part="id,snippet,status", id=",".join(ids)).execute().get("items", [])
                returned=[v.get("id") for v in videos]
                if len(returned)!=len(ids) or set(returned)!=set(ids):
                    raise InventoryError("incomplete_inventory")
                for v in videos:
                    if v["snippet"]["channelId"] != CHANNEL:
                        raise InventoryError("wrong_channel")
                    if meta["marker"] in v["snippet"].get("tags", []):
                        found.append(v)
                    elif norm(v["snippet"]["title"]) == norm(meta["title"]):
                        conflicts.append(v)
            token = res.get("nextPageToken")
            if not token:
                break
        if counts and (len(counts)!=1 or next(iter(counts))!=len(seen_ids)):
            raise InventoryError("inventory_count_mismatch")
        if len(found) > 1 or conflicts:
            raise InventoryError("title_or_marker_conflict")
        return seen_ids, found[0] if found else None
    clean = []
    reason = "unstable_inventory"
    for batch in (50,25,37,19):
        try:
            current = scan(batch)
        except InventoryError as exc:
            reason = str(exc)
            if reason in ("title_or_marker_conflict","wrong_channel"):
                raise
            # Never use the partial result of a failed scan.
            continue
        if clean:
            prior = clean[0]
            if prior[0]!=current[0]:
                raise InventoryError("inventory_changed")
            id0 = prior[1].get("id") if prior[1] else None
            id1 = current[1].get("id") if current[1] else None
            if id0!=id1:
                raise InventoryError("marker_changed")
            if prior[1] and prior[1]["status"]["privacyStatus"]!=current[1]["status"]["privacyStatus"]:
                raise InventoryError("privacy_changed")
            return current[1]
        clean.append(current)
    raise InventoryError(reason if not clean else "only_one_complete_inventory")

def result_for(v, marker, action):
    if v.get("snippet", {}).get("channelId") != CHANNEL:
        raise ValueError("returned video belongs to unexpected channel")
    if marker not in v.get("snippet", {}).get("tags", []):
        raise ValueError("returned video has no matching marker")
    return dict(video_id=v["id"], channel=CHANNEL,
                privacy=v["status"]["privacyStatus"], marker=marker,
                action=action, processing=v["status"].get("uploadStatus"))

def main():
    tag = os.environ.get("TRANSFER_TAG", "")
    if not RELEASE_RE.fullmatch(tag):
        raise ValueError("invalid transfer tag")
    key = bytes.fromhex(os.environ["TRANSFER_KEY"])
    raw = decrypt(Path("transfer/payload.enc").read_bytes(), key, tag)
    meta, media = unpack(raw)
    validate_meta(meta)
    del raw
    reader = api(READ_SCOPE)
    channel = own_channel(reader)
    if os.environ["TRANSFER_MODE"] == "verify":
        result = dict(channel=CHANNEL, title=channel["snippet"]["title"],
                      action="verified", marker=meta["marker"])
    elif os.environ["TRANSFER_MODE"] == "reconcile":
        # Read-only recovery for an ambiguous prior attempt; never insert.
        try:
            existing = existing_upload(reader, channel, meta)
            result = (result_for(existing, meta["marker"], "reconciled") if existing
                      else dict(channel=CHANNEL, marker=meta["marker"], action="absent"))
        except InventoryError as exc:
            result = dict(channel=CHANNEL, marker=meta["marker"], action="blocked", reason=str(exc))
    else:
        if os.environ["TRANSFER_MODE"] != "upload":
            raise ValueError("invalid mode")
        existing = existing_upload(reader, channel, meta)
        if existing:
            result = result_for(existing, meta["marker"], "reconciled")
        else:
            path = Path("transfer/video.mp4")
            path.write_bytes(media)
            del media
            uploader = api(UPLOAD_SCOPE)
            request = uploader.videos().insert(
                part="snippet,status",
                body={"snippet": {"title": meta["title"], "description": meta["description"],
                                  "categoryId": "1",  # Film & Animation
                                  "tags": ["animation", "3d animation", "fantasy story", meta["marker"]]},
                      "status": {"privacyStatus": "private"}},
                media_body=MediaFileUpload(str(path), mimetype="video/mp4", resumable=True,
                                           chunksize=8 * 1024 * 1024))
            response = None
            while response is None:
                _, response = request.next_chunk(num_retries=2)
            path.unlink(missing_ok=True)
            if not response or not response.get("id"):
                raise ValueError("ambiguous upload; do not auto-retry")
            found = reader.videos().list(part="id,snippet,status", id=response["id"]).execute().get("items", [])
            if len(found) != 1:
                raise ValueError("upload not verified; do not auto-retry")
            result = result_for(found[0], meta["marker"], "uploaded")
            if result["privacy"] != "private":
                raise ValueError("unexpected video visibility; investigate")
    out = Path("result")
    out.mkdir(exist_ok=True)
    (out / "result.enc").write_bytes(encrypt(json.dumps(result).encode("utf-8"), key, tag + "-result"))
    print("Secure relay completed; encrypted receipt available.")
if __name__ == "__main__":
    try:
        main()
    except InventoryError as exc:
        print("Secure relay inventory guard:", str(exc), file=sys.stderr)
        sys.exit(1)
    except Exception as exc:
        # Never print API responses (may contain title/private video ID) or the secret.
        print("Secure relay stopped:", type(exc).__name__, file=sys.stderr)
        sys.exit(1)
