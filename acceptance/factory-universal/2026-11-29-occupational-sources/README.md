# Independent occupational text source

The factory can resolve English occupational-duty briefs through the official Occupational Outlook Handbook. An exact, unambiguous entry in the handbook's A–Z index selects the official profile. Only text from the duties section enters the scenario. The existing source resolver handles requests outside this route. The handbook identifies its original text as public domain. [BLS disclaimer](https://www.bls.gov/ooh/about/disclaimer.htm)

The adapter uses a fixed HTTPS host, bounded reads and local parsing. It records the source URL, agency, reuse terms and SHA-256 of the extracted text. Each narrated passage must match its offsets in the retrieved text. BLS images are outside this source route. The image pipeline still verifies individual Commons photographs and their licenses.

The live source probe built plans at 15 and 30 seconds for woodworkers, photographers, bakers, electricians and jewelers. The first normal-worker job for woodworkers `784a540c-dc1f-46fa-8b3a-3816d5670310` rendered at 15.000 seconds and 450 frames. Visual review rejected it. The cutting and measuring caption accompanied photographs of staining and a person wearing an apron. The first bake-production job `9c00bc85-eb81-4093-86b1-f0847aeb76d4` found no complete supported scene set and stopped before synthesis.

The follow-up requires descriptions for occupational photos to support a captioned physical step where a supported action is explicit. Search and the existing pixel verifier receive the corresponding activity. The runtime suite passed, including tests for an apron portrait in a cutting scene, matched cutting imagery and BLS provenance.

The initial candidate's Russian Mars control `3c23e08e-098b-493f-a8b0-ced2c1a11216` reached ready through the existing Wikipedia path. It did not exercise the government-source adapter. The initial worker and review receipts are under `/tmp/factory-occupations.m23H03`.
