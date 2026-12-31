# Universal Video Factory

Topic and language → source-grounded vertical MP4 with the selected native voice, distinct photographs or labelled diagrams, aligned captions and cited sources.

Studio: https://studio.hodor.com.pl/ — no password.

## Advertising from a brief

Choose **Ad** for a single job or a batch, enter a name followed by a dash and a description, and choose the voice language and runtime. In a batch put each brief on its own line. Include the intended audience. Plain commands such as “Сделай рекламу приложения …” also activate this path in the default form. The history button restores the old text and settings without resubmitting. The dashboard distinguishes stopped jobs from requests that need more information.

For the API, use the existing jobs or batches endpoint with a topic like `Ad: City Basket — local produce delivery for busy families`. The 180-character bound includes the directive. Use the narration language for the description. Selected templates can handle other languages, including the Russian description of a Polish exam simulator in a Ukrainian ad. Free-form translation is limited. The shared history is public. Do not include private material.

The worker uses the supplied brief, authored templates, local illustrations and the configured voice. It skips Wiki, stock images and external text generation. It supports advertising for a named product, an app, a business automation service and a Polish-language exam simulator. The optional copy comes from these templates. It is not a custom design or a verified demonstration of product functions. No screenshots, customer statistics or price information are inferred. Inspect the finished copy and media before publishing.

The producer draws and verifies the artwork before each voice request, then uses the existing monthly budget check, original voice, alignment, subtitle and render checks. When measured speech is outside the runtime window, only a new text may be attempted, with at most three recordings. A matching completed ad can reuse cached audio after verifying the current product, script, narration language, duration and recording hash. Unclear briefs can require more detail. Automation clients can identify the output by `script_mode` equal to `user brief advertisement` and media provider `studio artwork`. Run `python3 promo_checks.py` in the mounted runtime for offline tests.

## Video factory

