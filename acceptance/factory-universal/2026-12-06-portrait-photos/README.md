# Portrait photograph priority

The output remains a 1080 × 1920 MP4. The worker ranks eligible photographs by scene evidence first and uses portrait orientation and fit as the tiebreaker. The assignment preserves an earlier best candidate when another suitable photo is free. The renderer fits the full photo and retains its proportions, captions and credits.

The previous public 30-second Ukrainian checkout example used six landscape originals. An early portrait candidate selected four portrait pictures, and frame review discovered that one was a scale. The released candidate excludes scale-only checkout photographs and gives an explicit barcode scanning photograph priority over a checkout overview.

The final staged job `93dc7eaf-04a4-4149-9cb0-02c17081f28c` rendered 900 frames at exactly 30 seconds. Three of its six originals are portrait and three are landscape. All six midpoints were reviewed. The opening shows an actual barcode scan, the payment shots show the terminals, and the final two views show checkout equipment. Full decode, photo provenance and the renderer gates passed. MP4 SHA-256 `394794ff5482f78b84f173bcfb7b4e7502c16414aa25e478f0c0614cb9554a0f`. Listening approval remains pending.

Application commit `6900687` passed the built-runtime application, alignment and real FFmpeg checks. The application was recreated with an empty factory queue. All eleven running application files matched the checkout and the health endpoint confirmed service startup.

Public job `66be83ad-7b6c-4233-93ff-5e660ffb5a54` appeared as ready in My videos and its 1080 × 1920 MP4 matched the inspected staged MP4 byte for byte. It used the cached selected Ukrainian voice with zero new synthesis sends. Manifest and credits returned HTTP 200. The MP4 endpoint returned HTTP 206 with the requested 1,024-byte range.
