# Web search for manufacturing photos

The staged worker can supplement an insufficient manufacturing photo pool with filenames found through the existing SearXNG service. It resolves the files through Commons and uses the same placement, license, metadata, photographic screening and visual matching checks as native Commons results. Indexed excerpts and thumbnail URLs are unused. The final candidate limits the supplement to two queries across all script alternatives for a job.

## Live discovery probes

- The runtime query `glass blowing furnace` resolved three licensed Commons files. Two depict historic artwork. The third shows a public glassblowing demonstration in an electric furnace. It can illustrate that technique, with scope determined by the narrated operation. [Demonstration file](https://commons.wikimedia.org/wiki/File:Glass-blowing_in_Electric_Furnace.jpg)
- The probes `paper mill machinery`, `sawmill sawing logs` and `boatbuilding shipyard hull assembly` returned no licensed photos through this route. Some upstream search engines reported limits or access challenges.
- Independent web discovery also found archival plate-glass furnace work and a recent photo of glassware leaving an annealing lehr. Each illustrates a particular object, operation and era. They are research evidence only and have not been added to a job or embedded in the factory. [Plate-glass furnace](https://commons.wikimedia.org/wiki/File:Pittsburgh_Plate_Glass_Company_workers_prepare_to_remove_molten_glass_from_oven_for_pouring.jpg), [Blenko annealing lehr](https://commons.wikimedia.org/wiki/File:Blenko_glassware_on_cool_end_of_lehr.jpg)
- US EPA material describes an industrial sequence from batch preparation to forming and annealing. The shipyard's own material documents carpentry and other work in Gdańsk. n8n's documentation describes how workflows join nodes to automate a process. These sources were verified during research. The candidate changes photo discovery. Narration sources still follow the Wikipedia resolver. [EPA AP-42](https://www.epa.gov/sites/default/files/2020-10/documents/c11s15.pdf), [Sunreef manufacturing hub](https://sunreef-yachts.com/en/news/sunreef-yachts-a-continuous-growth/), [n8n workflows](https://docs.n8n.io/build/understand-workflows.md)

## Runtime checks

`factory_universal/checks.py` passed after the final change in the application runtime. The checks cover valid file URLs, duplicate filenames, rejected external and malformed links, and the two-query fallback boundary across script alternatives.

## Staged worker results

The initial worker candidate used the photo fallback once per attempted script. The final candidate applies the limit across the entire job.

| Topic | Language | Duration | Job | Result |
|---|---|---:|---|---|
| Виробництво скла | UK | 30 s | `b171628c-cafb-4594-a832-3847e4e6287a` | Insufficient scene-matched photos. No synthesis attempts. |
| Paper manufacturing | EN | 30 s | `0884fbe9-f9fe-4af7-9690-9ed72734dddd` | Compared paper with papyrus and selected unrelated detail about additives. Algenib measured 22.656, 13.464 and 14.976 s. |
| Latarnia morska w Gdańsku Nowym Porcie | PL | 15 s | `ab5204ba-5bfa-42fb-881e-edf21a5393be` | Enceladus measured 12.888, 15.696 and 15.768 s. All three fell outside the allowed interval. |

The staged run produced no MP4s. Job and review receipts are stored on the server under `/tmp/factory-web-index.8QewxL`. Studio remained on the previous release.

## Process article discovery

The English manufacturing search now includes the object followed by `making` within the existing query budget. The same rule applies to English lookups through the translation path. In the runtime probe, it selected [Papermaking revision 1388334359](https://en.wikipedia.org/w/index.php?oldid=1388334359) and [Glass production revision 1386875697](https://en.wikipedia.org/w/index.php?oldid=1386875697). The planner returned five operation scenes for each. The Ukrainian glass probe still had no usable script from its Ukrainian sources. The live source probe performed no speech synthesis.

The final candidate rendered English papermaking job `70124920-6479-42af-abc2-278acceadb47` with 900 frames, 30.000 seconds and the selected Algenib voice. The reviewer inspected all 12 midpoint frames. Visual acceptance failed. Hand papermaking appears under the tissue machine caption, hand moulds appear under the retention-agent caption, and sheet cutters appear under the caption about an industrial winder slitting paper reels. Two frames show the same machine from different angles. The technical result does not establish that the updated source or photo selection is ready for deployment.

English glass job `c2768d32-0198-4b33-b36c-5a08336c0f72` exhausted its scene-planning alternatives before synthesis. It produced no MP4 and incurred no voice attempts. The final worker and review receipts are under `/tmp/factory-web-limit.HDRPWc`. This candidate was not deployed.
