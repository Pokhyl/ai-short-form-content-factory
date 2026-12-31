# Batch production and image search, 31 December 2026

The initial batch release `0e6ba60` ran at [Studio](https://studio.hodor.com.pl/). The server and local checkout matched the delivery branch. Its image was `sha256:7501946c763cb00f0fd4c5e3117da84a6dd4adfce5322bf97bb304bf5b326eec`. Only the app was recreated after an idle check. The 17 deployed Python hashes and HTML hash matched the source checkout. Health and voice readiness passed. No provider settings, identity, quota configuration or shared services were changed.

## Diagnosis

Public job `8f1fde2b-9c13-4f14-a4fe-54f9b999a78c` stopped during visual planning before a voice request. Several possible opening facts failed after the first shot. The previous Commons-only setting bypassed the existing Pexels and Pixabay integrations. Turning them on for general topics does not establish that a generic image of space depicts a specific astronomical object. The revised scientific planner searches for telescope photographs using entity-linked references, language editions, galleries and verified prior file IDs, and can illustrate physical processes from cited source text. It never accepts a past license or score as current proof.

Both retained photo providers returned HTTP 200 on the gateway check. Openverse returned 403 and is not an active provider. Staging control `3d7c6451-0743-4bbf-9cd8-77c18f72374c` rendered Waterfall in English with five Pixabay images and one Pexels image. Its six midpoints showed waterfalls. The Ukrainian 45-second staging control `ec165bb4-18ec-4efc-a893-cb43b9c3d556` used six telescope images and four labelled diagrams. The assistant reviewed the recording and all ten shot midpoints. The two diagnostics used the pre-queue build.

## Public verification

Chrome at 390 × 844 loaded Studio in Russian with the batch form selected. The [submission record](factory-queue.json) shows a TXT import of three lines including a duplicate, two normalized topics, HTTP 202 and the saved series reopened after refresh. The browser then closed. The server processed the two jobs sequentially. A partial archive returned while the second job ran contained the summary, MP4, subtitles, credits and manifest for the first item. The first public video matched the staging MP4 byte for byte and reused the completed speech without another synthesis request.

[Read-only browser verification](queue-live.json) checked the older public universe MP4, subtitle export, range request, playback across a refresh and seeking. It found no page errors or horizontal overflow. The queue checks covered validation, the 20-topic boundary, 32-job cap, concurrent submission replay, job deduplication, rollback, restart with uncertain voice state, a worker exception followed by two successful jobs, and a partial ZIP. All eight queue tests, 25 reliability tests, application checks, alignment tests and the real FFmpeg test passed. The application checks also passed in the deployed container.

The [first complete archive](first-zip.json) contained two independently playable 45-second 1080 × 1920 videos. Both had 1,350 frames. The first contained six telescope photographs and four diagrams. The second used six images from each of Commons, Pexels and Pixabay. The SRT files reconstructed the complete scripts. The MP4 hashes matched their manifests. The assistant reviewed both recordings and all 28 shot midpoints. The second video showed an abstract wallpaper at shot 13 and an ordinary daytime rainbow while the narrator described a moonbow at shot 16. The original jobs and their evidence are preserved.

## Visual review follow-up

Application commit `a7cb32f` checks abstract wallpaper and reproduction metadata even on cached search results. The planner can now reserve a photograph for a specific phrase and place that verified photo on its actual subtitle inside the same source sentence. The first detailed rule covers moonbows in four languages. The planner requires a Commons identity, explicit subject metadata and the pixel check for a moonlit rainbow.

Staged control `d8b4f231-b42a-4b8f-82d9-7ebe7403b563` reused the recording. The assistant reviewed all 18 images. The lunar phrase appeared with a night photograph of the Cascade du Grand Pisaillas, but two other images showed flags. The release rejects symbols and product-name matches for natural phenomena while retaining a legitimate flag when the flag itself is the requested subject. All eight queue tests, 28 reliability checks, application checks, alignment tests and the real FFmpeg render passed with the revised code.

## Final deployment

After an idle check the app was recreated from image `sha256:ebe1365a7d52d632be2f7332dd0b60efb9a1ad2039094784fae4039071b8218d`. All 18 deployed file hashes matched the checkout at `a7cb32f`. Health, provider readiness and the deployed application checks passed.

The [new submission](recheck-queue.json) on the final release produced a [complete archive](zip-final.json) with two ready items. Both jobs reused measured audio without a provider send. The ledger stayed at 27,747 Chirp 3 HD and 3,101 WaveNet characters during the retest. Both videos played in Chrome. The first matched the previously inspected MP4 exactly. The assistant reviewed all 18 new rainbow midpoints. Shots 11 and 18 contain actual sky photographs, shot 13 shows a rainbow over mountains and shot 16 shows the sourced moonbow at the matching phrase. Shot 15 shows an atmospheric halo as context for color perception. These checks do not certify every image as a literal scientific illustration or record owner approval.

To verify a completed series while it is retained, run the following in a Chrome environment with Playwright and Python 3.11 or later. Choose new output paths for each run.

```sh
python3 factory_universal/batch_browser.py --batch a6e8908c-07f0-4b43-bfe7-f507884dc680 --receipt /tmp/studio-checked.json --zip /tmp/studio-checked.zip
```

The check reads the existing batch and downloads the ZIP. It does not submit a new job. Review the [batch API, retention and capacity limits](../../../factory_universal/README.md) before automating further production.
