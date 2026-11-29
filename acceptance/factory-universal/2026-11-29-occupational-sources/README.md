# Independent occupational text source

The factory can resolve English occupational-duty briefs through the official Occupational Outlook Handbook. An exact, unambiguous entry in the handbook's A–Z index selects the official profile. Only text from the duties section enters the scenario. The existing source resolver handles requests outside this route. The handbook identifies its original text as public domain. [BLS disclaimer](https://www.bls.gov/ooh/about/disclaimer.htm)

The adapter uses a fixed HTTPS host, bounded reads and local parsing. It records the source URL, agency, reuse terms and SHA-256 of the extracted text. Each narrated passage must match its offsets in the retrieved text. BLS images are outside this source route. The image pipeline still verifies individual Commons photographs and their licenses.

The live source probe built plans at 15 and 30 seconds for woodworkers, photographers, bakers, electricians and jewelers. The first normal-worker job for woodworkers `784a540c-dc1f-46fa-8b3a-3816d5670310` rendered at 15.000 seconds and 450 frames. Visual review rejected it. The cutting and measuring caption accompanied photographs of staining and a person wearing an apron. The first bake-production job `9c00bc85-eb81-4093-86b1-f0847aeb76d4` found no complete supported scene set and stopped before synthesis.

The follow-up requires descriptions for occupational photos to support a captioned physical step where a supported action is explicit. Search and the existing pixel verifier receive the corresponding activity. The runtime suite passed, including tests for an apron portrait in a cutting scene, matched cutting imagery and BLS provenance.

The initial candidate's Russian Mars control `3c23e08e-098b-493f-a8b0-ced2c1a11216` reached ready through the existing Wikipedia path. It did not exercise the government-source adapter. The initial worker and review receipts are under `/tmp/factory-occupations.m23H03`.

The next woodworker run still admitted one archive image whose metadata mentioned industry activity in the company history. Admission now uses the file title and the first descriptive sentence. The follow-up `81ff9b7a-946a-42f1-99e8-392eb05949bf` rendered 450 frames with six reviewed photographs. Its work scene shows carving, shaping and marking a part against a tape measure. The opening is woodworking context and does not depict every material and product named. The BLS text author and public-domain attribution appear in the credits.

The 30-second bakery retest `ed060abc-ce3e-4d9a-b3bb-10665bc8c9b5` reached synthesis with a 7.728-second alternate script. A follow-up extends the existing pre-synthesis duration guard to occupational sources. Bakery job `1f6ea0e3-b39e-4536-81dd-92183a27fafc` then stopped before synthesis with no MP4. A further fallback can try a Wikipedia source for the same named occupation if the official source cannot supply a complete illustrated script and the job has no voice attempts.

The final 30-second bakery job `4d80df81-d7be-4106-9b5f-f2528b9f1a11` still produced no MP4 and made no synthesis attempt. The runtime regression test verifies that the alternate source is tried on a scene-capacity failure and skipped when a narration attempt is already recorded. Final woodworker job `d31da0da-1b92-46f8-83f0-df3f1956e691` is byte-identical to the inspected 15-second MP4. Every beat carries the hash recorded for the BLS text.

The electrician fallback case `151a0ba2-0c70-4514-a816-40f33afcb492` rendered 450 frames using Wikipedia. Inspection found generic electrical work photos under a claim about UK qualifications. The follow-up screens qualification and compensation material from duties-only fallback scripts, applies occupational scene checks to that fallback and rejects previously measured scripts with the same scope problem.

The follow-up electrician job `8826a982-ac27-4a6b-9b4b-b825bc4f8c39` sourced its illustrated narration from BLS and reached the selected native voice. The three complete recordings were 12.624 s, 15.336 s and 16.704 s. None fell inside the 15-second delivery window, so the worker produced no MP4.

The final woodworker control `186a3356-aa8f-4885-bb75-209dba399dc7` was byte-identical to the six-shot MP4 reviewed after the caption-matching correction. The runtime suite passed. Final worker and review receipts are under `/tmp/factory-duty-scope.OLaeFD`. The occupational source candidate remains staged. The running Studio code matches release `707b757`.
