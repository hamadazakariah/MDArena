#!/usr/bin/env bash
# Task 22 SIGILL portability diagnostic — portable AVX2_256 GROMACS image.
#
# Runs on the GitHub-hosted ubuntu-24.04 runner AFTER checkout. It:
#   1. builds environment/ with the AVX2_256 SIMD pin (already in Dockerfile),
#   2. pushes ONLY the unique tag ghcr.io/<owner>/mdarena:avx2-portable-<sha>,
#   3. records runner + container CPU evidence and both gmx SIMD banners,
#   4. runs `gmx select` (the SIGILL site) with BOTH GROMACS builds,
#   5. runs the real Oracle solve.sh for tasks 22 (primary), 13, 21, 23,
#   6. extracts the Task 22 correlation and compares |r| to 0.970 +/- 0.05.
#
# It never tags/pushes `latest`. Oracle failures are recorded, not hidden.
set -uo pipefail

OWNER="$(echo "${IMAGE_OWNER:-hamadazakariah}" | tr '[:upper:]' '[:lower:]')"
SHA="${GITHUB_SHA:-local}"
TAG="avx2-portable-${SHA}"
IMAGE="ghcr.io/${OWNER}/mdarena:${TAG}"
ROOT="$(pwd)"
LOG="$ROOT/diagnostic-logs"
RUNS="$ROOT/diagnostic-runs"
mkdir -p "$LOG" "$RUNS"
SUMMARY="$LOG/summary.tsv"
echo -e "phase\ttarget\texit\tresult" > "$SUMMARY"

T13="tasks/13_altloc_clean"
T21="tasks/21_water_transfer_ox2r"
T22="tasks/22_traj_ana_pept2_pca_cv_suitability"
T23="tasks/23_a2ar_membrane_equilibration"

log() { echo "===== $* =====" | tee -a "$LOG/progress.log"; }

PRIMARY_OK=1

# ---------------------------------------------------------------------------
# 1. BUILD (unique experimental tag only)
# ---------------------------------------------------------------------------
log "BUILD $IMAGE"
docker build --platform linux/amd64 -t "$IMAGE" environment 2>&1 | tee "$LOG/build.log"
BUILD_RC=${PIPESTATUS[0]}
echo -e "build\timage\t$BUILD_RC\t$IMAGE" >> "$SUMMARY"
if [ "$BUILD_RC" -ne 0 ]; then
  echo "::error::portable image build failed rc=$BUILD_RC"
  exit 10
fi

{
  echo "## CMake SIMD / CPU detection (both GROMACS builds)"
  grep -E "Detected best SIMD|Detected build CPU (brand|vendor|family|model|stepping)|march=|GMX_SIMD" "$LOG/build.log" | tail -60 || true
} > "$LOG/build-simd-evidence.txt"
cat "$LOG/build-simd-evidence.txt"

if grep -q "Detected best SIMD instructions for this CPU - AVX_512" "$LOG/build.log"; then
  echo "::error::Build still selected AVX_512 despite GMX_SIMD=AVX2_256 pin"
  PRIMARY_OK=0
fi
if grep -q "AVX2_256" "$LOG/build.log"; then
  echo "BUILD_SIMD_EVIDENCE=AVX2_256_PRESENT" | tee -a "$LOG/build-simd-evidence.txt"
else
  echo "::warning::AVX2_256 string not found in build log; inspect cmake output"
fi

# ---------------------------------------------------------------------------
# 2. PUSH unique tag; record immutable digest
# ---------------------------------------------------------------------------
log "PUSH $IMAGE"
docker push "$IMAGE" 2>&1 | tee "$LOG/push.log"
PUSH_RC=${PIPESTATUS[0]}
echo -e "push\timage\t$PUSH_RC\t$IMAGE" >> "$SUMMARY"
DIGEST="$(grep -oE 'sha256:[0-9a-f]{64}' "$LOG/push.log" | tail -1 || true)"
echo "EXPERIMENTAL_IMAGE=${IMAGE}" | tee "$LOG/image-digest.txt"
echo "EXPERIMENTAL_DIGEST=${DIGEST:-unknown}" | tee -a "$LOG/image-digest.txt"

# ---------------------------------------------------------------------------
# 3. Container hardware + both gmx versions + gmx select smoke
# ---------------------------------------------------------------------------
log "CONTAINER HARDWARE + GMX BANNERS + SELECT SMOKE"
set +e
docker run --rm --platform linux/amd64 \
  -v "$ROOT/tasks:/tasks:ro" \
  -v "$LOG:/logs" \
  "$IMAGE" bash -lc '
    set +e
    {
      echo "== uname =="; uname -a; uname -m
      echo "== cpu model =="; grep -m1 "model name" /proc/cpuinfo
      echo "== cpu flags (simd) =="
      grep -m1 "^flags" /proc/cpuinfo | tr " " "\n" | grep -E "^(avx|avx2|avx512f|avx512cd|avx512bw|avx512vl|avx512dq|fma|sse4_1)$" | sort -u | tr "\n" " "; echo
    } > /logs/container-hardware.txt 2>&1

    {
      echo "##### /opt/gromacs 2025.4 #####"
      /opt/gromacs/bin/gmx -version 2>&1
      echo
      echo "##### /opt/gromacs-plumed 2024.3 #####"
      /opt/gromacs-plumed/bin/gmx -version 2>&1
    } > /logs/gmx-versions.txt 2>&1

    TPR=/tasks/22_traj_ana_pept2_pca_cv_suitability/environment/inputs/topol.tpr

    /opt/gromacs/bin/gmx select -s "$TPR" -select "name CA" -on /tmp/ca2025.ndx \
      > /logs/select-2025.log 2>&1
    echo "$?" > /logs/select-2025.rc

    /opt/gromacs-plumed/bin/gmx select -s "$TPR" -select "name CA" -on /tmp/ca2024.ndx \
      > /logs/select-2024.log 2>&1
    echo "$?" > /logs/select-2024.rc

    echo "---- select 2025 tail ----" >> /logs/select-summary.txt
    tail -n 8 /logs/select-2025.log >> /logs/select-summary.txt 2>&1
    echo "SELECT_2025_RC=$(cat /logs/select-2025.rc)" >> /logs/select-summary.txt
    echo "---- select 2024 tail ----" >> /logs/select-summary.txt
    tail -n 8 /logs/select-2024.log >> /logs/select-summary.txt 2>&1
    echo "SELECT_2024_RC=$(cat /logs/select-2024.rc)" >> /logs/select-summary.txt
  '
