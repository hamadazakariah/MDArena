#!/usr/bin/env bash
# Regression tests for release/canary_avx2.sh using a MOCK docker executable.
# No real Docker / network / production access is used.
#
# Run (Git Bash on Windows, or Linux):
#   bash release/tests/test_canary_avx2.sh
set -uo pipefail

TEST_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT="$(cd "$TEST_DIR/../.." && pwd)"
CANARY="$ROOT/release/canary_avx2.sh"

TMP_ROOT="$(mktemp -d)"
trap 'rm -rf "$TMP_ROOT"' EXIT
MOCK_BIN="$TMP_ROOT/mockbin"
mkdir -p "$MOCK_BIN"

# ---- mock docker -----------------------------------------------------------
cat > "$MOCK_BIN/docker" <<'MOCK_EOF'
#!/usr/bin/env bash
# Minimal docker stand-in: parses -v SRC:DST mounts and emulates solve outputs.
mode="${MOCK_DOCKER_MODE:-ok}"
fail_tasks="${MOCK_FAIL_TASK:-}"

app_host=""
sol_host=""
prev=""
for a in "$@"; do
  if [ "$prev" = "-v" ]; then
    case "$a" in
      *:/app)         app_host="${a%:/app}" ;;
      *:/solution)    sol_host="${a%:/solution}" ;;
      *:/solution:ro) sol_host="${a%:/solution:ro}" ;;
    esac
  fi
  prev="$a"
done

task="unknown"
if [[ "$sol_host" =~ /tasks/([0-9]+)_ ]]; then task="${BASH_REMATCH[1]}"; fi

case "$mode" in
  runfail)
    echo "mock docker: simulated daemon/run failure" >&2
    exit 1 ;;
  pullfail)
    echo "mock docker: pull access denied / manifest unknown" >&2
    exit 125 ;;
  noanswer)
    # Simulate a solve that exits 0 but writes no required output.
    exit 0 ;;
esac

# ok mode (or selective failure)
for ft in $fail_tasks; do
  if [ "$ft" = "$task" ]; then
    echo "mock solve failure for task $task" >&2
    exit 1
  fi
done

if [ -z "$app_host" ]; then echo "mock: no /app mount" >&2; exit 2; fi
mkdir -p "$app_host/outputs" "$app_host/middle"
printf 'MOCK final answer for task %s\n' "$task" > "$app_host/final_answer.txt"
case "$task" in
  13) printf 'MOCK PDB ATOM\n' > "$app_host/outputs/1A6M_clean.pdb" ;;
  21) printf 'MOCK GRO\n' > "$app_host/receptor_with_transferred_waters.gro" ;;
  22) printf 'frames\t1636\npearson_pc1_tip_base\t-0.97019851\n' > "$app_host/middle/correlation_summary.txt" ;;
  23) printf 'MOCK GROMACS GRO\n' > "$app_host/outputs/system.gro" ;;
  48) printf 'MOCK PLUMED\n' > "$app_host/outputs/plumed.dat" ;;
esac
exit 0
MOCK_EOF
chmod +x "$MOCK_BIN/docker"

# ---- tiny assert framework -------------------------------------------------
TESTS_RUN=0
TESTS_FAILED=0
ok()   { TESTS_RUN=$((TESTS_RUN+1)); printf '  ok - %s\n' "$1"; }
bad()  { TESTS_RUN=$((TESTS_RUN+1)); TESTS_FAILED=$((TESTS_FAILED+1)); printf '  NOT OK - %s\n' "$1"; }
assert_eq() { if [ "$1" = "$2" ]; then ok "$3"; else bad "$3 (expected '$2' got '$1')"; fi; }
assert_rc() { if [ "$1" -eq "$2" ]; then ok "$3"; else bad "$3 (expected rc=$2 got rc=$1)"; fi; }
assert_exists() { if [ -e "$1" ]; then ok "$2"; else bad "$2 (missing: $1)"; fi; }
assert_not_exists() { if [ ! -e "$1" ]; then ok "$2"; else bad "$2 (unexpected: $1)"; fi; }
assert_contains() { if grep -qF "$2" "$1" 2>/dev/null; then ok "$3"; else bad "$3 (pattern '$2' not in $1)"; fi; }

# run_canary <out_subdir> <mode> <fail_tasks> <args...>
run_canary() {
  local out_sub="$1" mode="$2" fail_tasks="$3"; shift 3
  local out_root="$TMP_ROOT/$out_sub"
  mkdir -p "$out_root"
  PATH="$MOCK_BIN:$PATH" \
  CANARY_OUT_ROOT="$out_root" \
  MOCK_DOCKER_MODE="$mode" \
  MOCK_FAIL_TASK="$fail_tasks" \
    bash "$CANARY" "$@" > "$TMP_ROOT/last-canary.out" 2>&1
  echo $?
}

latest_run_dir() { # <out_root> -> the newest timestamped run-YYYY... directory
  find "$1" -maxdepth 1 -type d -name 'run-[0-9]*' | sort | tail -1
}

echo "== canary regression tests =="

