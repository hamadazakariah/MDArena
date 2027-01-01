#!/usr/bin/env bash
# AVX2 production canary — run Oracle solve.sh for Tasks 13/21/22/23 (and
# optionally 48 for the GROMACS 2024.3/PLUMED build) against the validated
# immutable AVX2 image.
#
# This is a PREPARED, repeatable canary. The equivalent Oracle runs already
# passed inside CI run 53063166512 on this exact image digest; this script lets a
# reviewer re-run them after promotion or on any Docker host.
#
# Usage (from the repository root):
#   bash release/canary_avx2.sh                 # 13 21 22 23
#   bash release/canary_avx2.sh 13 21 22 23 48  # include Task 48 (2024.3)
#
# Requirements: docker, linux/amd64. No production tag is pushed.
set -uo pipefail

IMAGE="${CANARY_IMAGE:-ghcr.io/hamadazakariah/mdarena@sha256:be953dbed2e1f603dbc77c36b15fb3dc9b58fdfaf194e6c9cbe68232624c1bf6}"
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
OUT="$ROOT/release/canary-runs"
mkdir -p "$OUT"

# task-id -> task directory
declare -A DIR=(
  [13]="tasks/13_altloc_clean"
  [21]="tasks/21_water_transfer_ox2r"
  [22]="tasks/22_traj_ana_pept2_pca_cv_suitability"
  [23]="tasks/23_a2ar_membrane_equilibration"
  [48]="tasks/48_cb7_10_alchemical_metadynamics"
)
TASKS=("${@:-13 21 22 23}")
# When invoked with no args under `set -u`, expand the default list safely.
if [ "$#" -eq 0 ]; then TASKS=(13 21 22 23); fi

SUMMARY="$OUT/canary-summary.tsv"
echo -e "task\trc\tfinal_answer" > "$SUMMARY"

for t in "${TASKS[@]}"; do
  tdir="${DIR[$t]:-}"
  if [ -z "$tdir" ] || [ ! -d "$ROOT/$tdir" ]; then
    echo "::error::unknown or missing task $t ($tdir)"; echo -e "$t\t99\tmissing-dir" >> "$SUMMARY"; continue
  fi
  scratch="$OUT/$t/app"
  mkdir -p "$scratch"
  echo "===== CANARY TASK $t ($tdir) ====="
  docker run --rm --platform linux/amd64 \
    -v "$scratch:/app" \
    -v "$ROOT/$tdir/environment/inputs:/app/inputs:ro" \
    -v "$ROOT/$tdir/solution:/solution:ro" \
    "$IMAGE" bash /solution/solve.sh 2>&1 | tee "$OUT/canary-$t.log"
  rc=${PIPESTATUS[0]}
  cp -f "$scratch/final_answer.txt" "$OUT/final_answer-$t.txt" 2>/dev/null || true
  echo -e "$t\t$rc\t$([ -f "$OUT/final_answer-$t.txt" ] && echo yes || echo no)" >> "$SUMMARY"
  echo "TASK $t RC=$rc"
done

echo "===== CANARY SUMMARY ====="
column -t -s $'\t' "$SUMMARY" || cat "$SUMMARY"
echo "Logs and per-task /app outputs under: $OUT"
