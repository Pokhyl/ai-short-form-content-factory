# Continuous manufacturing operations

The preceding paper video rendered at the requested length and failed frame review. Its captions identified a forming section and industrial reel slitting. The corresponding images showed manual sheet forming, paper moulds, a cup machine and sheet cutters. The previous equipment metadata rule promoted equipment it could identify, while the generic operation score still admitted these alternatives.

This candidate searches for the required operation at the narrower level whenever a caption explicitly names continuous web forming or reel slitting. A file title or description must support that operation before the photo can enter the existing ranking and pixel checks. Categories alone cannot supply that evidence. The fallback and previously used photos use the same admission rule. Generic manufacturing scenes retain their existing requirements.

Runtime checks passed. A direct replay of the previous video's metadata rejected all nine mismatches. Fixture checks also preserve a matching forming section, accept a coil slitting line for a steel-coil caption and reject a sheet cutter even when its category mentions roll slitting. The steel example is a metadata fixture.

The normal worker retested English papermaking at 30 seconds as job `c122e0e6-0c72-42bc-a06c-06546279736b`. It found six photos for each of two alternate scripts, both much shorter than requested. The selected voice measured 12.408 s and 7.416 s. The job produced no MP4. This exposed a duration guard that previously covered only translated manufacturing scripts. The follow-up applies the existing 75% pre-synthesis estimate threshold to manufacturing scripts in any language. A previously measured in-window plan can still be reused. A runtime regression test confirmed a 7.4-second estimate stops a 30-second job before the synthesis method is called.

Reevaluating both saved texts with the final code estimated 12.431 s and 8.870 s against the 22.500-second threshold. The probe made no synthesis calls.

| Normal-worker control | Result |
|---|---|
| Виробництво кераміки, UK30, `673f10fd-484e-40e8-9f1c-c9b7382b049d` | 30.000 s, 900 frames and six inspected midpoint photos. The opening uses Opishnia imagery. The wheel photos show the same workshop session and illustrate the technique. The final photos show firing while the caption also mentions glazing and painting. |
| Warszawa, PL15, `7d007433-ba5f-468d-b567-4f93b8a5393c` | 15.000 s, 450 frames and six inspected midpoint photos. The royal-election caption is accompanied by modern photographs of the city for geographic context. |

Worker and review receipts are under `/tmp/factory-process-context.7CByzM`. The controls ran before the duration guard was extended. Owner listening remains pending. Studio remains on the earlier production version.
