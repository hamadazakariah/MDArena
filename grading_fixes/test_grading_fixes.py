"""Focused grading-fix tests for MDArena Tasks 13, 21, 22, 23.

These import the ACTUAL modified verifier helpers by file path (no rewardkit /
MDAnalysis needed), using synthetic PDB/GRO-free fixtures and plain data.
Run via run_grading_tests.py or:  py -3.10 -m unittest grading_fixes.test_grading_fixes -v
"""
from __future__ import annotations

import importlib.util
import math
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[1]
TASKS = ROOT / "tasks"


def load_helper(module_name: str, relative_path: str):
    path = TASKS / relative_path
    spec = importlib.util.spec_from_file_location(module_name, path)
    module = importlib.util.module_from_spec(spec)
    # Required so dataclasses + postponed annotations resolve on Python 3.10.
    sys.modules[module_name] = module
    spec.loader.exec_module(module)
    return module


altloc = load_helper(
    "altloc_checks_under_test",
    "13_altloc_clean/tests/correctness/helpers/altloc_checks.py",
)
ions = load_helper(
    "ion_concentration_under_test",
    "23_a2ar_membrane_equilibration/tests/correctness/helpers/ion_concentration.py",
)
corr = load_helper(
    "correlation_checks_under_test",
    "22_traj_ana_pept2_pca_cv_suitability/tests/correctness/helpers/correlation_checks.py",
)
prov = load_helper(
    "provenance_checks_under_test",
    "21_water_transfer_ox2r/tests/correctness/helpers/provenance_checks.py",
)


# ---------------------------------------------------------------------------
# Task 13 fixtures: fixed-column PDB writer matching the helper's parser.
# ---------------------------------------------------------------------------
def pdb_line(name=" CA ", altloc=" ", resname="ALA", chain="A", resseq=1,
             icode=" ", x=0.0, y=0.0, z=0.0, record="ATOM", element="C",
             serial=1):
    return (
        f"{record:<6s}{serial:5d} {name:4s}{altloc:1s}{resname:3s} "
        f"{chain:1s}{resseq:4d}{icode:1s}   "
        f"{x:8.3f}{y:8.3f}{z:8.3f}  1.00 20.00           {element:>2s}"
    )


def build_reference_pdb() -> str:
    lines = []
    serial = 1
    # Residue 1 ALA: N/CA/C each with A and B alternate locations.
    base = {" N  ": (0.0, 0.0, 0.0), " CA ": (1.5, 0.0, 0.0), " C  ": (2.9, 0.4, 0.0)}
    for atom_name, (x, y, z) in base.items():
        for alt, dx in (("A", 0.0), ("B", 0.25)):
            lines.append(pdb_line(name=atom_name, altloc=alt, resname="ALA",
                                  chain="A", resseq=1, x=x + dx, y=y, z=z,
                                  serial=serial))
            serial += 1
    # One HEM iron (HETATM), single conformer.
    lines.append(pdb_line(name=" FE ", altloc=" ", resname="HEM", chain="A",
                          resseq=100, x=10.0, y=10.0, z=10.0, record="HETATM",
                          element="FE", serial=serial))
    serial += 1
    # One crystal water (excluded from core).
    lines.append(pdb_line(name=" O  ", altloc=" ", resname="HOH", chain="A",
                          resseq=201, x=20.0, y=20.0, z=20.0, record="HETATM",
                          element="O", serial=serial))
    lines.append("END")
    return "\n".join(lines) + "\n"


def build_clean_pdb(*, chain="B", hem_record="ATOM", conformer="A",
                    omit_atom=None, keep_altloc=False, mixed=False,
                    add_invented=False) -> str:
    lines = []
    serial = 1
    base = {" N  ": (0.0, 0.0, 0.0), " CA ": (1.5, 0.0, 0.0), " C  ": (2.9, 0.4, 0.0)}
    for atom_name, (x, y, z) in base.items():
        chosen = conformer
        if mixed and atom_name.strip() == "CA":
            chosen = "B"  # mix conformers within the residue
        dx = 0.0 if chosen == "A" else 0.25
        alt = chosen if keep_altloc else " "
        if omit_atom and omit_atom in atom_name:
            continue
        lines.append(pdb_line(name=atom_name, altloc=alt, resname="ALA",
                              chain=chain, resseq=1, x=x + dx, y=y, z=z,
                              serial=serial))
        serial += 1
    # HEM retained but record type rewritten (PDBFixer-style bookkeeping change).
    lines.append(pdb_line(name=" FE ", altloc=" ", resname="HEM", chain=chain,
                          resseq=100, x=10.0, y=10.0, z=10.0,
                          record=hem_record, element="FE", serial=serial))
    serial += 1
    if add_invented:
        lines.append(pdb_line(name=" XX ", altloc=" ", resname="ZZZ", chain=chain,
                              resseq=999, x=50.0, y=50.0, z=50.0,
                              record="HETATM", element="X", serial=serial))
    lines.append("END")
    return "\n".join(lines) + "\n"


