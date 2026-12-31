"""Read-only public batch check in Chrome, with validation of the actual ZIP members."""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import uuid
import zipfile

from playwright.sync_api import sync_playwright


def validate_archive(path, bid, jobs):
    videos = []
    with zipfile.ZipFile(path) as archive:
        assert archive.testzip() is None
        summary = json.loads(archive.read("summary.json"))
        assert summary["id"] == bid
        assert [(j["id"],j["status"]) for j in summary["jobs"]] == [(j["id"],j["status"]) for j in jobs]
        expected = {"summary.json"}
        for n, job in enumerate(jobs, 1):
            if job["status"] != "ready":
                continue
            manifest_path, = [name for name in archive.namelist()
                              if name.startswith(f"{n:02} - ") and name.endswith("/universal-manifest.json")]
            base = manifest_path.rsplit("/", 1)[0] + "/"
            expected.update(base + f for f in ("universal-manifest.json","video.mp4","credits.txt","captions.srt"))
            m = json.loads(archive.read(manifest_path))
            assert m["job_id"] == job["id"] and m["topic"] == job["topic"] and m["language"] == job["language"]
            r = m["render"]
            assert r["qa_passed"] and (r["width"],r["height"]) == (1080,1920)
            assert r["frame_count"] == 30 * job["duration_s"] and r["duration_ms"] == job["duration_s"] * 1000
            assert m["audit"]["full_decode"] and m["audit"]["all_visuals_verified"]
            assert len(m["visuals"]) == len(set(v["asset_sha256"] for v in m["visuals"]))
            with archive.open(base+"video.mp4") as mp4:
                assert hashlib.file_digest(mp4, "sha256").hexdigest() == r["sha256"]
            assert archive.read(base+"credits.txt").decode("utf-8").strip()
            cues = archive.read(base+"captions.srt").decode("utf-8").strip().split("\n\n")
            assert len(cues) == m["subtitle_count"]
            assert " ".join(c.split("\n",2)[2] for c in cues).split() == m["script"].split()
            videos.append(dict(id=job["id"], topic=job["topic"], language=job["language"],
                               frames=r["frame_count"], duration_ms=r["duration_ms"], sha256=r["sha256"],
                               cues=len(cues), providers=Counter(v["provider"] for v in m["visuals"]),
                               voice=m["narration"]["voice"], audio_ms=m["narration"]["audio_duration_ms"]))
        assert len(archive.namelist()) == len(expected) and set(archive.namelist()) == expected
    return videos


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base-url", default="https://studio.hodor.com.pl/")
    parser.add_argument("--batch", required=True, type=uuid.UUID)
    parser.add_argument("--receipt", required=True, type=Path)
    parser.add_argument("--zip", required=True, type=Path)
    args = parser.parse_args()
    bid = str(args.batch)
    if args.receipt.exists() or args.zip.exists():
        raise SystemExit("Use new receipt and download paths")
    args.receipt.parent.mkdir(parents=True,exist_ok=True)
    args.zip.parent.mkdir(parents=True,exist_ok=True)
    receipt = {"id":bid,"errors":[],"widths":{},"playback":[]}
    url = args.base_url.rstrip("/")+"/"
    with sync_playwright() as pw:
        browser = pw.chromium.launch(channel="chrome",headless=True)
        page = browser.new_page(viewport={"width":390,"height":844},locale="ru-RU",is_mobile=True,has_touch=True)
        page.on("pageerror", lambda e:receipt["errors"].append(str(e)))
        info = page.request.get(url+"api/batches/"+bid).json()
        assert info["id"] == bid and info["ready_count"] and not info["active_count"]
        assert page.goto(url+"#batch="+bid,wait_until="domcontentloaded").ok
        page.wait_for_selector("#archive")
        assert page.locator("#queueList button").count() == info["total"]
        assert page.locator("#batchPicker").input_value() == bid
        assert page.locator("#queueMetrics [data-part=ready]").get_attribute("data-total") == str(info["ready_count"])
        for width in [320,1440,390]:
            page.set_viewport_size({"width":width,"height":844})
            receipt["widths"][str(width)] = page.evaluate("document.documentElement.scrollWidth")
            assert receipt["widths"][str(width)] <= width
        page.locator("#queue").evaluate("q=>q.scrollIntoView()")
        page.screenshot(path=str(args.receipt.with_suffix(".png")))
        with page.expect_download(timeout=60000) as delivery:
            page.locator("#archive").click()
        delivery.value.save_as(args.zip)
        receipt["videos"] = validate_archive(args.zip,bid,info["jobs"])
        for record in receipt["videos"]:
            jid = record["id"]
            video = page.locator(f'article[data-job-id="{jid}"] video')
            video.scroll_into_view_if_needed()
            video.evaluate("async v=>{v.muted=true;await v.play()}")
            page.wait_for_function("id=>document.querySelector('[data-job-id=\"'+id+'\"] video').currentTime>1",arg=jid)
            state = video.evaluate("v=>{v.pause();return [v.videoWidth,v.videoHeight,v.duration,v.error?.message||null]}")
            assert state == [1080,1920,record["duration_ms"]/1000,None],state
            receipt["playback"].append(state)
        assert not receipt["errors"]
        browser.close()
    with args.zip.open("rb") as stream:
        receipt["archive_sha256"] = hashlib.file_digest(stream, "sha256").hexdigest()
    args.receipt.write_text(json.dumps(receipt,ensure_ascii=False,indent=2)+"\n")
    print(json.dumps(receipt,ensure_ascii=False))


if __name__ == "__main__":
    main()