Open [Studio](https://studio.hodor.com.pl/) and paste one topic per line or import a UTF-8 text file. Batch is the default. Choose a shared narration language and duration, then start the batch. Studio removes blank lines and repeated topics and accepts 2–20 distinct topics of 3–180 characters. The single-video button still accepts one topic. The interface supports English and Russian separately from the four narration languages.

Each batch gets a stable link in the form `/#batch={id}`. The batch picker shows the most recent 20 series. The worker continues when the tab closes. Each item has its own queue position, processing stage, playback and export links. The ZIP button is available after the first completed video. A ZIP contains a status summary and one numbered directory per completed item with the MP4, SRT, credits and manifest. Download again after the remaining items finish. Exports follow the existing retention limits. This installation is public and the history is shared.

### Automation

Send a JSON request to `POST /api/batches`. The client can assign a fresh UUID as `request_id`. Keep it for retries of that submission, including a lost HTTP response.

```json
{
  "topics": ["Как образуются нейтронные звезды", "Веселка"],
  "language": "uk",
  "duration_s": 45,
  "request_id": "d01c4a31-9df5-462c-8a73-e91057dd732c"
}
```

A successful HTTP 202 response includes `id`, ordered `job_ids` and the number of already active items that were reused. Retrying the same payload and UUID returns the existing series. Changing the ordered topics or settings under that UUID returns 409. Get summaries at `GET /api/batches`, item progress at `GET /api/batches/{id}` and the ZIP at `GET /api/batches/{id}/archive`. Wait until `active_count` reaches zero and check `ready_count` and `failed_count` for completeness. The archive endpoint returns 409 if no export is ready.

Studio performs admission in one SQLite transaction. All submissions share one worker and at most 32 queued or running jobs. An identical active request with the same language, duration and origin uses the existing job. A 429 with code `QUEUE_FULL` means the request would exceed this bound and nothing was inserted. Disk space, voice credentials and quota checks still apply. The free character allowance is checked before each new synthesis, so admission is no guarantee that every topic will complete. Each unsuccessful item retains its own history. After a restart the worker continues queued jobs and marks a previously running job interrupted to prevent uncertain sends from being replayed.

### Image sources

Each completed video shows the providers actually selected. Pexels and Pixabay supply photographs for eligible general topics through the existing credential broker. Each gets at most one stock query with up to eight results per job. Cached results last up to 24 hours. An exhausted provider is skipped during its cooldown. Both stock providers retain their own attribution and license links. Names of people, identified places, scientific telescope subjects and specialized storyboards have stricter matching rules. For these, generic stock is excluded. No new credentials are required.

For a matching Wikidata subject, the planner can also consult a linked English article revision, specialized Commons categories and the Commons IDs of previously verified photographs. Licensing, scene suitability and pixels are checked for the new job. Supported physical processes can use original labelled source-linked diagrams. A failed match can still stop a topic before synthesis. No unrelated or duplicate filler is inserted.

Run `python3 queue_checks.py` from the mounted source directory inside the runtime. These checks use a temporary database and a loopback HTTP server. The read-only `batch_browser.py` verification takes an existing finished batch UUID, a fresh receipt path and a new ZIP path. It opens the saved series in Chrome, downloads the ZIP and validates the media against its manifests.

## December 31 reliability update

Studio creates narrated MP4s using the existing four voices. A second upper bound inside the ledger transaction caps factory spending at 90% of the recorded free character allowance, at most 900,000 Chirp 3 HD and 3,600,000 WaveNet characters per month. A missing, disabled or exhausted budget stops a send. The ledger only sees usage reserved through this project. Any other use of the same billing account needs to be accounted for separately. The [Google pricing page](https://cloud.google.com/text-to-speech/pricing) lists the free allowances and the charges above them.

A transient Wikimedia JSON error is no longer treated as an empty search result for a day. Direct page and category lookups can still supply licensed images if the search index is busy. Rate limits remain a stop condition. The worker first tries a less dense layout with the same facts, then considers a different narration. It verifies all images before requesting speech, checks each actual recording and refuses to repeat an uncertain send.

The new vertical layout shows synchronized phrases. For Ukrainian tenths of a million or billion, Russian comparisons and explicit century ranges, the spoken text can differ from the printed numerals. The cache and alignment use the spoken text. Captions, subtitles and citations keep the source notation. When a shorter phrase cannot be aligned with the actual recording, the full sentence remains visible. New videos have a UTF-8 SRT companion at `/api/jobs/{id}/captions`. Full attribution is embedded in the MP4 and available in the credits download. Matching cached audio can reuse a previous job's ASR tokens after validation and realignment to the current script.

Run `python3 reliability_checks.py` from the mounted source directory in the runtime alongside the existing checks. It is an offline regression suite. The operating release and the tested cases are described in [the release notes](../docs/CODEX_START_HERE.md).

## Previous delivery history


Workflow software can use original labelled diagrams for shots where the worker cannot verify suitable licensed photographs. The worker requires a verified photograph for the opening caption and at least two verified photographs for the mixed storyboard. Hosting scenes supported by the cited source can show licensed server infrastructure with a visible, localized illustration label. The manifest identifies each diagram and its cited revision. [Release evidence](../acceptance/factory-universal/2026-12-02-mixed-scenes/README.md)

The public form creates a 60-second Ukrainian MP4 on the updated scene-selection pipeline. The volcano acceptance checked browser playback, the selected native voice, 1,800 frames, 24 photographs and credits. See [the long-scene release evidence](../acceptance/factory-universal/2026-11-23-long-scenes/README.md) for the named-location and insect-identity checks and the remaining quality limits.

The worker skips scripts with a verified out-of-window recording and uses the available synthesis attempts for new scripts. An earlier public 30-second paper-manufacturing test passed Chrome playback and frame inspection, with 12 distinct photographs, the selected English voice, synchronized captions and credits. See [the narration and pressing checks](../acceptance/factory-universal/2026-11-23-timing-and-scene-matching/README.md) and the [four-language duration matrix](../acceptance/factory-universal/2026-11-23-matrix-after-reconnect/README.md).

Earlier releases resolved verified split-title spellings and added scene checks for named historical dates and catalog identifiers. The unauthenticated browser request «супер нова» completed a 45-second Ukrainian MP4. Frame and caption review accepted astronomy and English plant biology. The Polish microscope result requires stronger visual grounding for named historical facts. See acceptance/factory-universal/2026-11-22-source-resolution/.

Owner listening approval remains pending. Inputs require an identifiable source and enough suitable licensed photos. A single exact alphanumeric identifier anywhere in a brief can resolve its subject through another Wikipedia edition and follow a published link to the selected language. Studio reports when source coverage is insufficient for the requested focus.

Local translation can use a verified English article for an identifier with no Ukrainian or Russian edition. It can also search English Wikipedia with a locally translated Ukrainian brief. The article revision must cover the translated search terms and the script must cover the original scope. A translated beat carries both the original sentence and its translated text, plus the article revision. The normal image, voice and render gates apply.

The search keeps explicit manufacturing intent when translating a brief. If Wikipedia search cannot produce a suitable translated plan, the existing SearXNG service can find up to six other English Wikipedia article titles. The worker reads those articles directly through Wikipedia and verifies the pinned revision before planning. Search snippets do not enter the narration.

Install the pinned translation files with `python3 factory_universal/setup_models.py --translation` and include `factory_universal/compose.translation.yaml` after the base Compose file to enable the local models. Set `FACTORY_TRANSLATION_HOST_DIR` when using a custom installation directory. Studio runs both models locally from a read-only mount.

## Pipeline

1. Resolve a primary native-language Wikipedia article and Wikidata identity; preserve exact source spans and revision provenance.
2. Plan complete facts with source-linked biography objects, primary-topic context for other subjects and physical manufacturing stages. Compare feasible fact counts against completed native measurements, combining character counts with silent pronunciation estimates; keep production stages in causal order.
3. Search bounded Commons pools across the entire job: three broad queries, eight for long overviews or qualified natural and place scenes, twelve process queries or forty-eight source-linked queries, at most fifty candidates each. Long overviews also consider independently licensed files from the cited article revision. Cache source and search results for 24 hours.
4. Prefer 6/12/18/24 unique images before synthesis. If ordinary discovery cannot cover a scene, also check licensed files from the cited revision and the subject's Wikidata-linked Commons category, where available. When the verified pool cannot support the preferred layout, allow a lower shot count with at least two verified visuals per beat and at least one shot per five seconds on average. Reuse scores and pixel audits when their verification inputs match. Require metadata context, pinned local CLIP subject and genre screening, and crop and resize deduplication. Preserve the complete photograph on a solid matte.
5. Synthesize with the exact selected Google voice through the retained native credential gateway and PostgreSQL free-tier ledger. Exclude verified cached recordings outside the requested speech window before photo preparation. Try at most three distinct complete source-backed texts, stop on an ambiguous send, and preserve the selected recording's voice, pitch and speed.
6. Align the unchanged native recording using the existing media worker; render 1080×1920 H.264/AAC at 30 fps with exactly 450/900/1350/1800 frames, then fully decode and verify the result.

Manufacturing scenes can query a tool explicitly linked in the narrated source paragraph. Tool metadata can support a scene when it identifies the tool in use and its documented function matches the operation. Kiln firing and decoration have separate media queries and image checks. A repeat can prioritize photos from an earlier render with the same caption and source revision after refreshing their licensing metadata. Natural speech can fall up to 200 ms below the 90% coverage target, with exact video duration and the selected recording's playback speed preserved.

If the usual visual pool and article supplements cannot cover a manufacturing scene, the staged web-index fallback tries up to two scene queries. It extracts Commons filenames from SearXNG results, then retrieves original license and description metadata through Commons. These candidates pass the existing scene, photograph and duplicate checks before they can appear in an MP4.

No Gemini or paid model APIs. eSpeak is an internal duration estimate only and is never audible output.

| Language | Owner-selected voice |
|---|---|
| EN | en-US-Chirp3-HD-Algenib |
| PL | pl-PL-Chirp3-HD-Enceladus |
| RU | ru-RU-Wavenet-D |
| UK | uk-UA-Chirp3-HD-Enceladus |

Subject CLIP gates remain .24 positive/.015 margin; ASR .95 global/.85 per scene. Bounded CLIP caches retain 256 image vectors and 128 complete text batches. Real-image verification found zero score difference versus full encoder execution; repeated inputs avoid inference. See visual_cache_checks.py and the dated evidence.

## Licenses and review

New adaptations use CC BY-SA 4.0. Compatible Commons media, including CC BY-SA 3.0/4.0, retain their original author/source/license/change notices. NC/ND/unknown media are rejected. MP4 tags embed full attribution; credits.txt and credits.json accompany the output, with /api/jobs/{id}/credits available in Studio. The manifest records sources, licenses, hashes, voice receipts, alignment and renderer gates.

Reviewed examples are subject to the same retention period as other videos. Old tests and failures remain in history. Assistant frame inspection and automated checks do not constitute owner listening approval.

## Operation

The active checkout at `/opt/factory-universal` uses both `factory_universal/compose.yaml` and `factory_universal/compose.translation.yaml` for the app service. Delivery branch: codex/factory-universal-20261112. Read docs/CODEX_START_HERE.md and root AGENTS.md before work. Existing server credentials/settings remain retained; never print or commit them or modify shared services.

One worker, 900-second deadline, 2-GiB owned output limit including ASR/reviews, 512-MiB cache, 30-day retention and a 2-GiB free-disk reserve. Cleanup selects exact factory SQLite-owned UUID directories. No global Docker prune or unrelated-file removal. Image GET 503 permits two delayed retries; 429 and ambiguous native sends are never blindly replayed.

Run runtime checks with:

```sh
docker compose -f factory_universal/compose.yaml run --rm --no-deps -T app python3 - <factory_universal/checks.py
```

Run alignment_checks.py and renderer_checks.py when relevant. visual_cache_checks.py accepts --images and --receipt for local real-image encoder-equivalence checks. stage_outputs.py exercises the normal worker from a staged image; its receipt is immutable and never replayed. preflight_outputs.py is image-only. review_outputs.py collects existing outputs and actual midpoint frames without creating jobs or synthesis.

Before deployment verify no active jobs, publish source/evidence and recreate only app with --no-deps. Verify the running image, implementation hashes, public routes and a normal public create-to-ready flow. Preserve the owner-rejected historical IDs and their review decisions.

Browser QA uses the existing Chrome installation in an isolated headless context, without credentials. Install the optional pinned requirements in a project-local environment and run browser_regression.py --receipt /absolute/path/result.json. Add `--check-job UUID` to validate an existing ready user video with SRT captions. This read-only check opens its video, tests seeking, checks the range response, fetches credits and reconstructs the script from the SRT file. It cannot be combined with a submission. The default is read-only; --submit-topic explicitly creates one recorded job with --language and --duration. Existing receipts are never replayed. The check covers default/user and example views, continuous video playback across refresh, mobile overflow, JavaScript errors and retained form selections.
