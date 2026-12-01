# November 30 Studio release acceptance

The normal worker was run with the deployed application image `8cb0ca1`. Its runtime checks passed. The cases supplement the PL15 lighthouse and EN15 electrician and EN30 paper manufacturing results from the [release evidence](../2026-11-30-alternate-scripts/README.md). Durations are paired with different topics and languages across the matrix.

## Russian at 45 seconds

Job `dbec8625-b353-46d5-b52b-a91087f1914c` rendered «Марс» at 45.000 seconds, 1,350 frames and 18 unique photos. The manifest records `ru-RU-Wavenet-D`. The output hash, full decode, image provenance and renderer gates passed. All 18 midpoint frames and their captions were inspected. Planet and terrain views provide context for captions about brightness, atmospheric pressure and the length of the Martian year. No listening approval was performed.

## Photo allocation candidate

The worker previously selected shots in order of constraint priority but reserved photos using the order in which the shots appear in the video. The update uses the remaining shots in the actual verification order when reserving photographs for a stricter scene. The runtime regression passed.

## Ukrainian at 60 seconds

Job `99231d75-7fb8-4db8-878a-5a65f4e2e282` rendered «Вулкан» at 60.000 seconds, 1,800 frames and 24 technically distinct photographs with `uk-UA-Chirp3-HD-Enceladus`. All 24 midpoint frames and their captions were inspected. The last beat about explosive volcanic activity included views of a quiet volcano and three similar Pichincha panoramas. The output passed runtime checks and failed frame acceptance.

The follow-up gives captions about explosions the existing eruption constraint in scenes about volcanoes. It requires direct evidence from the photo title or opening description for eruption shots. Broad category labels and historical background in a later description sentence do not establish that the photograph depicts an eruption.

The first follow-up `9b9dad25-f30d-4541-b0b9-1fa6000804c5` removed the quiet panoramas and rendered a frame-exact MP4. Review still found an effusive lava fountain during the caption describing explosions. The next candidate distinguishes explosive activity from other eruption imagery in metadata and pixel verification.

The next output `2c22ecc6-c38c-47bb-b13c-c672e7f184ab` showed ash plumes in the explosive scene, but the frame review found two false-color ash data products in the preceding scene. The follow-up rejects explicitly identified volcanic data products and files whose description supplies only a date. Natural-color satellite and field photographs remain eligible.

The following output `b71675a7-2366-4c4d-90c4-f88742c8ea13` still admitted a different Commons file for the same ash-height visualization. Its description disclosed a layer superimposed on a natural-color image. The final candidate excludes that class of data overlay.

The final staged job `3ff3d2ab-8a1f-4a4d-bc87-05bf925cb1f6` passed the runtime checks and actual frame review. It rendered 1,800 frames at 60.000 seconds, with 24 distinct sources and the selected Ukrainian voice. The final sequence shows ash plumes from explosive eruptions. Some shots are satellite views and the overview uses more than one view of the same eruption. The photographs illustrate the narrated processes as a group. The test did not verify every named eruption type independently. Owner listening remains pending.

The EN30 paper manufacturing control `06a15ae7-7457-4349-96f5-d379365fa4d3` rendered 900 frames on the corrected allocation. All 12 midpoint frames and their captions were inspected. The drainage shots show paper moulds and screening materials, the pressing shots show equipment or work in progress, and the final shots show drying sheets.

## Previously blocked topics

- EN30 `Glass manufacturing`, job `70d5d58f-db46-400c-8ba9-0ba64973ebde`. The updated reservation order did not recover enough photographs. The worker exhausted 20 alternatives before synthesis. Rejections included container inspection, float glass equipment, glass cooling and unrelated material behavior.
- UK45 `n8n автоматизация для фирм`, job `f041c45f-a6a3-4ecb-b3c7-e71a2d5ef2fd`. The translated introductory narration was available. None of the 16 checked candidates provided an acceptable photograph of the named subject for that opening. The job stopped before synthesis.
- UK45 `работа на производстве яхт`, job `351f252c-bf1e-4811-83bf-b4205183f9a0`. The English search returned articles about particular yacht brands, models and the general concept. Their translated excerpts did not support the requested account of work in production. The Cyrillic scope check also tokenizes the Russian request and its equivalent Ukrainian request differently. This is a separate limitation for translated briefs. The job stopped at research with zero synthesis attempts.

## December 1 deployment

Application commit `e2dd694` passed runtime, alignment and real FFmpeg checks. The deploy script checked for an empty queue, recreated the factory app container and verified nine application file hashes against the checkout. The first public health probe returned 502 during startup. The retry returned 200.

New public job `1d263a40-64e9-4d4b-b491-12fa19858d98` rendered the Ukrainian 60-second response with 1,800 frames and 24 distinct assets. Its SHA-256 `7ed07311728c1f3b3ec37ac303ed4b62a7a95c3fea69f50d15a6df515e0fca8a` matches the inspected final staged MP4. The manifest and credits returned HTTP 200. The video byte range returned HTTP 206 and exactly 1024 bytes. The cached narration required zero new synthesis sends.

The representative matrix covers four languages and four duration settings across the two releases. It does not cover every language-duration pairing. These checks do not establish accepted output for the blocked technology and manufacturing topics or the earlier 30-second bakery case.
