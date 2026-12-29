#!/usr/bin/env python3
"""One polite, serial, cached client for the Wikimedia APIs and GBIF: a request at a time, a pause after each, Retry-After obeyed."""
import fcntl, hashlib, json, os, re, subprocess, tempfile, time, urllib.parse

from cfg import RAW, UA

CACHE = os.path.join(RAW, "wiki_cache")
PAUSE = 1.2


def failed(d):
    """MediaWiki reports a busy server as HTTP 200 with an "error" object: that is no answer, and must not be cached."""
    return isinstance(d, dict) and isinstance(d.get("error"), dict)


def get(url, params=None, accept="application/json", old_cache=None):
    if params:
        url += "?" + urllib.parse.urlencode(params)
    name = hashlib.sha1(url.encode()).hexdigest() + ".json"
    for d in (CACHE, old_cache):
        if d and os.path.exists(os.path.join(d, name)):
            with open(os.path.join(d, name), encoding="utf-8") as f:
                old = json.load(f)
            if not failed(old):
                return old
    os.makedirs(CACHE, exist_ok=True)
    with open(os.path.join(RAW, "wiki.lock"), "w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)                   # never two of our processes at once
        head = os.path.join(tempfile.gettempdir(), f"europeciv-headers-{os.getpid()}.txt")     # holds your IP and cookies: never in raw/
        for attempt in range(8):
            p = subprocess.run(["curl", "-4", "-sS", "-L", "-m", "60", "-D", head, "-A", UA, "-H", "Accept: " + accept, url],
                               capture_output=True, text=True)
            body = p.stdout
            with open(head) as f:
                heads = f.read()
            os.remove(head)
            codes = re.findall(r"^HTTP/\S+ (\d+)", heads, re.M)
            code = codes[-1] if codes else "0"
            if code in ("200", "404"):
                try:
                    d = json.loads(body)
                except ValueError:
                    d = None
                if d is not None and not failed(d):
                    with open(os.path.join(CACHE, name), "w", encoding="utf-8") as f:
                        json.dump(d, f)
                    time.sleep(PAUSE)
                    return d
            m = re.search(r"^retry-after:\s*(\d+)", heads, re.M | re.I)
            wait = int(m[1]) + 1 if m else 20 * (attempt + 1)
            print(f"    HTTP {code}: waiting {wait}s", flush=True)
            time.sleep(min(wait, 900))
    raise RuntimeError("gave up: " + url[:140])
