# MDArena Grading Fixes Report — Tasks 13, 21, 22, 23

> **Update (final integration + pre-push gate):** the focused suite was extended with
> `grading_fixes/test_edge_cases.py` and now totals **45 tests, all passing on
> Python 3.10 and 3.12**. See `MDARENA_FINAL_INTEGRATION_REVIEW.md` for the
> Phase-1/2/3 review, edge-case evidence and exact authorized push commands.
>
> **Threshold correction (Task 22):** the proposed `0.97 ± 0.20` hard band was
> **demoted to an opt-in diagnostic**. The task spec defines no numeric cutoff;
> `0.70` is only the oracle solution's internal rule. The scored criterion now
> checks range + verdict consistency at 0.70; exact correlation accuracy is
> **NEEDS_REVIEW** pending a container re-analysis of the XTC.

**Date:** 2026-12-31
**Companion audit:** `MDARENA_GRADING_AUDIT.md`
**Test results:** `MDARENA_GRADING_TEST_RESULTS.json` (24/24 focused tests)
**Safety:** no scientific input changed; no task definition/instruction changed;
no commit/push; SmartRouter and the Reliability Engine untouched.

---

## 1. Files changed

### Modified (existing verifier code only)
1. `tasks/13_altloc_clean/tests/correctness/helpers/altloc_checks.py`
   - `AtomRecord.identity`: 6-tuple `(record_name, chain_id, resseq, icode, resname, atom_name)`
     → chemical 4-tuple `(resseq, icode, resname, atom_name)`.
   - `_format_identity` updated to 4 fields; stale comment corrected.
   - `residue_identity` (chain-aware) retained for conformer grouping.
2. `tasks/23_a2ar_membrane_equilibration/tests/correctness/checks.py`
   - Imports `helpers.ion_concentration`.
   - `ion_concentration_is_plausible` now counts ion **residues** via the helper
     and excludes divalent/structural ions from the NaCl estimate. Same 0.05–0.30 M band.
3. `tasks/22_traj_ana_pept2_pca_cv_suitability/tests/correctness/checks.py`
   - Adds `sys.path` + `helpers.correlation_checks` import.
   - Adds weighted criterion `reported_correlation_is_scientifically_consistent`.
4. `tasks/21_water_transfer_ox2r/tests/correctness/checks.py`
   - Adds `sys.path` + `helpers.provenance_checks` import.
   - Adds weighted criterion `added_waters_originate_from_crystal_sites`.

### Added (new stdlib-only helpers, canary-marked)
- `tasks/23_.../tests/correctness/helpers/ion_concentration.py`
- `tasks/22_.../tests/correctness/helpers/correlation_checks.py`
- `tasks/21_.../tests/correctness/helpers/provenance_checks.py`

### Added (tests + reports, outside the benchmark task tree)
- `grading_fixes/__init__.py`, `grading_fixes/test_grading_fixes.py` (24 tests),
  `grading_fixes/run_grading_tests.py`.
- `MDARENA_GRADING_AUDIT.md`, `MDARENA_GRADING_FIXES_REPORT.md`,
  `MDARENA_GRADING_TEST_RESULTS.json`.

No files under `environment/inputs/`, `solution/`, or `instruction.md` were modified.

---

## 2. Scientific justification (summary)

| Task | Scientific question | Fix rationale |
|---|---|---|
| 13 | One consistent conformer/residue, no altloc | Chain ID and ATOM/HETATM labels are bookkeeping; geometry (0.05 Å) + conformer consistency + no-invented-atoms remain the real proof. |
| 23 | NaCl buffer ~0.15 M after neutralisation | Only monovalent NA/CL (the genion ions) define the salt pair count; Mg/Ca/Zn are structural/divalent and must not inflate molarity. |
| 22 | Does PC1 track the opening CV? | Score the reported Pearson r against the known strong correlation (~−0.97, sign arbitrary) and require verdict↔value consistency, not just the final word. |
| 21 | Are added waters the crystal waters? | Nearest-site provenance against the reference crystal-derived water set in the shared frame; loose tolerance for valid alignment variants. |

No acceptance threshold was weakened. Two new thresholds were **introduced**
(Task 21 provenance 2.0 Å / 80% / ratio 0.5–1.5; Task 22 band 0.97±0.20) and are
documented as engineering tolerances pending multi-solution container validation.

---

## 3. Tests executed

