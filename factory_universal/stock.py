"""Bounded stock-photo discovery through the existing credential broker."""
import json
import re
import time
import urllib.error
import urllib.request
import uuid
from email.utils import parsedate_to_datetime
from urllib.parse import quote, urlsplit


GATEWAY = "http://ai-short-form-n8n:5678/webhook/factory-v3-internal-provider"
ORIGINS = {"pexels": "https://api.pexels.com/", "pixabay": "https://pixabay.com/"}
AI_LABEL = re.compile(
    r"\b(?:ai[-_ ]?(?:generat\w*|creat\w*|art|image\w*)|generative ai|generated (?:by|with) ai|"
    r"midjourney|dall[- ]?e|stable diffusion|synthetic image|computer[- ]generated|3d render\w*)\b", re.I)


def _url(value, hosts):
    if not isinstance(value, str) or re.search(r"[\s\\\x00-\x1f]", value):
        raise ValueError("Invalid photo URL")
    parsed = urlsplit(value)
    if parsed.scheme != "https" or parsed.netloc.lower() not in hosts or not parsed.path.strip("/"):
        raise ValueError("Unexpected photo URL")
    return parsed._replace(query="", fragment="").geturl()


def _id(value):
    if not re.fullmatch(r"[1-9][0-9]{0,19}", str(value)):
        raise ValueError("Invalid photo identifier")
    return str(value)


def candidates(provider, body, topic):
    """Keep only whole photos with usable provenance. Pixel checks still run in the worker."""
    if provider not in ORIGINS or not isinstance(body, dict):
        return []
    entries = body.get("photos" if provider == "pexels" else "hits")
    if not isinstance(entries, list):
        return []
    found = {}
    for row in entries[:8]:
        if not isinstance(row, dict):
            continue
        try:
            asset = _id(row["id"])
            if provider == "pexels":
                pages = {"pexels.com", "www.pexels.com"}
                source = _url(row["url"], pages)
                profile = _url(row["photographer_url"], pages)
                author, alt = row["photographer"], row["alt"]
                width, height = int(row["width"]), int(row["height"])
                media = _url(row["src"]["original"], {"images.pexels.com"}) + "?auto=compress&cs=tinysrgb&w=1600"
                license_name, license_url = "Pexels License", "https://www.pexels.com/license/"
            else:
                if row.get("type") != "photo":
                    continue
                author, alt = row["user"], row["tags"]
                source = _url(row["pageURL"], {"pixabay.com", "www.pixabay.com"})
                profile = "https://pixabay.com/users/" + quote(author, safe="") + "-" + _id(row["user_id"]) + "/"
                width, height = int(row["imageWidth"]), int(row["imageHeight"])
                media = _url(row["largeImageURL"], {"pixabay.com", "cdn.pixabay.com"})
                license_name, license_url = "Pixabay Content License", "https://pixabay.com/service/license-summary/"
            if min(width, height) < 640 or not all(isinstance(s, str) and s.strip() for s in (author, alt)):
                continue
            if AI_LABEL.search(alt + " " + source) or any(row.get(k) for k in (
                    "aiGenerated", "isAiGenerated", "isAIGenerated", "ai_generated", "is_ai_generated")):
                continue
            found.setdefault(asset, {
                "provider": provider, "id": asset, "alt": alt.strip(), "query": topic, "url": media,
                "source_url": source, "creator": author.strip(), "creator_url": profile,
                "width": width, "height": height, "media_type": "photo",
                "license": license_name, "license_url": license_url,
                "changes": "Resized without cropping and composited with narration captions.",
            })
        except (ValueError, KeyError, TypeError, OverflowError):
            continue
    return list(found.values())


def _cooldown(headers, provider, now):
    # Pixabay uses seconds, Pexels uses an absolute Unix reset time.
    reset = int(headers.get("x-ratelimit-reset", 0))
    if reset >= 10**12:
        reset //= 1000
    if reset >= 10**9:
        reset -= now
    retry = headers.get("retry-after", "")
    try:
        delay = int(retry) if retry.isdigit() else parsedate_to_datetime(retry).timestamp() - now
    except (ValueError, TypeError, OverflowError, OSError):
        delay = 0
    seconds = max(reset, delay)
    return min(31 * 86400, seconds if seconds > 0 else (3600 if provider == "pexels" else 60))


def _fetch(api, provider, topic):
    path = api.ROOT / ("stock-limit-" + provider + ".json")
    try:
        if json.loads(path.read_text())["until"] > time.time():
            return {"error": True, "status": 429, "cooldown": True}
    except FileNotFoundError:
        pass
    query = ({"query": topic, "per_page": 8} if provider == "pexels" else
             {"q": topic, "per_page": 8, "image_type": "photo", "lang": "en",
              "orientation": "all", "safesearch": "true"})
    payload = {"provider": provider, "request": {"query": query}}
    request = urllib.request.Request(GATEWAY, data=json.dumps(payload).encode(),
                                     headers={"Content-Type": "application/json"})
    request.add_unredirected_header("X-Factory-V3-Broker", api.SETTINGS["broker_token"])
    try:
        with urllib.request.urlopen(request, timeout=25) as response:
            receipt = json.loads(response.read(2_000_001))
        status, headers = int(receipt["status"]), receipt.get("headers") or {}
    except urllib.error.HTTPError as error:
        status, headers, receipt = error.code, error.headers or {}, {}
        error.close()
    headers = {str(k).lower(): str(v) for k, v in headers.items()} if hasattr(headers, "items") else {}
    rates = {k: v for k, v in headers.items()
             if k in {"x-ratelimit-limit", "x-ratelimit-remaining", "x-ratelimit-reset"}
             and re.fullmatch(r"[0-9]{1,14}", v)}
    if status == 429 or rates.get("x-ratelimit-remaining") == "0":
        now = time.time()
        delay = _cooldown({**rates, "retry-after": str(headers.get("retry-after", ""))}, provider, now)
        tmp = path.with_suffix("." + uuid.uuid4().hex + ".tmp")
        try:
            tmp.write_text(json.dumps({"until": now + delay, "headers": rates}))
            tmp.replace(path)
        finally:
            tmp.unlink(missing_ok=True)
    if status != 200:
        return {"error": True, "status": status}
    return {"status": status, "headers": rates, "photos": candidates(provider, receipt["body"], topic)}


def search(api, topic):
    """One broker request per uncached provider/query. Never retry a failed request here."""
    topic = " ".join(topic.split())
    if not topic or len(topic.encode("utf-16-le")) > 200:
        return []
    results = []
    for provider, origin in ORIGINS.items():
        try:
            key = "stock-v1|" + provider + "|" + topic.casefold()
            cached = api.cache_fetch(key, lambda: _fetch(api, provider, topic))
        except (OSError, ValueError, TypeError, KeyError, AttributeError, OverflowError):
            continue
        if not isinstance(cached, dict) or "status" not in cached:
            continue
        # Do not let a paused stock provider block unrelated topics. Respect
        # the initial 429, then skip the provider without sending a request.
        if cached.get("cooldown"):
            continue
        if cached["status"] in (429, 503):
            error = api.ImageServiceError(cached["status"], origin)
            error.code = cached["status"]
            raise error
        results.extend(cached.get("photos", []))
    return results
