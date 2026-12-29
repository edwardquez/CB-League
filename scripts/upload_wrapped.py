"""Copy the Wrapped clips from static/wrapped to Cloudflare R2, so the live site can play them.

    python scripts/upload_wrapped.py            upload what's new or changed, then check everything
    python scripts/upload_wrapped.py --check    only check: what could end up on GitHub, the bucket, and the address. It changes nothing

It reads .streamlit/secrets.toml on this computer (that file never goes to GitHub):

    [r2]                                        # only for uploading: this computer only
    account_id = "..."
    access_key_id = "..."
    secret_access_key = "..."
    bucket = "cb-league"

    [wrapped]                                   # what the app reads: this one also goes in the live site's secrets
    media_url = "https://cb-league-clips.YOURNAME.workers.dev"

The bucket stays private. The address is a small Worker's (scripts/clips_worker.js), because the free Workers plan stops for
the day at 100,000 requests, where a public bucket would keep going and bill for it.

Safe to stop and run again: files that are already there are skipped. It never deletes anything, it won't start an upload
that would take the bucket past 9 GB, and everything goes in as Standard storage, whatever the bucket's default is: the other
class (Infrequent Access) has no free amount, so there every single view would be billed.
Needs:  pip install boto3
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import subprocess
import sys
import threading
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MEDIA = ROOT / "static" / "wrapped"
SECRETS = ROOT / ".streamlit" / "secrets.toml"
# written out here because Windows can be missing some of these, and a browser won't play a clip that's labelled wrong
TYPES = {".mp4": "video/mp4", ".m4a": "audio/mp4", ".jpg": "image/jpeg", ".webp": "image/webp", ".json": "application/json"}
MOST = 9_000_000_000                 # bytes this will ever let the bucket hold: R2's first 10 GB are free, so it stops short of that
FREE = "STANDARD"                    # the storage class with a free amount
CACHE = "public, max-age=86400"      # a browser keeps a clip for a day, so a clip that's replaced shows up by the next one


def stop(words: str) -> None:
    print("\n" + words)
    sys.exit(1)


def settings() -> dict:
    if not SECRETS.exists():
        stop(f"There's no {SECRETS.relative_to(ROOT)} yet.")
    text = SECRETS.read_text(encoding="utf-8-sig")
    try:
        try:
            import tomllib
            return tomllib.loads(text)
        except ModuleNotFoundError:      # Python 3.10
            import toml
            return toml.loads(text)
    except Exception as e:
        stop(f"{SECRETS.relative_to(ROOT)} has a typo in it: {e}")


def md5(path: Path) -> str:
    h = hashlib.md5()
    with path.open("rb") as f:
        for part in iter(lambda: f.read(1 << 20), b""):
            h.update(part)
    return h.hexdigest()


def connect(s: dict):
    """The bucket's client, its name and boto3's errors."""
    r2 = s.get("r2", {})
    missing = [k for k in ("account_id", "access_key_id", "secret_access_key", "bucket") if not str(r2.get(k, "")).strip()]
    if missing:
        stop(f"The [r2] part of {SECRETS.relative_to(ROOT)} is missing: {', '.join(missing)}")
    account = re.search(r"(?<![0-9a-f])[0-9a-f]{32}(?![0-9a-f])", str(r2["account_id"]).lower())      # also finds it in a whole address
    if not account:
        stop("That account_id doesn't look right. It's 32 letters and numbers, on the R2 page under Account Details.")
    try:
        import boto3
        from botocore.config import Config
        from botocore.exceptions import BotoCoreError, ClientError
    except ModuleNotFoundError:
        stop("One thing to install first:  pip install boto3")
    s3 = boto3.client("s3", endpoint_url=os.environ.get("R2_ENDPOINT") or f"https://{account[0]}.r2.cloudflarestorage.com", region_name="auto",
                      aws_access_key_id=str(r2["access_key_id"]).strip(), aws_secret_access_key=str(r2["secret_access_key"]).strip(),
                      config=Config(retries={"max_attempts": 5, "mode": "standard"}, max_pool_connections=8,
                                    request_checksum_calculation="when_required", response_checksum_validation="when_required"))
    return s3, str(r2["bucket"]).strip(), ClientError, BotoCoreError


def look(s3, bucket: str) -> dict[str, tuple[int, str, str]]:
    """Every file in the bucket: its size, its fingerprint and its storage class."""
    return {o["Key"]: (o["Size"], o["ETag"].strip('"'), o.get("StorageClass") or FREE)
            for page in s3.get_paginator("list_objects_v2").paginate(Bucket=bucket) for o in page.get("Contents", [])}


def why(e, bucket: str) -> str:
    code = e.response.get("Error", {}).get("Code", "")
    return {"NoSuchBucket": f"There's no bucket called {bucket}. Check its name in [r2].",
            "AccessDenied": "Cloudflare turned the key down. Check that it has Object Read & Write, and that it covers this bucket.",
            "InvalidAccessKeyId": "Cloudflare doesn't know that access key. Copy the Access Key ID again.",
            "Unauthorized": "Cloudflare doesn't know that access key. Copy the Access Key ID again.",
            "SignatureDoesNotMatch": "The secret key doesn't match. Copy the Secret Access Key again."}.get(code, f"Cloudflare said: {e}")


def upload(s: dict) -> None:
    s3, bucket, ClientError, BotoCoreError = connect(s)
    from boto3.s3.transfer import TransferConfig

    files = sorted(p for p in MEDIA.rglob("*") if p.is_file() and p.suffix.lower() in TYPES)
    if not files:
        stop(f"There are no clips in {MEDIA.relative_to(ROOT)}.")
    print(f"Looking at what's already in {bucket}…")

    try:
        there = look(s3, bucket)
    except ClientError as e:
        stop(why(e, bucket))
    except BotoCoreError as e:
        stop(f"Couldn't reach Cloudflare. Check the account ID and your connection.\n{e}")

    def same(p: Path, key: str) -> bool:
        return key in there and there[key][2] == FREE and there[key][0] == p.stat().st_size and there[key][1] == md5(p)

    todo = [(p, k) for p in files if not same(p, k := p.relative_to(MEDIA).as_posix())]
    total, done, sent, lock = sum(p.stat().st_size for p, _ in todo), 0, 0, threading.Lock()
    print(f"{len(files)} files: {len(files) - len(todo)} already there, {len(todo)} to upload ({total / 1e6:,.0f} MB)")
    new = {k for _, k in todo}
    after = total + sum(size for key, (size, *_) in there.items() if key not in new)
    if after > MOST:
        stop(f"Stopped before uploading anything: the bucket would hold {after / 1e9:.1f} GB. This stops at {MOST / 1e9:.0f} GB, to stay inside the 10 GB that are free."
             "\nDelete what you don't need in the bucket, then run it again.")
    whole = TransferConfig(multipart_threshold=1 << 30, use_threads=False)       # each file in one piece, so it can be compared next time

    def moved(n: int) -> None:
        nonlocal sent
        with lock:
            sent += n
            print(f"\r  {min(sent, total) / max(total, 1):4.0%}  {done} of {len(todo)} files", end="", flush=True)

    def send(p: Path, key: str) -> None:
        s3.upload_file(str(p), bucket, key, Config=whole, Callback=moved,
                       ExtraArgs={"ContentType": TYPES[p.suffix.lower()], "CacheControl": CACHE, "StorageClass": FREE})

    failed = []
    with ThreadPoolExecutor(4) as pool:
        jobs = {pool.submit(send, p, k): k for p, k in todo}
        try:
            for j in as_completed(jobs):
                if j.exception():
                    failed.append((jobs[j], j.exception()))
                else:
                    done += 1
                    moved(0)
        except KeyboardInterrupt:
            try:
                print("\n\nStopped. Run it again to carry on from here.", flush=True)
            finally:
                os._exit(1)              # don't wait for the clips that are half way up
    if todo:
        print()
    if failed:
        for k, e in failed[:5]:
            print(f"  didn't upload: {k}  ({e})")
        stop(f"{len(failed)} files didn't make it. Run it again: it only sends what's missing.")
    print("Every clip is in the bucket.")


def row(words: str, ok: bool, fix: str = "") -> bool:
    print(f"  {'OK      ' if ok else 'FIX THIS'} {words}")
    if fix and not ok:
        print(f"           {fix}")
    return ok


def check_github(s: dict) -> bool:
    """GitHub shows this folder to everybody: the passwords and the clips can't be in what's committed, now or before."""
    def git(*a: str) -> str | None:
        try:
            r = subprocess.run(["git", "-c", "core.quotepath=off", *a], cwd=ROOT, capture_output=True, text=True, encoding="utf-8", errors="replace")
        except OSError:
            return None
        return r.stdout if r.returncode == 0 else None

    print("\nWhat could end up on GitHub")
    kept = git("ls-files")
    if kept is None:
        print("  (skipped: git isn't set up in this folder)")
        return True
    kept, ever = kept.splitlines(), set((git("log", "--all", "--name-only", "--format=") or "").splitlines())
    clips, hidden = MEDIA.relative_to(ROOT).as_posix() + "/", SECRETS.relative_to(ROOT).as_posix()
    # the passwords themselves, in case one was pasted into another file
    r2, uri = s.get("r2", {}), str(s.get("mongo", {}).get("uri", ""))
    words = [str(r2.get("access_key_id", "")), str(r2.get("secret_access_key", "")), uri, *re.findall(r"://[^:/@]+:([^@]+)@", uri)]
    words = [w.strip().encode() for w in words if len(w.strip()) >= 8]
    new = (git("ls-files", "--others", "--exclude-standard") or "").splitlines()
    leaks = [f for f in kept + new if (ROOT / f).is_file() and (ROOT / f).stat().st_size < 5_000_000 and any(w in (ROOT / f).read_bytes() for w in words)]
    def out(what: str, probe: str) -> tuple[bool, str]:
        if any(f.startswith(what) for f in kept):
            return False, f"It's already in what you commit. Run:  git rm -r --cached {what.rstrip('/')}   and add this line to .gitignore:  {what}"
        return git("check-ignore", "-q", probe) is not None, f"Add this line to .gitignore:  {what}"

    ok = [row("Your passwords file is left out", *out(hidden, hidden)),
          row("It was never put on GitHub before", hidden not in ever, "It's in an old commit. Change every password in it, because GitHub keeps old commits."),
          row("No password is written in another file", not leaks, f"There's one in: {', '.join(leaks[:4])}"),
          row("The clips are left out", *out(clips, clips + "a.mp4"))]
    return all(ok)


def check_bucket(s: dict) -> bool:
    print("\nThe bucket")
    if not s.get("r2"):
        print("  (skipped: there's no [r2] key on this computer, which is how it should be once the clips are up)")
        return True
    s3, bucket, ClientError, BotoCoreError = connect(s)
    try:
        there = look(s3, bucket)
    except ClientError as e:
        return row("The upload key works", False, why(e, bucket) + "\n           If you deleted the key on purpose, that's fine: take the [r2] part out of your secrets file too.")
    except BotoCoreError as e:
        return row("Cloudflare can be reached", False, f"Check the account ID and your connection. {e}")
    size, dear = sum(v[0] for v in there.values()), [k for k, v in there.items() if v[2] != FREE]
    mine = {p.relative_to(MEDIA).as_posix() for p in MEDIA.rglob("*") if p.is_file()} if MEDIA.exists() else set()
    extra = [k for k in there if k not in mine] if mine else []
    try:
        s3.list_buckets()
        wide = True
    except ClientError:
        wide = False                     # a key for one bucket isn't allowed to ask that
    try:
        half = len(s3.list_multipart_uploads(Bucket=bucket).get("Uploads", []))
    except ClientError:
        half = 0
    ok = [row(f"It holds {size / 1e9:.1f} GB of the 10 GB that are free ({len(there):,} files)", size <= MOST, "Delete what you don't need in it."),
          row("Every file is in the storage class that has a free amount", not dear,
              f"Not in it: {len(dear)}, like {dear[0] if dear else ''}. Every view of those is billed. Run this again without --check: it puts them right."),
          row("Nothing half uploaded is taking up room", not half, f"Left unfinished: {half}. In the bucket's Settings, keep the rule that clears them after 7 days."),
          row("The key isn't an admin key", not wide, "It can open everything in your R2. Delete it, and make one with Object Read & Write for this bucket only.")]
    if extra:
        print(f"  NOTE     In the bucket but not in your clips folder: {len(extra)}, like {extra[0]}. They count toward the 10 GB.")
    return all(ok)


def ask(url: str, method: str = "GET", **headers: str):
    """One request to the address: what it answered, its headers, and the start of its words."""
    q = urllib.request.Request(url, method=method, headers={"Origin": "https://cb-league.streamlit.app", "User-Agent": "Mozilla/5.0 (CB League)", **headers})
    try:
        with urllib.request.urlopen(q, timeout=30) as r:
            return r.status, r.headers, ""
    except urllib.error.HTTPError as e:
        return e.code, e.headers, e.read(300).decode("utf-8", "replace")


def check_address(s: dict) -> bool:
    url = str(s.get("wrapped", {}).get("media_url", "")).strip().rstrip("/")
    if not url:
        print(f"\nNo media_url in the [wrapped] part of {SECRETS.relative_to(ROOT)} yet, so there's no address to test.")
        return True
    print(f"\nThe address: {url}")
    if re.search(r"\.r2\.dev|\.r2\.cloudflarestorage\.com", url):
        return row("It's the Worker's address", False, "This is the bucket's own address, which has no limit. Use the Worker's, and turn the bucket's own address off.")
    title = next((d.name for d in sorted(MEDIA.iterdir()) if d.is_dir()), "bo7") if MEDIA.exists() else "bo7"
    listed = MEDIA / title / "media.json"
    clip = next((k for k in json.loads(listed.read_text(encoding="utf-8")) if k.endswith(".mp4")), "arath/cover.mp4") if listed.exists() else "arath/cover.mp4"
    try:
        code, h, words = ask(f"{url}/{title}/{clip}?app", Range="bytes=0-99")
        if code not in (200, 206):
            if code == 500 and "BUCKET" in words:
                return row("The Worker can see the bucket", False, "Add an R2 binding named BUCKET to it, pointing at your bucket.")
            return row("The clips can be opened", False, {
                404: f"The address works but {title}/{clip} isn't there. Has the upload finished? media_url should end at .workers.dev, with nothing after it.",
                429: "Cloudflare says that's enough requests for now. If the day's free limit is used up, it starts again at midnight UTC (4 PM or 5 PM Pacific).",
                }.get(code, f"The address answered with error {code}."))
        changes = [ask(f"{url}/{title}/cb-check.json", m)[0] for m in ("PUT", "POST", "DELETE")]
        others = [ask(url + p)[0] for p in ("/", f"/{title}/", "/?list-type=2", "/.env")]
    except (urllib.error.URLError, OSError, ValueError) as e:
        return row("That address opens", False, str(e))
    ok = [row("It's a Worker's address, which the free plan stops at 100,000 requests a day", url.split("//")[-1].endswith(".workers.dev"),
              "It isn't a workers.dev address. Is there a limit on it?"),
          row("The clips can be opened", True),
          row("Browsers can skip around in them", code == 206),
          row("They're labelled as video", h.get("Content-Type", "").startswith("video/mp4"), "Is the code from scripts/clips_worker.js pasted into the Worker, and deployed?"),
          row("The app is allowed to play them (CORS)", h.get("Access-Control-Allow-Origin") in ("*", "https://cb-league.streamlit.app"),
              "Without this the slides come up with no clips or sound."),
          row("Nobody can add, change or delete a clip through it", all(c == 405 for c in changes), "Paste the code from scripts/clips_worker.js into the Worker again, and deploy it."),
          row("It gives out clips and nothing else", all(c == 404 for c in others), "Paste the code from scripts/clips_worker.js into the Worker again, and deploy it.")]
    return all(ok)


def check(s: dict) -> None:
    fine = [check_github(s), check_bucket(s), check_address(s)]
    print("\nWhat only you can see, in Cloudflare's dashboard"
          "\n  1. Manage Account > Billing > Subscriptions: R2 can be there, but not Workers Paid. The free plan is what stops at 100,000 requests a day."
          "\n  2. R2 > your bucket > Settings: Public Development URL is off, there are no Custom Domains, and the default storage class is Standard."
          "\n  3. R2 > API Tokens > Manage: once the clips are up, delete the key. Making a new one next time takes a minute.")
    print("\nAll good." if all(fine) else "\nNot ready yet: see FIX THIS above.")
    if not all(fine):
        sys.exit(1)


if __name__ == "__main__":
    S = settings()
    if "--check" not in sys.argv:
        upload(S)
    check(S)
