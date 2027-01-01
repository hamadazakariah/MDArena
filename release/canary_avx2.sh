#!/usr/bin/env bash
# AVX2 production canary — run Oracle solve.sh for Tasks 13/21/22/23
# (and optional Task 48 for the GROMACS 2024.3/PLUMED build) against the
# validated immutable AVX2 image.
#
# Hardened release-candidate version:
#   * every invocation writes to a NEW unique run directory (stale
#     final_answer.txt from an older run can never be reused as evidence);
#   * previous runs/logs are preserved (never deleted);
#   * each task's docker exit code and output-file validation are recorded;
#   * all requested independent tasks run even if one fails;
#   * the script exits non-zero if ANY task fails or misses required outputs.
#
# Usage (from the repository root):
#   bash release/canary_avx2.sh                 # 13 21 22 23
#   bash release/canary_avx2.sh 13 21 22 23 48  # include Task 48 (2024.3)
#
# Test hooks (used by release/tests/test_canary_avx2.sh):
#   CANARY_OUT_ROOT  parent dir for run directories (default: release/canary-runs)
#   CANARY_IMAGE     docker image reference
#   MOCK_DOCKER_*    consumed only by the test mock placed earlier on PATH.
#
# Requirements: docker (or a mock docker on PATH for unit tests), bash >= 4.
set -uo pipefail

CANARY_IMAGE="${CANARY_IMAGE:-ghcr.io/hamadazakariah/mdarena@sha256:be953dbed2e1f603dbc77c36b15fb3dc9b58fdfaf194e6c9cbe68232624c1bf6}"

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT="$(cd "$SCRIPT_DIR/.." && pwd)"
OUT_ROOT="${CANARY_OUT_ROOT:-$ROOT/release/canary-runs}"

# Unique, run-specific directory. Include PID + RANDOM so concurrent invocations
# never collide and a stale answer from a previous run cannot be read.
RUN_STAMP="$(date -u +%Y%m%dT%H%M%SZ)"
RUN_DIR="$OUT_ROOT/run-${RUN_STAMP}-$$-${RANDOM}"
mkdir -p "$RUN_DIR"
SUMMARY="$RUN_DIR/canary-summary.tsv"
echo -e "task\tdocker_rc\toutputs_ok\tresult" > "$SUMMARY"

# Task id -> task directory (relative to repo root).
task_dir_for() {
  case "$1" in
    13) echo "tasks/13_altloc_clean" ;;
    21) echo "tasks/21_water_transfer_ox2r" ;;
    22) echo "tasks/22_traj_ana_pept2_pca_cv_suitability" ;;
    23) echo "tasks/23_a2ar_membrane_equilibration" ;;
    48) echo "tasks/48_cb7_10_alchemical_metadynamics" ;;
    *)  echo "" ;;
  esac
}

# Required output files (relative to the task's /app scratch root).
# final_answer.txt is the common Oracle contract; extra artifacts are listed
# only where the solution writes a known, stable path.
required_outputs() {
  case "$1" in
    13) echo "final_answer.txt outputs/1A6M_clean.pdb" ;;
    21) echo "final_answer.txt receptor_with_transferred_waters.gro" ;;
    22) echo "final_answer.txt middle/correlation_summary.txt" ;;
    23) echo "final_answer.txt outputs/system.gro" ;;
    48) echo "final_answer.txt outputs/plumed.dat" ;;
    *)  echo "final_answer.txt" ;;
  esac
}

if [ "$#" -gt 0 ]; then
  TASKS=("$@")
else
  TASKS=(13 21 22 23)
fi

FAILED=0
TOTAL=0

for t in "${TASKS[@]}"; do
  TOTAL=$((TOTAL + 1))
  tdir="$(task_dir_for "$t")"
  TASK_DIR="$RUN_DIR/$t"
  APP_HOST="$TASK_DIR/app"
  mkdir -p "$APP_HOST"
  DOCKER_LOG="$TASK_DIR/docker.log"

  if [ -z "$tdir" ] || [ ! -d "$ROOT/$tdir" ]; then
    echo "::error::Unknown or missing task id '$t' (dir='$tdir')"
    echo -e "$t\t99\t0\tUNKNOWN_TASK" >> "$SUMMARY"
    FAILED=$((FAILED + 1))
    continue
  fi

  INPUTS="$ROOT/$tdir/environment/inputs"
  SOLUTION="$ROOT/$tdir/solution"

  echo "===== CANARY TASK $t ($tdir) ====="
  # The mock-docker unit tests intercept this call; in production this runs the
  # Oracle solve.sh inside the immutable AVX2 image.
  docker run --rm --platform linux/amd64 \
    -v "$APP_HOST:/app" \
    -v "$INPUTS:/app/inputs:ro" \
    -v "$SOLUTION:/solution:ro" \
    "$CANARY_IMAGE" bash /solution/solve.sh > "$DOCKER_LOG" 2>&1
  DOCKER_RC=$?

  OUTPUTS_OK=1
  MISSING=""
  if [ "$DOCKER_RC" -ne 0 ]; then
    OUTPUTS_OK=0
  else
    for rel in $(required_outputs "$t"); do
      if [ ! -s "$APP_HOST/$rel" ]; then
        OUTPUTS_OK=0
        MISSING="$MISSING $rel"
      fi
    done
  fi

  # Convenience copy of the final answer next to the task dir.
  if [ -f "$APP_HOST/final_answer.txt" ]; then
    cp -f "$APP_HOST/final_answer.txt" "$TASK_DIR/final_answer.txt"
  fi

  if [ "$DOCKER_RC" -eq 0 ] && [ "$OUTPUTS_OK" -eq 1 ]; then
    RESULT="PASS"
    echo "TASK $t PASS (docker rc=0, required outputs present)"
  else
    RESULT="FAIL"
    FAILED=$((FAILED + 1))
    if [ "$DOCKER_RC" -ne 0 ]; then
      echo "::error::Task $t docker/Oracle failed rc=$DOCKER_RC (see $DOCKER_LOG)"
    else
      echo "::error::Task $t missing/empty required output(s):$MISSING (see $DOCKER_LOG)"
    fi
  fi

  echo -e "$t\t$DOCKER_RC\t$OUTPUTS_OK\t$RESULT" >> "$SUMMARY"
done

echo
echo "===== CANARY SUMMARY ====="
if command -v column >/dev/null 2>&1; then
  column -t -s $'\t' "$SUMMARY"
else
  cat "$SUMMARY"
fi
echo
echo "Run directory (fresh, unique): $RUN_DIR"
echo "Per-task logs: $RUN_DIR/<task>/docker.log"
echo "Previous runs under $OUT_ROOT are preserved."

# Explicit aggregate exit status — a successful final echo must never hide a
# failed task.
if [ "$FAILED" -gt 0 ]; then
  echo "CANARY_RESULT=FAIL tasks=$TOTAL failed=$FAILED"
  exit 1
fi
echo "CANARY_RESULT=PASS tasks=$TOTAL failed=0"
exit 0
