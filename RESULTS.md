# MDArena CI Results

Ledger of GitHub Actions runs (free tier: oracle agent, verification off).

| Date (UTC) | Run | Task(s) | Conclusion | Trials | Notes | URL |
|---|---:|---|---|---|---|---|
| 2026-12-31 | 52850790460 | 02_conc_diff_sys_traj | failure | 0 ok / 0 err | Image built OK (~40 min, 11.8 GB) but Harbor preflight exited 1: missing CLAUDE_CODE_OAUTH_TOKEN [verifier.env] | https://github.com/hamadazakariah/MDArena/actions/runs/52850790460 |
| 2026-12-31 | 52871174899 | 02_conc_diff_sys_traj | success | 1 ok / 0 err | Build ~29 min, trial ~19 s; final_answer: these two trajectories CANNOT be concatenated (5105 vs 47411 atoms), no traj_combined.xtc | https://github.com/hamadazakariah/MDArena/actions/runs/52871174899 |
