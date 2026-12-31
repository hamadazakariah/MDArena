# MDArena Grading Audit — Tasks 13, 21, 22, 23

**Date:** 2026-12-31
**Auditor:** smart-auto (SmartRouter local, 0 DH)
**Method:** Read the actual `instruction.md`, `task.toml`, `tests/correctness/checks.py`,
helpers and reference `solution/` for each task before changing anything.
Documentation (`TODOS.md` #19–24) was treated as a lead, not proof.
**Scope:** deterministic correctness grading only. Process-judge `judge.toml`
rubrics (TODOS #20) were **not** rewritten — that is a separate, digest-changing
effort across 50 tasks.

---

## Task 13 — `13_altloc_clean`

### Requirement (instruction.md)
Collapse 1A6M alternate locations into one physically consistent conformer per
residue, blank the altloc column, write `outputs/1A6M_clean.pdb` + summary.

### Exact problem (verified in code)
`tests/correctness/helpers/altloc_checks.py` defined
`AtomRecord.identity` as a **6-tuple including `record_name` and `chain_id`**
(committed version `7a89b3e`, lines ~31–40). Core-atom presence
(`reference_core - set(output_counts)`), altloc identity and extra-atom checks
all keyed off this tuple.

### Root cause
Stock PDBFixer recipes call `PDBFile.writeFile(..., keepIds=False)`, which can
split 1A6M's single chain into several chain IDs and rewrite ATOM/HETATM
records. Every atom then misses the reference identity → the verifier reports
"Output lost part of the oxymyoglobin structure" even though the chemistry and
coordinates are correct. This is a **false negative on correct scientific
output** (TODOS #19).

### Why dropping the two fields does not weaken science
The strongest checks are geometry-based and unchanged:
- no non-blank altloc indicators;
- no duplicate atom identities;
- every core residue/atom present;
- each selected altloc atom coordinate matches an input conformer within
  **0.05 Å**;
- one conformer chosen consistently per residue (no A/B mixing);
- no invented heavy atoms.

Chain ID and ATOM/HETATM record are bookkeeping labels; the coordinate and
conformer-consistency checks still prove provenance.

### Before / after
- **Before:** a correct PDBFixer-default output (chain split / record rewrite)
  fails identity matching.
- **After:** identity is the chemical 4-tuple
  `(resseq, icode, resname, atom_name)`; chain/record rewrites pass while
  missing atoms, leftover altloc, mixed conformers and invented atoms still fail.

### Real-data evidence
Ran the modified helper against the real
`tests/correctness/expected_outputs/reference/1A6M.pdb`:
- plain A-conformer collapse → **PASS**;
- collapse **plus chain→B and HETATM→ATOM rewrite** (the #19 scenario) → **PASS**;
- output with one leftover `B` altloc line → **AssertionError** (correctly rejected).

---

## Task 23 — `23_a2ar_membrane_equilibration`

### Requirement (instruction.md + solution `05_solvate_and_add_ions.sh`)
A2AAR-BRIL/ZM241385 in POPC, solvated, **neutralised**, ready for minimisation.
The oracle adds ions with
`gmx genion -pname NA -nname CL -neutral -conc 0.150` — i.e. **monovalent NA/CL only**.

### Exact problem (verified in code)
`tests/correctness/checks.py::ion_concentration_is_plausible` (original lines
~150–168):
```python
cations = sum(1 for atom in u.atoms if atom.resname.upper() in CATION_RESNAMES)
anions  = sum(1 for atom in u.atoms if atom.resname.upper() in ANION_RESNAMES)
ion_pairs = min(cations, anions)
molarity = ion_pairs / (N_A * volume * 1e-27)
```
`CATION_RESNAMES` (helper) contains `NA, NA+, SOD, K, K+, POT, MG, MG2+, CA,
CA2+, ZN, ZN2+`.

### Root cause (TODOS #24, confirmed live)
1. It counts **atoms**, not ion residues (equivalent for monatomic ions, but
   semantically fragile).
2. It folds **divalent/structural Mg/Ca/Zn into the cation total**, so a
   structural zinc or added Mg/Ca inflates `min(cations, anions)` and therefore
   the estimated NaCl molarity — a system with extra divalent ions can be
   mis-scored, and the estimate no longer represents the NaCl buffer the task
   actually prescribes.

### Fix
New stdlib helper `helpers/ion_concentration.py`:
- counts ion **residues** by class;
- monovalent salt cations `{NA…, K…}` and anions `{CL…}` drive `ion_pairs`;
- `MG/CA/ZN` counted separately as `divalent_or_structural_ions` and **excluded**
  from the NaCl estimate;
- same molarity formula and same accepted band **0.05–0.30 M** (threshold not
  weakened).

### Before / after
- **Before:** NA20/CL20 + ZN/MG/CA → cation count 23 (inflated).
- **After:** same system → 20 monovalent cations, 20 anions, 3 divalent reported
  separately, `ion_pairs = 20` — identical NaCl estimate to the clean system.

### Evidence
Unit tests with residue objects and plain strings; formula check
(1 pair / 1660.54 Å³ ≈ 1.0 M); structural-ion non-inflation test.
**Not** re-run against a real GRO (MDAnalysis not installed locally); the
criterion still executes inside the CI/Harbor container which has it.

---

## Task 21 — `21_water_transfer_ox2r`

### Requirement (instruction.md)
Add **unique crystallographic waters from all three crystals** (4s0v, 5wqc,
5ws3) after CA alignment, applying the 1.4 Å duplicate, 2.3 Å clash and 4.5 Å
shell rules.

### Exact gap (verified in code)
`checks.py` had:
- `only_adds_whole_waters` (prefix preserved, additions are 3-atom waters);
- `added_water_geometry_satisfies_selection_rules` (2.3–4.5 Å shell, ≥1.4 Å spacing);
- `diagnostic_added_water_positions_match_expected_gro` — **weight 0.0**, exact
  0.05 nm match to the reference GRO.

Nothing **scored provenance**: arbitrary bulk/shell waters placed at valid
geometry could pass the two weighted criteria (TODOS #21).

### Root cause
The exact reference match is deliberately zero-weight because several
alignments and duplicate representatives are valid; but no looser provenance
check replaced it.

### Fix
New stdlib helper `helpers/provenance_checks.py` + weighted criterion
`added_waters_originate_from_crystal_sites`:
- reference site set = water oxygens in
  `tests/correctness/expected_outputs/receptor_with_transferred_waters.gro`
  (the filtered union of the three aligned crystals, in the shared receptor frame);
- an added water is crystal-derived if within **0.20 nm (2.0 Å)** of a reference
  site — loose enough for alignment/duplicate-representative differences;
- require **≥80% precision** and count ratio within **[0.5, 1.5]** of reference
  count (anti-flood).

### Before / after
- **Before:** invented waters at valid shell geometry → pass.
- **After:** invented far waters fail precision; flooding fails count ratio;
  oracle/near-oracle waters pass.

### Real-artifact evidence
Parsed the real `environment/inputs/receptor_structure.gro` (4853 atoms) and the
real expected GRO (4988 atoms = 4853 + **45 waters × 3**). Extracted 45 added
oxygens; self-provenance **45/45, precision 1.0, ratio 1.0**; minimum water–water
distance 0.218 nm (> 0.14 nm rule). The oracle artifact is accepted by the new
criterion's math.

### Limitation
The 2.0 Å / 80% / ratio thresholds are **engineering tolerances**, not measured
constants. They are validated on the oracle artifact and synthetic negatives,
but not yet on multiple real alternative agent alignments (no Harbor/Docker
locally).

---

## Task 22 — `22_traj_ana_pept2_pca_cv_suitability`

### Requirement (instruction.md + solution)
Determine whether dominant C-alpha PCA motion is a suitable CV; report setup,
evidence and end with exactly `suitable` / `not suitable`. The reference
analysis measures Pearson **r = −0.970** over 1,636 frames
(`solution/analyze_pca_tip_base.py`, committed verifier comment).

### Exact gap (verified in code)
`verdict_is_correct` checks only the final word. The numeric correlation the
agent writes is never parsed or scored (TODOS #21: "scores a one-bit verdict").

### Fix
New stdlib helper `helpers/correlation_checks.py` + weighted criterion
`reported_correlation_is_scientifically_consistent`:
- extracts Pearson/r values near correlation keywords (threshold text like
  `|r| >= 0.7` is **not** mistaken for a measured coefficient);
- validates range `[-1, 1]`;
- enforces verdict↔value consistency at the task's own **0.70** threshold;
- for a "suitable" claim, requires `|r|` inside the empirically established
  band **0.970 ± 0.20 → [0.77, 1.00]** (PCA sign arbitrary → absolute value).

### Before / after
- **Before:** answer ending `suitable` passes even with no number or a weak
  fabricated `r = 0.2`.
- **After:** missing number, out-of-range, verdict/value contradiction, or a
  weak `0.71` claim all fail; the reference text (`-0.970`, `suitable`) and a
  sign-flipped `+0.970` pass.

### Limitation
The true coefficient was **not independently recomputed** from the XTC (no
MDAnalysis locally); the 0.970 ground truth is taken from two in-repo sources
(the committed check comment and the reference solution's summary format).
Whether the agent actually performed the PCA remains with the process judge, by
design.

---

## Cross-task constraints verified
- All new helper files carry both required canary GUIDs (validator globs
  `tests/correctness/helpers/**/*.py`).
- Helper module names are unique across tasks (no shared-helper byte-identity
  conflict).
- New helpers import **stdlib only** (`math`, `re`, `typing`) — passes the
  verifier-import allowlist.
- No original scientific input file was modified; only verifier code was
  changed/added.
- `scripts/validate_tasks.py` → **Validated 50 task(s), exit 0**.
- Existing `tests/test_validate_tasks.py` +
  `tests/test_scan_correctness_weights.py` → **186 passed**.
- Watchdog → **330 files, 0 syntax/test errors**.
