# Studio reliability and voice checks, 31 December 2026

## What broke

The public requests `cd89f784-0268-4879-9286-3716ae65b067` and `180170a9-beaf-45ac-b563-7306482c2afd` stopped during visual planning before synthesis. A separate Google authorization failure blocked speech until the owner reconnected. Both problems needed independent checks. The old jobs are unchanged.

The Wikimedia API occasionally returned a search error inside an HTTP 200 response. Treating the response as an empty result could block discovery for a day. Commit `906ff16` distinguishes those errors and allows direct lookups when the search index is busy. Rate limits remain a stop condition. The origin question resolves to the article about the Big Bang. The planner uses actual source spans, chronological ordering and a combination of labelled telescope observations and diagrams.

The factory retains the selected Google voices. The existing PostgreSQL reservation now checks a locked monthly allowance before each send, with additional internal ceilings of 900,000 Chirp 3 HD and 3,600,000 WaveNet characters. If the allowance is absent, disabled or insufficient, no synthesis request goes out. Usage outside this ledger cannot be inferred. No paid fallback, model or subscription was added.

## Original request, Ukrainian, 45 seconds

The first trial `37e8aa7a-77cd-4d8f-8a50-7ce15fd9dee9` exposed image overlays. A later trial `20a35d11-3344-4a1b-b429-3478f1d0e3cb` retained a decimal pronunciation problem. Commit `ff7c04f` separates speech and caption forms for Ukrainian decimal quantities. Staged case `8e60339f-3101-485d-a41c-8b57d6498199` preserves “13,8” on screen. Assistant review of the recording confirmed “тринадцять цілих вісім десятих”. It used one new 43.728-second recording. Six telescope photographs and four diagrams illustrate the expansion, cooling, change from plasma to neutral gas and formation of galaxies. The second photograph includes the outline of its survey area. All ten shot midpoints were inspected.

The [Chrome submission](browser-public.json) on `ff7c04f` sent «Как образовалась вселенная» from the public Studio form. It returned HTTP 202 and job `a444bb18-e153-447e-b562-4353a8fcc508`. The output matched the reviewed example byte for byte. It used the existing recording and realigned retained recognition tokens, with zero new speech requests. The MP4 has 1,350 frames at 30 fps, 1080 × 1920, H.264 and AAC. All ten SRT cues reconstruct the script. The downloaded MP4 matched the manifest SHA-256 `d7cb48fa66160b401d4707aebf8d313ea5cc1b01f929bffd0432523a52ae501e`. A 1,024-byte range request returned HTTP 206 and exactly 1,024 bytes. [Playback in My videos](public-playback.json) continued across a list refresh and after seeking to 41 seconds. Chrome reported no page errors or horizontal overflow at 390 pixels.

## Other language checks

Early staged controls produced 450 frames for Photosynthesis in English (`1b54964a-5e33-4974-bf16-44daba0aaea5`) and 900 frames for Warszawa in Polish (`22f7665c-e50e-4ec1-8e86-3b7f59f84af3`). A generic final sentence in English and archive photos in a present-day Polish overview prompted further filtering. These two trials remain diagnostics. They do not establish final editorial quality in either language.

The first 60-second Russian Mars attempt `8c5f78cb-2f3e-4253-9193-9d8495c3dbb5` stopped before sending speech because of too few photos. The revised planet gallery and spacecraft file checks provided 24 unique photographs for `28503c23-1838-4bdf-98b5-d5586b55bb68`. All 24 midpoints were inspected. The 1,800-frame result passed technical checks, but WaveNet misread a comparison as a year. Commit `ac01010` spells out Russian multipliers and unambiguous century ranges. An eligible source script can be rechecked after pronunciation changes. An old duration and recording cannot be passed off as measurements of the new wording.

The retest `bfc1ca44-a2dc-4431-bbca-f36ad9a1a37a` used one new 58.632-second recording. Assistant review confirmed that “в 160 раз” and the range from the late 19th to the middle of the 20th century were read correctly. The visual review caught related shots 15 and 19. The two Commons files had distinct IDs, pixel hashes and slightly different framing of the same storm in Amazonis Planitia. One was a video preview. The [playback check on the intermediate build](browser-release.json) verified the existing public video. Commit `77d8b28` groups long matching sequence titles from the same creator despite different numeric file suffixes.

Case `3b985716-2cec-4b35-ac51-1fe3e50b303a` reused that corrected recording. The 24 midpoint frames and captions were inspected again. Shot 19 now differs from the storm in shot 15. Some shots use general views of Mars for quantities and historical comparisons. This is a staged test. No owner approval was recorded.

## Verification

The [result summary](results.json) reports measured durations, recognition coverage, provider sends, render gates and MP4 checksums. Every implementation hash from each listed manifest matched the corresponding Git tree. Both downloaded deliverables matched their server checksums and the text of each SRT reconstructed the respective narration captions.

All 19 offline reliability tests, the application checks, alignment checks and real FFmpeg checks passed in the runtime. Only the Studio app service was recreated, with no active jobs at the time. The deployed files for `77d8b28` matched all twelve implementation hashes and the HTML file. The final [read-only Chrome verification](browser-final.json) checked the original public video in My videos, its export links and uninterrupted playback across a refresh. Google reported READY. An immediate request to the proxy during app startup briefly returned HTTP 502, then the health check succeeded.

To run the read-only verification while the job remains available, run `python3 factory_universal/browser_regression.py --check-job a444bb18-e153-447e-b562-4353a8fcc508 --receipt /tmp/studio-read-only.json` in the Chrome QA environment with a new receipt path. The default 30-day video retention still applies.
