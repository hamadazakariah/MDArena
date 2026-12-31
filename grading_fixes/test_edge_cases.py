"""Phase-2 edge-case tests for the four MDArena grading fixes.

Focus: cross-chain identity collisions (Task 13), realistic ion naming / missing
volume (Task 23), correlation boundary values (Task 22), and provenance
precision/ratio/distance boundaries (Task 21). Also validates assumptions on the
REAL 1A6M and Task-21 GRO artifacts.
"""
from __future__ import annotations

import importlib.util
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[1]
TASKS = ROOT / "tasks"


def load_helper(module_name: str, rel: str):
    path = TASKS / rel
    spec = importlib.util.spec_from_file_location(module_name, path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[module_name] = module
    spec.loader.exec_module(module)
    return module


altloc = load_helper(
    "altloc_edge", "13_altloc_clean/tests/correctness/helpers/altloc_checks.py")
ions = load_helper(
    "ions_edge", "23_a2ar_membrane_equilibration/tests/correctness/helpers/ion_concentration.py")
corr = load_helper(
    "corr_edge", "22_traj_ana_pept2_pca_cv_suitability/tests/correctness/helpers/correlation_checks.py")
prov = load_helper(
    "prov_edge", "21_water_transfer_ox2r/tests/correctness/helpers/provenance_checks.py")


def pdb_line(name=" CA ", altloc=" ", resname="ALA", chain="A", resseq=1,
             icode=" ", x=0.0, y=0.0, z=0.0, record="ATOM", element="C", serial=1):
    return (
        f"{record:<6s}{serial:5d} {name:4s}{altloc:1s}{resname:3s} "
        f"{chain:1s}{resseq:4d}{icode:1s}   "
        f"{x:8.3f}{y:8.3f}{z:8.3f}  1.00 20.00           {element:>2s}"
    )


def write_pdb(directory: Path, name: str, text: str) -> Path:
    path = directory / name
    path.write_text(text, encoding="utf-8")
    return path


# ---------------------------------------------------------------------------
# Task 13 — cross-chain identity safety
# ---------------------------------------------------------------------------
class Task13CrossChainTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def _two_chain_no_altloc(self, chain_a="A", chain_b="B"):
        lines, serial = [], 1
        atoms = [(" N  ", 0.0), (" CA ", 1.5), (" C  ", 2.9)]
        for chain in (chain_a, chain_b):
            for atom_name, x in atoms:
                lines.append(pdb_line(name=atom_name, chain=chain, resseq=1,
                                      x=x, serial=serial))
                serial += 1
        lines.append("END")
        return "\n".join(lines) + "\n"

    def test_duplicate_residue_numbering_across_chains_passes(self):
        ref = write_pdb(self.dir, "ref.pdb", self._two_chain_no_altloc())
        out = write_pdb(self.dir, "out.pdb", self._two_chain_no_altloc())
        altloc.assert_altloc_clean(output=out, reference=ref)  # must not raise

    def test_chain_rewrite_across_two_chains_passes(self):
        ref = write_pdb(self.dir, "ref.pdb", self._two_chain_no_altloc("A", "B"))
        out = write_pdb(self.dir, "out.pdb", self._two_chain_no_altloc("X", "Y"))
        altloc.assert_altloc_clean(output=out, reference=ref)

    def test_true_duplicate_atom_record_still_fails(self):
        text = self._two_chain_no_altloc()
        # Duplicate the first line verbatim (same chain/residue/atom).
        lines = text.splitlines()
        lines.insert(1, lines[0])
        out_text = "\n".join(lines) + "\n"
        ref = write_pdb(self.dir, "ref.pdb", self._two_chain_no_altloc())
        out = write_pdb(self.dir, "out.pdb", out_text)
        with self.assertRaises(AssertionError):
            altloc.assert_altloc_clean(output=out, reference=ref)

    def _two_chain_altloc(self, output_altloc_blank=True):
        ref_lines, out_lines, serial = [], [], 1
        atoms = [(" N  ", 0.0), (" CA ", 1.5), (" C  ", 2.9)]
        for chain in ("A", "B"):
            for atom_name, x in atoms:
                for alt, dx in (("A", 0.0), ("B", 0.25)):
                    ref_lines.append(pdb_line(
                        name=atom_name, altloc=alt, chain=chain, resseq=1,
                        x=x + dx, serial=serial))
                    serial += 1
                # Collapsed output keeps conformer A coordinates, altloc blank.
                out_lines.append(pdb_line(
                    name=atom_name,
                    altloc=" " if output_altloc_blank else "A",
                    chain=chain, resseq=1, x=x, serial=serial))
                serial += 1
        ref_lines.append("END")
        out_lines.append("END")
        return "\n".join(ref_lines) + "\n", "\n".join(out_lines) + "\n"

    def test_altloc_residue_reused_numbering_two_chains(self):
        ref_text, out_text = self._two_chain_altloc()
        ref = write_pdb(self.dir, "ref.pdb", ref_text)
        out = write_pdb(self.dir, "out.pdb", out_text)
        # Multiplicity-aware altloc check expects 2 atoms per chemical identity.
        altloc.assert_altloc_clean(output=out, reference=ref)

    def test_real_1a6m_identity_does_not_span_chains_and_collapse_passes(self):
        import collections
        real_ref = (TASKS / "13_altloc_clean/tests/correctness/expected_outputs"
                    "/reference/1A6M.pdb")
        if not real_ref.exists():
            self.skipTest("real 1A6M reference absent")
        atoms = altloc._parse_pdb(real_ref)
        core = [a for a in atoms if a.resname not in altloc.WATER_OR_BUFFER_RESNAMES]
        chains = sorted({a.chain_id for a in core})

        # A/B altloc branches legitimately share a chemical identity, so raw
        # duplicate identities are expected. The collision that matters for the
        # chain-agnostic key is one identity appearing on DIFFERENT chains.
        chains_by_identity = collections.defaultdict(set)
        for atom in core:
            chains_by_identity[atom.identity].add(atom.chain_id)
        cross_chain = {k: v for k, v in chains_by_identity.items() if len(v) > 1}
        self.assertEqual(cross_chain, {},
                         f"identity spans multiple chains: {list(cross_chain.items())[:5]}")

        # End-to-end on the real structure with the multiplicity-aware helper:
        # collapse to conformer A, blank altloc, then verify (plain + rewritten).
        lines = real_ref.read_text(encoding="utf-8", errors="replace").splitlines()

        def collapse(rewrite):
            kept = []
            for line in lines:
                if not line.startswith(("ATOM  ", "HETATM")):
                    kept.append(line)
                    continue
                flag = line[16]
                if flag not in (" ", "A"):
                    continue
                if flag == "A":
                    line = line[:16] + " " + line[17:]
                if rewrite:
                    if line.startswith("HETATM"):
                        line = "ATOM  " + line[6:]
                    line = line[:21] + "B" + line[22:]
                kept.append(line)
            return "\n".join(kept) + "\n"

        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            plain = d / "plain.pdb"
            plain.write_text(collapse(False), encoding="utf-8")
            altloc.assert_altloc_clean(output=plain, reference=real_ref)
            rewritten = d / "rewritten.pdb"
            rewritten.write_text(collapse(True), encoding="utf-8")
            altloc.assert_altloc_clean(output=rewritten, reference=real_ref)
        self.assertGreaterEqual(len(chains), 1)


# ---------------------------------------------------------------------------
# Task 23 — ion naming / volume edge cases
# ---------------------------------------------------------------------------
class Task23IonEdgeTests(unittest.TestCase):
    def test_realistic_gromacs_na_cl_residues(self):
        residues = [SimpleNamespace(resname="NA")] * 40 + \
                   [SimpleNamespace(resname="CL")] * 34
        counts = ions.salt_ion_residue_counts(residues)
        self.assertEqual(counts["monovalent_cations"], 40)
        self.assertEqual(counts["monovalent_anions"], 34)
        self.assertEqual(counts["ion_pairs"], 34)
        self.assertEqual(counts["divalent_or_structural_ions"], 0)

    def test_unusual_names_and_lowercase(self):
        residues = ["na", "Na+", "SOD", "cl", "Cl-", "CLA", "MG", "ca2+", "ZN2+"]
        counts = ions.salt_ion_residue_counts(residues)
        self.assertEqual(counts["monovalent_cations"], 3)   # na, Na+, SOD
        self.assertEqual(counts["monovalent_anions"], 3)    # cl, Cl-, CLA
        self.assertEqual(counts["divalent_or_structural_ions"], 3)

    def test_missing_or_bad_volume(self):
        self.assertIsNone(ions.salt_molarity(10, 0))
        self.assertIsNone(ions.salt_molarity(10, -1))
        self.assertIsNone(ions.salt_molarity(10, None))
        self.assertIsNone(ions.salt_molarity(10, "unknown"))

    def test_divalent_do_not_change_pair_count(self):
        base = ions.salt_ion_residue_counts(["NA"] * 12 + ["CL"] * 12)
        extra = ions.salt_ion_residue_counts(
            ["NA"] * 12 + ["CL"] * 12 + ["MG", "CA", "ZN", "K+"])
        # K+ is monovalent -> adds a cation; divalent three excluded from pairs.
        self.assertEqual(base["ion_pairs"], extra["ion_pairs"])
        self.assertEqual(extra["divalent_or_structural_ions"], 3)
        self.assertEqual(extra["monovalent_cations"], 13)


# ---------------------------------------------------------------------------
# Task 22 — correlation boundary values
# ---------------------------------------------------------------------------
class Task22BoundaryTests(unittest.TestCase):
    def verdict_for(self, value):
        text = f"The Pearson correlation is {value:.3f}.\n\nsuitable\n"
        return corr.evaluate_correlation_claim(text, "suitable")

    def _band(self, value):
        text = f"The Pearson correlation is {value:.3f}.\n\nsuitable\n"
        return corr.evaluate_correlation_claim(
            text, "suitable", enforce_reference_band=True)

    def test_077_and_076_both_pass_justified_070_rule(self):
        # The hard criterion uses the reference solution's own 0.70 rule, so
        # both 0.76 and 0.77 are consistent; the 0.77 floor is NOT enforced.
        for value in (0.76, 0.77):
            ok, reason, parsed = self.verdict_for(value)
            self.assertTrue(ok, f"{value}: {reason}")
            self.assertAlmostEqual(parsed, value, places=2)

    def test_optional_band_boundary_is_077_inclusive(self):
        self.assertTrue(self._band(0.77)[0])
        self.assertFalse(self._band(0.76)[0])

    def test_limits_plus_minus_one_accepted(self):
        self.assertTrue(self.verdict_for(1.0)[0])
        self.assertTrue(self.verdict_for(-1.0)[0])

    def test_zero_and_069_rejected_for_suitable(self):
        self.assertFalse(self.verdict_for(0.0)[0])
        self.assertFalse(self.verdict_for(0.69)[0])

    def test_threshold_070_consistent_by_default_band_flags(self):
        # 0.70 satisfies the reference solution's own decision rule -> default
        # criterion passes. The provisional band (off by default) flags it.
        ok, reason, _ = self.verdict_for(0.70)
        self.assertTrue(ok, reason)
        ok_band, band_reason, _ = self._band(0.70)
        self.assertFalse(ok_band)
        self.assertIn("provisional", band_reason.lower())

    def test_out_of_range_number_not_extracted(self):
        # A malformed coefficient > 1 is ignored by the extractor.
        values = corr.extract_correlations("correlation is 1.500")
        self.assertEqual(values, [])


# ---------------------------------------------------------------------------
# Task 21 — provenance precision / ratio / distance boundaries
# ---------------------------------------------------------------------------
class Task21BoundaryTests(unittest.TestCase):
    def test_distance_boundary_inclusive(self):
        ref = [(0.0, 0.0, 0.0)]
        self.assertTrue(prov.provenance_evaluation([(0.20, 0.0, 0.0)], ref)["ok"])
        report = prov.provenance_evaluation([(0.2001, 0.0, 0.0)], ref)
        self.assertFalse(report["ok"])

    def test_precision_definition_8_of_10(self):
        refs = [(float(i), 0.0, 0.0) for i in range(10)]
        actual = [(float(i), 0.0, 0.0) for i in range(8)] + \
                 [(99.0, 99.0, 99.0), (100.0, 100.0, 100.0)]
        report = prov.provenance_evaluation(actual, refs)
        self.assertAlmostEqual(report["precision"], 0.8, places=3)
        self.assertTrue(report["ok"], report["reasons"])

    def test_precision_7_of_10_fails(self):
        refs = [(float(i), 0.0, 0.0) for i in range(10)]
        actual = [(float(i), 0.0, 0.0) for i in range(7)] + \
                 [(90.0 + i, 90.0, 90.0) for i in range(3)]
        report = prov.provenance_evaluation(actual, refs)
        self.assertFalse(report["ok"])

    def test_ratio_boundaries(self):
        refs = [(float(i), 0.0, 0.0) for i in range(10)]
        # 5 waters, all matching -> ratio 0.5 inclusive, precision 1.0
        r5 = prov.provenance_evaluation(refs[:5], refs)
        self.assertTrue(r5["ok"], r5["reasons"])
        # 4 -> ratio 0.4 fails
        r4 = prov.provenance_evaluation(refs[:4], refs)
        self.assertFalse(r4["ok"])
        # 15 points clustered near the 10 sites -> ratio 1.5 inclusive
        clustered = refs + [(0.01 * i, 0.01 * i, 0.0) for i in range(5)]
        r15 = prov.provenance_evaluation(clustered, refs)
        self.assertTrue(r15["ok"], r15["reasons"])
        # 16 -> ratio 1.6 fails
        clustered16 = clustered + [(0.02, 0.02, 0.0)]
        r16 = prov.provenance_evaluation(clustered16, refs)
        self.assertFalse(r16["ok"])

    def test_real_task21_artifact_self_provenance(self):
        t21 = TASKS / "21_water_transfer_ox2r"
        receptor_gro = t21 / "environment/inputs/receptor_structure.gro"
        expected_gro = t21 / "tests/correctness/expected_outputs/receptor_with_transferred_waters.gro"
        if not (receptor_gro.exists() and expected_gro.exists()):
            self.skipTest("Task 21 GRO artifacts absent")

        def parse_gro(path):
            lines = path.read_text(encoding="utf-8").splitlines()
            n = int(lines[1].strip())
            atoms = []
            for line in lines[2:2 + n]:
                atoms.append({
                    "resname": line[5:10].strip().upper(),
                    "name": line[10:15].strip().upper(),
                    "xyz": (float(line[20:28]), float(line[28:36]), float(line[36:44])),
                })
            return atoms

        water_names = {"O", "OW", "OH2", "OT"}
        receptor = parse_gro(receptor_gro)
        expected = parse_gro(expected_gro)
        rc = len(receptor)

        def waters(atoms):
            out = []
            for a in atoms[rc:]:
                nm = a["name"].lstrip("0123456789")
                if a["resname"] in {"HOH", "WAT", "SOL", "TIP3", "TIP3P"} and (
                        nm in water_names or nm.startswith("O")):
                    out.append(a["xyz"])
            return out

        ref_w = waters(expected)
        report = prov.provenance_evaluation(ref_w, ref_w)
        self.assertTrue(report["ok"], report["reasons"])
        self.assertEqual(report["matched"], len(ref_w))
        self.assertGreater(len(ref_w), 0)


if __name__ == "__main__":
    unittest.main(verbosity=2)
