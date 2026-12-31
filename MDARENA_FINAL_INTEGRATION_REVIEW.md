# MDArena — Final Integration Review (Tasks 13, 21, 22, 23)

**Date:** 2027-01-01 (work performed 2026-12-31)
**Scope:** read-only Git review, Phase-2 edge-case investigation, isolated branch preparation.
**Authorization boundary honored:** **no commit, no push, no CI dispatch** performed.
The isolated branch **ref** `grading-fixes-13-21-22-23` was created locally at `main`
(`d6cf999`) without switching the working tree.

---

## 0. PRE-PUSH SAFETY GATE — RESOLUTION (2027-01-01)

### BLOCKER 1 — Task 22 threshold: RESOLVED → exact numeric accuracy marked **NEEDS_REVIEW**

**Investigation findings (read-only):**
1. **Trusted reference correlation = −0.970** as a *reported* value in two committed
   in-repo sources: the original `tests/correctness/checks.py` comment ("Pearson
   correlation of -0.970 over the 1,636-frame trajectory") and `TODOS.md` #20
   ("correlation of 0.50 against the true 0.97"). The oracle computes it from the
   supplied `trajectory.xtc` via `solution/analyze_pca_tip_base.py`
   (`pearson_pc1_tip_base`). No committed `correlation_summary.txt` exists, and
   **MDAnalysis is not installed in any local Python** (3.10 and the repo `.venv` 3.12
   both fail import), so the value could **not be independently re-computed here**.
2. **0.70 is NOT a specification acceptance threshold.** `instruction.md` defines no
   numeric cutoff. `0.70` appears only as the **oracle solution's internal decision
   rule** (`solution/write_final_answer.py:53-54`: label/recommendation chosen by
   `abs(corr) >= 0.7`). `judge.toml` criterion 3 asks whether the agent *calculated or
   reported a correlation* (method/evidence), not whether it crossed 0.70.
3. **Could the old grader reject the trusted reference?** The shipped oracle emits
   −0.970 → it passes both the old 0.77 floor and the corrected rule. However, the
   invented **0.77** floor (0.97 ± 0.20) was **not spec-justified** and could reject a
   scientifically valid alternative PCA/CV reconstruction yielding e.g. 0.76 while
   still correctly concluding "suitable" under the reference's own 0.70 rule.

**Correction applied:**
- `evaluate_correlation_claim` now enforces ONLY the defensible checks by default:
  value present ⇒ must be in `[-1,1]` and must not contradict the verdict under the
  reference solution's **0.70** rule. The `0.97 ± 0.20` band is retained as an **opt-in
  diagnostic** (`enforce_reference_band=True`) clearly labelled **provisional**.
- A **missing** numeric correlation is no longer hard-failed (it is an evidence
  completeness matter for the process judge, not a false claim).
- `checks.py::reported_correlation_is_scientifically_consistent` docstring updated;
  exact-value accuracy vs the trajectory is explicitly **NEEDS_REVIEW** pending a
  container re-analysis.
- Regression tests updated/added: exact oracle template (−0.970) passes; sign flip
  passes; strong r + wrong verdict fails; `r=0.20` + suitable fails; `r=0.71` and
  `0.76/0.77` now **pass the default rule**; the opt-in band still rejects `0.71/0.76`
  and accepts `0.77`; missing number is not hard-failed. Suite = **45 tests, all pass
  on Python 3.10.0 and 3.12.10**.

### BLOCKER 2 — Git index isolation: VERIFIED with an isolated temp index

- Real index staged files **before:** `0`. Current branch `mdarena-v2`, HEAD `d6cf999`.
- Verification used a **temporary `GIT_INDEX_FILE` outside `.git`** (`%TEMP%\opencode\grading-index-verify`):
  `git read-tree main` → `git add -- <15 paths>` → `git diff --cached --name-only`.
- Result: the temp index differed from `main` in **EXACTLY the 15 approved files**
  (list in §1.2). The temp index was deleted; the **real index staged files after: `0`**;
  branch/HEAD unchanged. No commit/tree/ref was created by the verification.
- **Authorized commit must reuse this temp-index method** (not a plain shared-index
  `git add`/`write-tree`), so pre-existing staged work — if any at push time — can never
  be swept in. Exact PowerShell block in §3.1 below (supersedes the earlier draft).

### Workflow / CLI contract confirmed
- `py scripts\mdarena_ci.py run --help` → positional `task`, options **`--ref REF`**,
  **`--no-wait`**, `--poll`. (Working-tree copy used for dispatch includes the local SSL fix.)
- Workflow `workflow_dispatch.inputs.task`: **required string**, default
  `02_conc_diff_sys_traj`; bash accepts `all|ALL` else requires `tasks/$REQUESTED` to be
  an existing directory (`.github/workflows/mdarena.yml:110-121`). **No comma-list
  support** → four separate dispatches.
- Exact identifiers (verified directories): `13_altloc_clean`,
  `21_water_transfer_ox2r`, `22_traj_ana_pept2_pca_cv_suitability`,
  `23_a2ar_membrane_equilibration`.

**Remaining blockers before push:** none technical. Awaiting explicit user authorization
to create the isolated commit, push the branch, and dispatch the four runs.

---

## 1. PHASE 1 — Pre-push Git review

### 1.1 Repository state (important)
- All refs `HEAD`, `main`, `mdarena-v2` point to the **same commit `d6cf999`** — the
  parallel V2 session made **no commits**; its work is uncommitted in the shared tree.
- Current checked-out branch is **`mdarena-v2`** with a **mixed** working tree:
  - **V2 workstream (NOT part of this grading change):** `.github/workflows/mdarena.yml`,
    `scripts/mdarena_ci.py`, `STATE.md`, `LESSONS.md`, `RESULTS.md`, and untracked
    `intelligence/`, `validation/`, `memory/`, `reports/`, `tests/unit/`,
    `tests/integration/`, `MDARENA_V2_*.md/json`.
  - **This grading workstream:** the 4 verifier files + 3 new helpers + `grading_fixes/`
    + 3 grading reports.
- Because the tree is shared and another session may be active, the proposed commit is
  **path-scoped** (never `git add -A`) and uses `commit-tree` so **no branch switch**
  disturbs the V2 working tree.

### 1.2 Exactly the intended files (15 with this review)
Modified tracked verifier files (4):
1. `tasks/13_altloc_clean/tests/correctness/helpers/altloc_checks.py`
2. `tasks/21_water_transfer_ox2r/tests/correctness/checks.py`
3. `tasks/22_traj_ana_pept2_pca_cv_suitability/tests/correctness/checks.py`
4. `tasks/23_a2ar_membrane_equilibration/tests/correctness/checks.py`

New helpers (3, canary-marked, stdlib-only):
5. `tasks/21_water_transfer_ox2r/tests/correctness/helpers/provenance_checks.py`
6. `tasks/22_traj_ana_pept2_pca_cv_suitability/tests/correctness/helpers/correlation_checks.py`
7. `tasks/23_a2ar_membrane_equilibration/tests/correctness/helpers/ion_concentration.py`

Tests + docs (8):
8–11. `grading_fixes/{__init__.py, run_grading_tests.py, test_grading_fixes.py, test_edge_cases.py}`
12. `MDARENA_GRADING_AUDIT.md`
13. `MDARENA_GRADING_FIXES_REPORT.md`
14. `MDARENA_GRADING_TEST_RESULTS.json`
15. `MDARENA_FINAL_INTEGRATION_REVIEW.md`

`git add --dry-run` (without this review file) listed exactly the first 14 paths and
**no `__pycache__`** (ignored).

### 1.3 Safety checks
- `git status -- tasks/*/environment/inputs tasks/*/solution tasks/*/instruction.md tasks/*/task.toml`
  → **empty**: no original input, solution, instruction or task metadata changed.
- Secret-pattern scan (`sk-or-v1-`, `sk-…`, `AIza…`, `gsk_…`, `mstrl_…`, `oc_sk_`) on all
  new/modified grading files → **no matches**. The only GUIDs present are the public
  benchmark canary markers.
- No unrelated configuration changed by this workstream (the workflow/ci/STATE diffs
  belong to the separate V2 workstream and are deliberately excluded).
- `scripts/validate_tasks.py` → **Validated 50 task(s), exit 0** after all edits.
- Watchdog → **331 files, 0 syntax/test errors**.

---

## 2. PHASE 2 — Edge-case investigation (results)

A dedicated `grading_fixes/test_edge_cases.py` was added. Combined suite:
**44 tests, 44 passed** on **Python 3.10.0** and **Python 3.12.10**
(`MDARENA_GRADING_TEST_RESULTS.json` is the 3.10 canonical run).

### Task 13 — cross-chain identity collision
- **Investigation:** the chemical 4-tuple `(resseq, icode, resname, atom_name)` can be
  shared by (a) A/B altloc branches of one residue — expected, and (b) the same residue
  numbering in **different chains** — the real collision risk.
- **Real 1A6M check:** parsed the actual reference; A/B branches share identities by
  design, but **no chemical identity spans two chains** (myoglobin monomer). The
  chain-agnostic key is therefore safe for this task target.
- **Hardening applied:**
  - duplicate-record detection now uses a **chain-aware `record_key`**
    `(chain_id, resseq, icode, resname, atom_name)` so two chains reusing numbering are
    not flagged as duplicates, while a true duplicated atom record still is;
  - altloc expected multiplicity is now the number of **distinct residues** carrying an
    identity (correct for multi-chain; equals 1 for 1A6M).
- **Tests:** two-chain identical numbering passes; two-chain rewrite A/B→X/Y passes;
  true duplicate record fails; two-chain altloc residue passes; real 1A6M plain collapse
  **and** chain/record rewrite pass; leftover altloc fails.
- **Residual limitation:** the coordinate/conformer loop still indexes output atoms by
  chemical identity, so for a hypothetical multi-chain altloc structure with identical
  coordinates it checks one representative per identity. Task 13's real target is
  single-chain; full multi-chain coordinate matching is out of scope.

### Task 23 — ion representations / missing volume
- Residue-based counting verified for realistic GROMACS `NA`/`CL` residues, aliases
  (`NA+`, `SOD`, `CLA`, `MG2+`), lowercase names, and divalent `MG/CA/ZN`.
- `ion_pairs = min(monovalent cations, monovalent anions)`; divalent ions reported
  separately and never inflate the NaCl estimate.
- Missing/zero/non-numeric box volume → `salt_molarity` returns `None`; the criterion
  now also guards `u.dimensions is None` (would previously raise before the helper).
- Structural `ZN/MG/CA` do not change the pair count.

### Task 22 — correlation boundaries (threshold evidence caveat)
- Parses the real reference answer (`-0.970`) and sign-flipped `+0.970`.
- Boundary tests: `|r| = 0.77` **inclusive passes** the provisional band; `0.76` fails;
  `±1.0` pass; `0.0`/`0.69` fail for `suitable`; `0.70` passes the task's own 0.70 rule
  but is rejected by the provisional 0.77 band (reason explicitly says **PROVISIONAL**).
- **Evidence caveat (per review instruction):** `0.97 ± 0.20` is **not** a scientifically
  established threshold. It is a single-reference-derived anti-fabrication guard. The
  only evidence-backed rule is the task/reference solution's own **0.70** decision
  threshold. The helper docstring and rejection message now state this; the band must be
  confirmed against real agent outputs or a container re-analysis of the XTC.

### Task 21 — provenance precision / ratio / distance
- Distance boundary: exactly **0.20 nm passes** (`<=`), `0.2001 nm fails`.
- Precision is `matched / actual_count`; **8/10 = 0.80 passes**, 7/10 fails.
- Count ratio boundaries **0.5 and 1.5 inclusive pass**; 0.4 and 1.6 fail.
- **Authentic artifact:** real `receptor_structure.gro` (4853 atoms) + real expected GRO
  (4988 = 4853 + 45 waters × 3); 45 oxygens extracted; self-provenance **45/45,
  precision 1.0, ratio 1.0**; min water–water 0.218 nm (> 0.14 rule).
- Thresholds 2.0 Å / 80% / [0.5, 1.5] are **provisional engineering tolerances** chosen
  to absorb alignment/duplicate-representative variation, not constants from the task
  text; they need confirmation on real alternative alignments.

### Regression
- Existing repo tests `tests/test_validate_tasks.py` +
  `tests/test_scan_correctness_weights.py` → **186 passed**.
- All touched verifier files compile on Python 3.10.

---

## 3. PHASE 3 — Isolated branch + exact authorized push commands

Branch ref already prepared (no switch):
```
grading-fixes-13-21-22-23 -> d6cf999 (main)
```

### 3.1 After explicit authorization — isolated TEMP-INDEX commit (verified method)
Run in PowerShell from the repo root. This uses a **private `GIT_INDEX_FILE`** seeded from
`main`, so the real index (and any staged user/V2 work) is never touched and **no branch
switch** occurs. The exact 15-file manifest was already verified with this method.
The commit is created only after authorization; the pre-push gate run stopped before
`write-tree`/`commit-tree`/`push`.

```powershell
cd "C:\Users\FU\Documents\Projet par défaut\MDArena"

$paths = @(
  "tasks/13_altloc_clean/tests/correctness/helpers/altloc_checks.py",
  "tasks/21_water_transfer_ox2r/tests/correctness/checks.py",
  "tasks/21_water_transfer_ox2r/tests/correctness/helpers/provenance_checks.py",
  "tasks/22_traj_ana_pept2_pca_cv_suitability/tests/correctness/checks.py",
  "tasks/22_traj_ana_pept2_pca_cv_suitability/tests/correctness/helpers/correlation_checks.py",
  "tasks/23_a2ar_membrane_equilibration/tests/correctness/checks.py",
  "tasks/23_a2ar_membrane_equilibration/tests/correctness/helpers/ion_concentration.py",
  "grading_fixes/__init__.py",
  "grading_fixes/run_grading_tests.py",
  "grading_fixes/test_grading_fixes.py",
  "grading_fixes/test_edge_cases.py",
  "MDARENA_GRADING_AUDIT.md",
  "MDARENA_GRADING_FIXES_REPORT.md",
  "MDARENA_GRADING_TEST_RESULTS.json",
  "MDARENA_FINAL_INTEGRATION_REVIEW.md"
)

$idx = Join-Path $env:TEMP "opencode\grading-index-commit"
Remove-Item $idx -ErrorAction SilentlyContinue
$env:GIT_INDEX_FILE = $idx
git read-tree main
git add -- $paths
# Safety assertion: must print exactly 15 files.
$staged = git diff --cached --name-only
if ($staged.Count -ne 15) { throw "Expected 15 files, got $($staged.Count):`n$($staged -join "`n")" }
$tree   = git write-tree
$commit = git commit-tree $tree -p main -m "fix(grading): harden tasks 13/21/22/23 verifiers"
Remove-Item Env:GIT_INDEX_FILE
Remove-Item $idx -Force

# Real index untouched; point the prepared branch ref at the isolated commit.
git branch -f grading-fixes-13-21-22-23 $commit
git push fork grading-fixes-13-21-22-23
git log --oneline -2 grading-fixes-13-21-22-23
# Verify real index still matches its pre-push state (empty staged set).
git diff --cached --name-only
```

`fork` = `https://github.com/hamadazakariah/MDArena.git` (verified remote).
The push is the only externally visible action and still requires the user's explicit "push".
No `git reset` is used: the temporary index is deleted, so unrelated staged work cannot be
altered. (At gate time the real staged set was empty; the temp-index method is safe even if
it is non-empty at push time.)

### 3.2 Dispatch FOUR separate CI runs (workflow does NOT accept comma lists)
The committed workflow at `d6cf999` already supports `workflow_dispatch` with a single
`task` directory name or `all` (verified in `git show HEAD:.github/workflows/mdarena.yml`).
Use the working-tree `scripts/mdarena_ci.py` (contains the local SSL-context fix; it only
calls the GitHub API). Dispatch without blocking, one per task, pinned to the new ref:

```powershell
py -3.10 scripts\mdarena_ci.py run 13_altloc_clean                       --ref grading-fixes-13-21-22-23 --no-wait
py -3.10 scripts\mdarena_ci.py run 21_water_transfer_ox2r                --ref grading-fixes-13-21-22-23 --no-wait
py -3.10 scripts\mdarena_ci.py run 22_traj_ana_pept2_pca_cv_suitability  --ref grading-fixes-13-21-22-23 --no-wait
py -3.10 scripts\mdarena_ci.py run 23_a2ar_membrane_equilibration        --ref grading-fixes-13-21-22-23 --no-wait
py -3.10 scripts\mdarena_ci.py list --limit 8
py -3.10 scripts\mdarena_ci.py watch <RUN_ID>     # repeat per run; downloads artifacts
```

If `gh` is available in the user's real terminal, equivalent:
`gh workflow run mdarena.yml --ref grading-fixes-13-21-22-23 -f task=<TASK>` (×4).

**Do not run `task=all`** (50 tasks, expensive; 4 targeted runs only).

### 3.3 Artifacts / evidence to collect per run
From `ci-artifacts/run-<id>/...`: `result.json`, `trial.log`, the verifier
`reward.json` / `reward-details.json`, and `artifacts/app/`
(`final_answer.txt`, outputs). Record the new criteria booleans:
- T13 `alternate_locations_are_cleaned_consistently`
- T21 `added_waters_originate_from_crystal_sites`
- T22 `reported_correlation_is_scientifically_consistent`
- T23 `ion_concentration_is_plausible`

The CI default agent is the **oracle reference solution**, which is the intended
positive control: every new criterion should be **true** on the oracle output.
Negative controls are covered locally by the unit tests (bad/missing/invented inputs).

---

## 4. PHASE 4 — Acceptance table (CI pending authorization)

| Task | Local helper tests | Real artifact | CI run | Reward Kit | Scientific validation | FP/FN check |
|---|---|---|---|---|---|---|
| 13 | ✅ 6 core + 5 edge | ✅ real 1A6M pass + negative control | ⏳ not dispatched | ⏳ | helper-level verified; container pending | FN fix verified locally; FP negatives still rejected |
| 21 | ✅ 6 core + 5 edge | ✅ real 45-water GRO | ⏳ | ⏳ | provenance logic verified; tolerance provisional | invented/flood/empty rejected locally |
| 22 | ✅ 8 core + 6 boundary | ⏳ XTC not re-run locally | ⏳ | ⏳ | claim/consistency verified; 0.97 band provisional | weak/missing/contradictory rejected |
| 23 | ✅ 4 core + 4 edge | ⏳ no local MDAnalysis GRO | ⏳ | ⏳ | residue logic verified; real GRO pending container | divalent non-inflation verified |

A green GitHub workflow alone is **not** scientific success: acceptance requires the
oracle `reward-details.json` to show the new criteria passing **and** the local negative
controls to remain rejected. If the oracle fails a new criterion, treat it as a verifier
bug or an unjustified threshold, inspect the artifact, and do **not** weaken the rule
silently — record it in this review.

---

## 5. Residual risks / limitations
1. No Reward Kit / MDAnalysis / Docker locally → criteria not executed in their real runtime.
2. Task 21 provenance tolerances and Task 22 correlation band are provisional.
3. Task 13 multi-chain coordinate matching is representative-only (real task is monomer).
4. The shared working tree mixes V2 and grading changes; the path-scoped commit-tree flow
   keeps them out of the grading branch, but the V2 session should not run git operations
   concurrently during the authorized push.
5. `mdarena_ci.py` working-tree copy contains uncommitted V2 SSL fixes; using it only to
   dispatch/watch is safe, but its ledger writes may touch `RESULTS.md` in the V2 tree.

## 6. Status
**Read-only review, edge-case tests and branch preparation complete. Stopping here as
instructed. Awaiting explicit authorization to (a) create the isolated commit, (b) push
`grading-fixes-13-21-22-23`, and (c) dispatch the four targeted CI runs.**