CONTAINER_RC=$?
set -e
echo -e "container-diag\tgmx+select\t$CONTAINER_RC\t" >> "$SUMMARY"

SEL25="$(cat "$LOG/select-2025.rc" 2>/dev/null || echo missing)"
SEL24="$(cat "$LOG/select-2024.rc" 2>/dev/null || echo missing)"
echo "SELECT_2025_RC=$SEL25 SELECT_2024_RC=$SEL24" | tee -a "$SUMMARY"
# 132 = SIGILL is the bug we are hunting; 2025 build must succeed (0).
if [ "$SEL25" = "132" ] || [ "$SEL24" = "132" ]; then
  echo "::error::SIGILL (132) still occurs in gmx select on the portable image"
  PRIMARY_OK=0
fi
if [ "$SEL25" != "0" ]; then
  echo "::error::gmx select (GROMACS 2025.4) did not succeed rc=$SEL25"
  PRIMARY_OK=0
fi

# ---------------------------------------------------------------------------
# 4. Real Oracle solve.sh for a task, with /app scratch + ro inputs/solution
# ---------------------------------------------------------------------------
run_oracle() {
  local tid="$1" tdir="$2"
  local scratch="$RUNS/$tid"
  mkdir -p "$scratch/app"
  local inputs="$ROOT/$tdir/environment/inputs"
  local solution="$ROOT/$tdir/solution"
  log "ORACLE $tid ($tdir)"
  docker run --rm --platform linux/amd64 \
    -v "$scratch/app:/app" \
    -v "$inputs:/app/inputs:ro" \
    -v "$solution:/solution:ro" \
    "$IMAGE" bash /solution/solve.sh > "$LOG/oracle-$tid.log" 2>&1
  local rc=$?
  echo "$rc" > "$LOG/oracle-$tid.rc"
  echo -e "oracle\t$tid\t$rc\t" >> "$SUMMARY"
  cp -f "$scratch/app/final_answer.txt" "$LOG/final_answer-$tid.txt" 2>/dev/null || true
  cp -f "$scratch/app/middle/correlation_summary.txt" "$LOG/correlation-$tid.txt" 2>/dev/null || true
  echo "ORACLE_${tid}_RC=$rc"
  return 0
}

# Primary scientific task first.
run_oracle "22" "$T22"
# Lightweight regression protection for the other three touched tasks.
run_oracle "13" "$T13"
run_oracle "21" "$T21"
run_oracle "23" "$T23"

# ---------------------------------------------------------------------------
# 5. Task 22 correlation check vs trusted reference -0.970 +/- 0.05
# ---------------------------------------------------------------------------
CORR_FILE="$LOG/correlation-22.txt"
CORR_VALUE=""
if [ -f "$CORR_FILE" ]; then
  CORR_VALUE="$(grep -E '^pearson_pc1_tip_base' "$CORR_FILE" | head -1 | awk '{print $2}')"
fi
echo "CORRELATION_22=$CORR_VALUE" | tee "$LOG/correlation-check.txt"
if [ -n "$CORR_VALUE" ]; then
  python3 - "$CORR_VALUE" <<'PY' | tee -a "$LOG/correlation-check.txt"
import sys
r = float(sys.argv[1])
ok = abs(abs(r) - 0.970) <= 0.05
print(f"abs(r)={abs(r):.4f} reference=0.970 tolerance=0.05 -> {'PASS' if ok else 'FAIL'}")
sys.exit(0 if ok else 2)
PY
  CORR_RC=${PIPESTATUS[0]}
  echo -e "correlation\t22\t$CORR_RC\t$CORR_VALUE" >> "$SUMMARY"
else
  echo "::error::correlation_summary.txt missing or pearson key absent" | tee -a "$LOG/correlation-check.txt"
  echo -e "correlation\t22\t99\tmissing" >> "$SUMMARY"
  PRIMARY_OK=0
fi

# Final verdict line of task 22 answer.
if [ -f "$LOG/final_answer-22.txt" ]; then
  echo "---- task22 final answer tail ----" | tee -a "$LOG/correlation-check.txt"
  tail -n 4 "$LOG/final_answer-22.txt" | tee -a "$LOG/correlation-check.txt"
fi

# ---------------------------------------------------------------------------
# 6. Summary + ownership for artifact upload
# ---------------------------------------------------------------------------
log "SUMMARY"
column -t -s $'\t' "$SUMMARY" 2>/dev/null | tee "$LOG/summary-pretty.txt" || cat "$SUMMARY" | tee "$LOG/summary-pretty.txt"
sudo chown -R "$(id -u):$(id -g)" "$LOG" "$RUNS" 2>/dev/null || true

echo "PRIMARY_OK=$PRIMARY_OK"
if [ "$PRIMARY_OK" -ne 1 ]; then
  echo "::error::Primary portable-image checks failed; see diagnostic-logs/"
  exit 1
fi
echo "PORTABLE_DIAGNOSTIC_COMPLETE"