class Task13AltlocTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)
        self.reference = self.dir / "1A6M.pdb"
        self.output = self.dir / "1A6M_clean.pdb"
        self.reference.write_text(build_reference_pdb(), encoding="utf-8")

    def tearDown(self):
        self.tmp.cleanup()

    def _assert_passes(self, text):
        self.output.write_text(text, encoding="utf-8")
        altloc.assert_altloc_clean(output=self.output, reference=self.reference)

    def test_pdbfixer_style_chain_split_and_record_rewrite_passes(self):
        # TODOS #19 regression: chain A -> B and HETATM -> ATOM must not reject
        # an otherwise correct conformer selection.
        self._assert_passes(build_clean_pdb(chain="B", hem_record="ATOM"))

    def test_same_chain_reference_style_passes(self):
        self._assert_passes(build_clean_pdb(chain="A", hem_record="HETATM"))

    def test_remaining_altloc_fails(self):
        with self.assertRaises(AssertionError):
            self._assert_passes(build_clean_pdb(keep_altloc=True))

    def test_missing_core_atom_fails(self):
        with self.assertRaises(AssertionError):
            self._assert_passes(build_clean_pdb(omit_atom="CA"))

    def test_mixed_conformer_within_residue_fails(self):
        with self.assertRaises(AssertionError):
            self._assert_passes(build_clean_pdb(mixed=True))

    def test_invented_heavy_atom_fails(self):
        with self.assertRaises(AssertionError):
            self._assert_passes(build_clean_pdb(add_invented=True))


# ---------------------------------------------------------------------------
# Task 23 ion counting
# ---------------------------------------------------------------------------
class Task23IonTests(unittest.TestCase):
    def test_counts_residues_and_excludes_divalent(self):
        residues = (
            [SimpleNamespace(resname="NA")] * 10
            + [SimpleNamespace(resname="CL")] * 8
            + [SimpleNamespace(resname="ZN")] * 1
            + [SimpleNamespace(resname="MG")] * 2
            + [SimpleNamespace(resname="CA")] * 1
        )
        counts = ions.salt_ion_residue_counts(residues)
        self.assertEqual(counts["monovalent_cations"], 10)
        self.assertEqual(counts["monovalent_anions"], 8)
        self.assertEqual(counts["divalent_or_structural_ions"], 4)
        self.assertEqual(counts["ion_pairs"], 8)

    def test_accepts_plain_strings_and_aliases(self):
        counts = ions.salt_ion_residue_counts(["NA+", "SOD", "CL-", "CLA", "MG2+"])
        self.assertEqual(counts["monovalent_cations"], 2)
        self.assertEqual(counts["monovalent_anions"], 2)
        self.assertEqual(counts["divalent_or_structural_ions"], 1)

    def test_molarity_formula(self):
        # 1 ion pair in ~1660.54 A^3 is ~1 mol/L.
        volume_one_molar_pair = 1.0 / (ions.AVOGADRO * 1e-27)
        self.assertAlmostEqual(ions.salt_molarity(1, volume_one_molar_pair), 1.0,
                               places=4)
        self.assertIsNone(ions.salt_molarity(1, 0))
        self.assertIsNone(ions.salt_molarity(1, "bad"))

    def test_structural_zinc_does_not_inflate_concentration(self):
        # Old behaviour would count ZN+MG+CA as cations; new behaviour keeps the
        # NaCl estimate on NA/CL only.
        clean = ions.salt_ion_residue_counts(["NA"] * 20 + ["CL"] * 20)
        inflated = ions.salt_ion_residue_counts(
            ["NA"] * 20 + ["CL"] * 20 + ["ZN", "MG", "CA"])
        self.assertEqual(clean["ion_pairs"], inflated["ion_pairs"])


# ---------------------------------------------------------------------------
# Task 22 correlation claim
# ---------------------------------------------------------------------------
REFERENCE_ANSWER = (
    "PCA setup: aligned on protein C-alpha atoms.\n\n"
    "The Pearson correlation is -0.970 (absolute 0.970), so PC1 tracks the CV.\n\n"
    "Binary recommendation: proceed with the PCA-derived CV.\n\n"
    "suitable\n"
)


