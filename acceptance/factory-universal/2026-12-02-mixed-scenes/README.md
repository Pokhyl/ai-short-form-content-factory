# Photograph selection and diagram coverage

In the workflow-software fallback, the worker verifies photographs for individual shots and fills remaining positions with distinct diagrams supported by the cited source revision. A storyboard needs at least one verified photograph. A verified hosting scene may use a licensed photograph of server racks with an on-screen illustration label in the output language.

The staged Ukrainian 45-second “n8n автоматизация для фирм” job `4c0ea6d3-bffc-4d01-8509-63b352f3de2c` decoded completely and passed the renderer gates at exactly 1,350 frames. It used the selected Ukrainian voice `uk-UA-Chirp3-HD-Enceladus`. All nine actual midpoints were inspected. Shots 6 and 7 show two different, fully framed photographs of server infrastructure with Ukrainian illustration labels and their media credits. Seven other shots show source-linked diagrams with the “СХЕМА” label. The photos illustrate the hosting scene without identifying the facilities as n8n-owned. Captions were visible in all nine shots. MP4 SHA-256 `ea8531c653c01d7746fd972c710bcd6c9db9a982185cb18bcfa3bca2ecf43e04`.

The test preserves the earlier failed IDs. Owner listening approval is pending.

## Photo-only control

The staged English 30-second “Paper manufacturing” job `675e7bed-41ec-492c-ae57-cd6922ec3af4` passed the same audit with 900 frames, 12 different photographs, zero diagrams and the selected voice `en-US-Chirp3-HD-Algenib`. All 12 actual midpoints were inspected, including the paper screens, presses and drying sheets. MP4 SHA-256 `e8ace530dd3d683cb621208e51a31d6ab1b330896be3a5d634eebaa59d584900`.

## Deployment

Application commit `8990a4f` passed `checks.py`, `alignment_checks.py` and `renderer_checks.py` in the built runtime. The factory queue was empty when the app service was recreated. The ten application file hashes in the running container matched the server checkout, and the public health endpoint returned healthy.

The public Ukrainian 45-second n8n job `ff07cdbd-200f-41ab-ba58-c659764c4041` reached ready and matched the staged, frame-reviewed MP4 by SHA-256. The public manifest and credits returned HTTP 200. The video endpoint returned HTTP 206 with the requested 1,024-byte range. The public manifest confirmed 1080×1920, exactly 1,350 frames, two photographs, seven diagrams and the selected Ukrainian voice. Listening approval is pending.
