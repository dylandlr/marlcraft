# OpenRouter slot investigation

This run used seed 1253960804 with Keep Inventory enabled. It was stopped after testing the move from one shared OpenRouter slot to one slot per agent.

All three agents had rejoined by 3:58:46 PM CT. The new policy was active on all workers before the second timing window.

The live trace showed up to **3 concurrent OpenRouter requests** after all three agents rejoined. After the rollout, 24 requests completed or returned an error, with **0 in-flight budget rejections** and 0 requests using shared recovery.

The shared queue was originally added after OpenRouter rejected concurrent calls for exceeding the available in-flight budget. The replacement allows each worker one request and temporarily shares one slot after a budget rejection. A simulated rejection verified the fallback and return to independent slots.

## Model decision timing

| Agent | Complete replies before / after | Median queue before (s) | Median queue after (s) | Median request before (s) | Median request after (s) |
|---|---:|---:|---:|---:|---:|
| Sol | 29 / 7 | 3.405 | 0.005 | 1.703 | 2.363 |
| Gemini | 28 / 7 | 2.482 | 0.005 | 2.639 | 3.352 |
| Claude | 24 / 2 | 2.654 | 0.006 | 4.915 | 4.103 |

3 requests spanning the rolling restart were excluded from this comparison. Times use complete decision replies. Request time includes OpenRouter and network time. The windows have unequal lengths and different gameplay conditions.

The saved world, agent memories, raw logs, dashboard snapshot, 96 decision traces, and one spectator clip are in this archive.