# 1. All tasks succeed (incl 48) -------------------------------------------
OUT1="$TMP_ROOT/o1"; RC1="$(run_canary o1 ok '' 13 21 22 23 48)"
assert_rc "$RC1" 0 "all tasks: canary exits 0"
RD1="$(latest_run_dir "$OUT1")"
assert_exists "$RD1/canary-summary.tsv" "summary written"
assert_eq "$(grep -c $'\tPASS$' "$RD1/canary-summary.tsv")" "5" "five PASS rows"
assert_exists "$RD1/48/app/outputs/plumed.dat" "task48 plumed.dat produced"
assert_exists "$RD1/22/app/middle/correlation_summary.txt" "task22 correlation produced"
assert_exists "$RD1/13/app/outputs/1A6M_clean.pdb" "task13 pdb produced"

# 2. One task fails (22) while others pass ----------------------------------
OUT2="$TMP_ROOT/o2"; RC2="$(run_canary o2 ok '22' 13 22 23)"
assert_rc "$RC2" 1 "one failing task -> aggregate nonzero"
RD2="$(latest_run_dir "$OUT2")"
assert_eq "$(grep -c $'\tPASS$' "$RD2/canary-summary.tsv")" "2" "two PASS rows"
assert_eq "$(grep -c $'\tFAIL$' "$RD2/canary-summary.tsv")" "1" "one FAIL row"
assert_contains "$RD2/canary-summary.tsv" $'22\t1\t0\tFAIL' "task22 recorded docker failure"
assert_exists "$RD2/13/docker.log" "task13 log preserved"

# 3. Multiple tasks fail (13, 21) -------------------------------------------
OUT3="$TMP_ROOT/o3"; RC3="$(run_canary o3 ok '13 21' 13 21 22 23)"
assert_rc "$RC3" 1 "multiple failures -> nonzero"
RD3="$(latest_run_dir "$OUT3")"
assert_eq "$(grep -c $'\tFAIL$' "$RD3/canary-summary.tsv")" "2" "two FAIL rows"
assert_eq "$(grep -c $'\tPASS$' "$RD3/canary-summary.tsv")" "2" "two PASS rows"

# 4. Docker command fails (all) --------------------------------------------
OUT4="$TMP_ROOT/o4"; RC4="$(run_canary o4 runfail '' 13)"
assert_rc "$RC4" 1 "docker run failure -> nonzero"
RD4="$(latest_run_dir "$OUT4")"
assert_contains "$RD4/canary-summary.tsv" $'13\t1\t0\tFAIL' "docker rc=1 recorded"

# 5. Image pull failure -----------------------------------------------------
OUT5="$TMP_ROOT/o5"; RC5="$(run_canary o5 pullfail '' 13)"
assert_rc "$RC5" 1 "pull failure -> nonzero"
RD5="$(latest_run_dir "$OUT5")"
assert_contains "$RD5/canary-summary.tsv" $'13\t125\t0\tFAIL' "pull rc=125 recorded"

# 6. Missing final_answer (docker rc0 but no outputs) -----------------------
OUT6="$TMP_ROOT/o6"; RC6="$(run_canary o6 noanswer '' 13)"
assert_rc "$RC6" 1 "missing outputs -> nonzero"
RD6="$(latest_run_dir "$OUT6")"
assert_contains "$RD6/canary-summary.tsv" $'13\t0\t0\tFAIL' "outputs_ok=0 with docker rc=0"
assert_not_exists "$RD6/13/app/final_answer.txt" "no fabricated final answer"

# 7. Stale final_answer from an old run must not be reused ------------------
OUT7="$TMP_ROOT/o7"
OLD="$OUT7/run-OLD-0000/13/app"
mkdir -p "$OLD"
printf 'OLD STALE ANSWER\n' > "$OLD/final_answer.txt"
RC7="$(run_canary o7 noanswer '' 13)"
assert_rc "$RC7" 1 "stale scenario still fails the new run"
RD7="$(latest_run_dir "$OUT7")"
case "$RD7" in *run-OLD-0000) bad "new run reused OLD directory" ;; *) ok "new unique run dir differs from OLD" ;; esac
assert_not_exists "$RD7/13/app/final_answer.txt" "new run has no answer (not copied from old)"
assert_exists "$OLD/final_answer.txt" "old run directory preserved"
assert_contains "$OLD/final_answer.txt" "OLD STALE ANSWER" "old answer content intact"

# 8. Unknown task id --------------------------------------------------------
OUT8="$TMP_ROOT/o8"; RC8="$(run_canary o8 ok '' 99)"
assert_rc "$RC8" 1 "unknown task -> nonzero"
RD8="$(latest_run_dir "$OUT8")"
assert_contains "$RD8/canary-summary.tsv" "UNKNOWN_TASK" "unknown task recorded"

# 9. Task 48 explicit success ----------------------------------------------
OUT9="$TMP_ROOT/o9"; RC9="$(run_canary o9 ok '' 48)"
assert_rc "$RC9" 0 "task48 canary exits 0"
RD9="$(latest_run_dir "$OUT9")"
assert_exists "$RD9/48/app/outputs/plumed.dat" "task48 plumed.dat"
assert_exists "$RD9/48/app/final_answer.txt" "task48 final answer"

echo
if [ "$TESTS_FAILED" -ne 0 ]; then
  echo "CANARY TESTS: $TESTS_RUN run, $TESTS_FAILED FAILED"
  exit 1
fi
echo "CANARY TESTS: $TESTS_RUN/$TESTS_RUN passed"