### Focused grading suite (new)
```powershell
py -3.10 -X utf8 grading_fixes\run_grading_tests.py
py -3.12 -X utf8 grading_fixes\run_grading_tests.py
```
- **24 tests, 24 passed, 0 failed** on both Python 3.10.0 and 3.12.10.
- JSON: `MDARENA_GRADING_TEST_RESULTS.json` (canonical run = 3.10).
- Coverage:
  - Task 13: PDBFixer-style chain+record rewrite passes; same-chain passes;
    leftover altloc / missing CA / mixed conformer / invented atom all fail.
  - Task 23: residue + alias counting, divalent exclusion, molarity formula,
    structural-ion non-inflation.
  - Task 22: reference text, sign flip, contradictory weak r, fabricated 0.71,
    missing number, not-suitable weak/strong, threshold-only text.
  - Task 21: identical, shifted-within-tolerance, invented far waters, empty
    actual/reference, count flood.

### Real-artifact checks (temporary scripts, deleted after)
- **Task 13** on the real `expected_outputs/reference/1A6M.pdb`: plain collapse
  PASS; chain→B + HETATM→ATOM rewrite PASS; leftover `B` altloc correctly rejected.
- **Task 21** on the real GROs: receptor 4853 atoms, reference 4988 = 4853 +
  45 waters; 45 oxygens extracted; provenance 45/45 (precision 1.0, ratio 1.0);
  min water–water 0.218 nm.

### Repository regression / structure
- `scripts/validate_tasks.py` (repo `.venv` Python 3.12): **Validated 50 task(s), exit 0**
  — confirms canary GUIDs, helper imports and task structure remain valid.
- `pytest tests/test_validate_tasks.py tests/test_scan_correctness_weights.py -q`:
  **186 passed in 63 s**.
- `py C:\smart-router\watchdog.py . --timeout 60`: **330 files, 0 syntax/test errors**.
- All 7 touched verifier files pass `py -3.10 -m py_compile`.

### Not executed (environment limits)
- Reward Kit criteria themselves (`import rewardkit`) and MDAnalysis-based
  criteria cannot run locally — neither package is installed in the available
  interpreters; they execute in the CI/Harbor Linux container.
- No full Harbor oracle/nop sweep (Docker absent, VT-x disabled).
- The new Task 21/22 criteria were validated on extracted pure logic + real
  artifacts, not inside a live `rewardkit` run.

---

## 4. Before / after grading behaviour

| Task | Before | After |
|---|---|---|
| 13 | Correct PDBFixer-default output (split chain / rewritten records) rejected as missing atoms | Accepted; genuinely incomplete/mixed/invented outputs still rejected |
| 23 | Structural Mg/Ca/Zn inflated ion-pair count and molarity | Divalent ions excluded; NaCl estimate from monovalent residues only; same 0.05–0.30 M band |
| 22 | Any answer ending `suitable` passed regardless of the number | Requires a real-strength, consistent Pearson claim; weak/missing/contradictory values fail |
| 21 | Arbitrary shell waters could pass geometry | ≥80% of waters must match crystal-derived reference sites within 2 Å and count must stay within 0.5–1.5× |

---

## 5. Scientific verification status

| Task | Logic unit-tested | Real artifact checked | Full rewardkit/container run | Scientifically verified |
|---|---|---|---|---|
| 13 | ✅ | ✅ real 1A6M + negative control | ⏳ pending CI | **Yes at helper level**; container run pending |
| 23 | ✅ synthetic residues | ⏳ no local MDAnalysis/GRO | ⏳ pending CI | **Logic verified**; real GRO criterion pending container |
| 22 | ✅ reference-style texts | ⏳ XTC not re-analysed locally | ⏳ pending CI | **Claim-check verified**; ground-truth r taken from in-repo evidence |
| 21 | ✅ synthetic positions | ✅ real reference GRO self-consistency | ⏳ pending CI | **Provenance logic verified**; multi-alignment tolerance pending real agents |

`PASS` here means the deterministic helper behaves correctly on fixtures and the
available real artifacts. It is **not** a claim that a full Harbor trial was run.

---

## 6. Remaining limitations / recommended next steps

1. Push the branch (**only after explicit user authorization**) and run the
   GitHub Actions task(s) to execute the new criteria under real Reward Kit +
   MDAnalysis; inspect `reward-details.json`.
2. Task 21: after one real oracle + one real alternative-alignment output,
   confirm the 2.0 Å / 80% tolerances; relax/tighten with evidence.
3. Task 22: optionally re-compute r from `trajectory.xtc` in the container to
   independently confirm −0.970 and, if needed, adjust the ±0.20 band.
4. TODOS #20 (process rubrics "did X" vs "X was right") remains open and should
   be handled as a separate digest-changing change across `judge.toml` files.
5. TODOS #25 (v1.0.0 digest manifest) and #6 (FEP ligand provenance) are release
   /coordination items, not verifier-code fixes.