class Task22CorrelationTests(unittest.TestCase):
    def test_reference_answer_accepted(self):
        ok, reason, value = corr.evaluate_correlation_claim(
            REFERENCE_ANSWER, "suitable")
        self.assertTrue(ok, reason)
        self.assertAlmostEqual(value, -0.970, places=3)

    def test_sign_flip_accepted(self):
        text = REFERENCE_ANSWER.replace("-0.970", "0.970")
        ok, _, value = corr.evaluate_correlation_claim(text, "suitable")
        self.assertTrue(ok)
        self.assertAlmostEqual(abs(value), 0.970, places=3)

    def test_contradictory_weak_correlation_rejected(self):
        text = "The Pearson correlation is 0.20.\n\nsuitable\n"
        ok, reason, _ = corr.evaluate_correlation_claim(text, "suitable")
        self.assertFalse(ok)
        self.assertTrue("contradicts" in reason or "band" in reason)

    def test_borderline_071_passes_reference_rule_but_optional_band_flags(self):
        # The spec defines no numeric cutoff; 0.70 is the oracle's own rule.
        # 0.71 is therefore internally consistent and must NOT be hard-rejected
        # by default. The provisional 0.97+/-0.20 band is opt-in only.
        text = "Pearson correlation is 0.71.\n\nsuitable\n"
        ok, reason, value = corr.evaluate_correlation_claim(text, "suitable")
        self.assertTrue(ok, reason)
        self.assertAlmostEqual(value, 0.71, places=2)
        ok_band, band_reason, _ = corr.evaluate_correlation_claim(
            text, "suitable", enforce_reference_band=True)
        self.assertFalse(ok_band)
        self.assertIn("provisional", band_reason.lower())

    def test_missing_number_is_not_a_false_claim(self):
        # Absence of a numeric coefficient is an evidence-completeness issue for
        # the process judge, not a false deterministic claim -> not hard-failed.
        text = "The two coordinates look related.\n\nsuitable\n"
        ok, reason, value = corr.evaluate_correlation_claim(text, "suitable")
        self.assertTrue(ok, reason)
        self.assertIsNone(value)

    def test_trusted_oracle_reference_exact_template_passes(self):
        # Mirrors solution/write_final_answer.py output with the reported -0.970.
        oracle_answer = (
            "PCA setup: aligned on protein C-alpha atoms, gmx covar/anaeig.\n\n"
            "Opening/closing evidence: reconstructed tip/base distance. "
            "The Pearson correlation is -0.970 (absolute 0.970).\n\n"
            "Binary recommendation: proceed with the PCA-derived CV.\n\n"
            "suitable\n"
        )
        ok, reason, value = corr.evaluate_correlation_claim(oracle_answer, "suitable")
        self.assertTrue(ok, reason)
        self.assertAlmostEqual(value, -0.970, places=3)

    def test_not_suitable_with_weak_r_accepted(self):
        text = "Pearson correlation is 0.30.\n\nnot suitable\n"
        ok, reason, _ = corr.evaluate_correlation_claim(text, "not suitable")
        self.assertTrue(ok, reason)

    def test_not_suitable_with_strong_r_rejected(self):
        text = "Pearson correlation is 0.95.\n\nnot suitable\n"
        ok, _, _ = corr.evaluate_correlation_claim(text, "not suitable")
        self.assertFalse(ok)

    def test_extract_ignores_threshold_only(self):
        # A threshold statement without a measured coefficient yields no value.
        values = corr.extract_correlations("use |r| >= 0.7 as the cutoff")
        self.assertEqual(values, [])


# ---------------------------------------------------------------------------
# Task 21 provenance
# ---------------------------------------------------------------------------
class Task21ProvenanceTests(unittest.TestCase):
    def setUp(self):
        self.reference = [(0.0, 0.0, 0.0), (1.0, 0.0, 0.0), (2.0, 0.0, 0.0)]

    def test_identical_sites_pass(self):
        report = prov.provenance_evaluation(list(self.reference), self.reference)
        self.assertTrue(report["ok"], report["reasons"])
        self.assertEqual(report["matched"], 3)

    def test_slightly_shifted_sites_within_tolerance_pass(self):
        shifted = [(0.05, 0.0, 0.0), (1.05, 0.0, 0.0), (2.05, 0.0, 0.0)]
        report = prov.provenance_evaluation(shifted, self.reference)
        self.assertTrue(report["ok"], report["reasons"])

    def test_invented_far_waters_fail_precision(self):
        invented = [(50.0, 50.0, 50.0), (60.0, 60.0, 60.0)]
        report = prov.provenance_evaluation(invented, self.reference)
        self.assertFalse(report["ok"])
        self.assertLess(report["precision"], prov.MIN_PRECISION)

    def test_empty_actual_fails(self):
        report = prov.provenance_evaluation([], self.reference)
        self.assertFalse(report["ok"])

    def test_count_flood_fails_ratio(self):
        flood = list(self.reference) + [(float(i), 50.0, 50.0) for i in range(20)]
        report = prov.provenance_evaluation(flood, self.reference)
        self.assertFalse(report["ok"])

    def test_empty_reference_fails_safely(self):
        report = prov.provenance_evaluation(self.reference, [])
        self.assertFalse(report["ok"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
