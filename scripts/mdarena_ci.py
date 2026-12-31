#!/usr/bin/env python3
"""MDArena CI helper: dispatch / watch / collect GitHub Actions runs (stdlib only).

Usage, from the repo root:

    python scripts/mdarena_ci.py run 02_conc_diff_sys_traj
    python scripts/mdarena_ci.py run all
    python scripts/mdarena_ci.py watch 52871174899
    python scripts/mdarena_ci.py list

The GitHub token comes from GITHUB_TOKEN / GH_TOKEN if set, otherwise from
`git credential fill` (the Windows GCM login used for git push). Results are
downloaded to ci-artifacts/run-<id>/ and logged to RESULTS.md.
"""

import argparse
import json
import os
import ssl
import subprocess
import sys
import time
import urllib.error
import urllib.request
import zipfile
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_REPO = "hamadazakariah/MDArena"
WORKFLOW = "mdarena.yml"
API = "https://api.github.com"


# --------------------------------------------------------------------------- #
# HTTP helpers
# --------------------------------------------------------------------------- #
_SSL_CTX = None


def ssl_context():
    """TLS context. On Windows, trust the Windows ROOT store.

    Python's bundled default context can reject api.github.com on this PC
    (clock at 2026-12-31 vs stale bundled roots), while the Windows store used
    by PowerShell/curl verifies fine.
    """
    global _SSL_CTX
    if _SSL_CTX is not None:
        return _SSL_CTX
    if sys.platform == "win32":
        try:
            pems = [
                ssl.DER_cert_to_PEM_cert(der)
                for der, enc, _trust in ssl.enum_certificates("ROOT")
                if enc == "x509_asn"
            ]
            if pems:
                _SSL_CTX = ssl.create_default_context(cadata="".join(pems))
                return _SSL_CTX
        except Exception:  # noqa: BLE001 - fall back to the default store
            pass
    _SSL_CTX = ssl.create_default_context()
    return _SSL_CTX


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def get_token():
    tok = os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN")
    if tok and tok.strip():
        return tok.strip()
    try:
        p = subprocess.run(
            ["git", "credential", "fill"],
            input="protocol=https\nhost=github.com\n\n",
            capture_output=True,
            text=True,
            check=False,
            cwd=str(ROOT),
        )
        for line in p.stdout.splitlines():
            if line.startswith("password="):
                return line.split("=", 1)[1].strip()
    except OSError:
        pass
    sys.exit("ERROR: no GitHub token (set GITHUB_TOKEN or configure git credentials)")


def _request(url, token, method="GET", data=None, accept="application/vnd.github+json"):
    headers = {
        "Accept": accept,
        "User-Agent": "mdarena-ci",
        "X-GitHub-Api-Version": "2022-11-28",
    }
    body = None
    if token:
        headers["Authorization"] = f"Bearer {token}"
    if data is not None:
        body = json.dumps(data).encode("utf-8")
        headers["Content-Type"] = "application/json"
    return urllib.request.Request(url, data=body, headers=headers, method=method)


def api(token, path, method="GET", data=None):
    url = path if path.startswith("http") else API + path
    req = _request(url, token, method=method, data=data)
    try:
        with urllib.request.urlopen(req, timeout=60, context=ssl_context()) as resp:
            raw = resp.read()
            return json.loads(raw.decode("utf-8")) if raw else None
    except urllib.error.HTTPError as e:
        body = e.read().decode("utf-8", "replace")[:500]
        raise SystemExit(f"GitHub API {method} {url} -> HTTP {e.code}: {body}")


def download(token, url, dest):
    """Download a URL (follows GitHub 302 to signed storage without auth header)."""
    dest = Path(dest)
    dest.parent.mkdir(parents=True, exist_ok=True)
    opener = urllib.request.build_opener(
        _NoRedirect, urllib.request.HTTPSHandler(context=ssl_context())
    )
    req = _request(url, token, accept="application/vnd.github+json")
    try:
        resp = opener.open(req, timeout=120)
    except urllib.error.HTTPError as e:
        if e.code in (301, 302, 303, 307, 308):
            loc = e.headers.get("Location")
            if not loc:
                raise
            resp = urllib.request.urlopen(
                _request(loc, None, accept="*/*"), timeout=300, context=ssl_context()
            )
        else:
            raise
    with resp, open(dest, "wb") as fh:
        while True:
            chunk = resp.read(1 << 20)
            if not chunk:
                break
            fh.write(chunk)
    return dest


# --------------------------------------------------------------------------- #
# Actions helpers
# --------------------------------------------------------------------------- #
def list_runs(token, repo, per_page=5):
    data = api(token, f"/repos/{repo}/actions/workflows/{WORKFLOW}/runs?per_page={per_page}")
    return data.get("workflow_runs", [])


def cmd_list(args):
    token = get_token()
    runs = list_runs(token, args.repo, args.limit)
    if not runs:
        print("No runs found.")
        return 0
    for r in runs:
        created = r.get("created_at", "")[:19].replace("T", " ")
        print(
            f"{r['id']}  {r['status']:10s} {str(r.get('conclusion') or '-'):8s}  "
            f"{created}  {r.get('display_title') or ''}  {r['html_url']}"
        )
    return 0


def dispatch(token, repo, task, ref):
    before = list_runs(token, repo)
    max_id = max((r["id"] for r in before), default=0)
    api(
        token,
        f"/repos/{repo}/actions/workflows/{WORKFLOW}/dispatches",
        method="POST",
        data={"ref": ref, "inputs": {"task": task}},
    )
    print(f"Dispatched {WORKFLOW} on {repo}@{ref} with task={task!r}")
    for _ in range(30):
        time.sleep(3)
        runs = list_runs(token, repo)
        new = [r for r in runs if r["id"] > max_id]
        if new:
            r = sorted(new, key=lambda x: x["id"])[-1]
            print(f"Run {r['id']}: {r['html_url']}")
            return r["id"]
        print("  waiting for the run to register ...")
    raise SystemExit("ERROR: dispatched but no new run appeared after 90 s")


def watch(token, repo, run_id, poll=30, fetch=True):
    last = None
    run = None
    while True:
        run = api(token, f"/repos/{repo}/actions/runs/{run_id}")
        jobs = api(token, f"/repos/{repo}/actions/runs/{run_id}/jobs?per_page=100").get("jobs", [])
        sig = (
            run["status"],
            run.get("conclusion"),
            tuple(
                (j["name"], j["status"], j.get("conclusion"),
                 tuple((s["name"], s["status"], s.get("conclusion")) for s in j.get("steps", [])))
                for j in jobs
            ),
        )
        now = datetime.now().strftime("%H:%M:%S")
        if sig != last:
            print(f"[{now}] run {run['status']}/{run.get('conclusion') or '-'}")
            for j in jobs:
                print(f"  job {j['name']}: {j['status']}/{j.get('conclusion') or '-'}")
                for s in j.get("steps", []):
                    if s.get("status") != "completed" or s.get("conclusion") != "success":
                        print(f"    step {s['number']} {s['name']}: {s['status']}/{s.get('conclusion') or '-'}")
            last = sig
        if run["status"] == "completed":
            print(f"[{now}] COMPLETED conclusion={run['conclusion']} url={run['html_url']}")
            break
        time.sleep(poll)
    if fetch:
        out = fetch_results(token, repo, run_id)
        summarize(run_id, run, out)
    return run


def fetch_results(token, repo, run_id):
    out = ROOT / "ci-artifacts" / f"run-{run_id}"
    out.mkdir(parents=True, exist_ok=True)

    jobs = api(token, f"/repos/{repo}/actions/runs/{run_id}/jobs?per_page=100").get("jobs", [])
    for j in jobs:
        try:
            dest = download(token, f"{API}/repos/{repo}/actions/jobs/{j['id']}/logs", out / f"job-{j['id']}.log")
            print(f"Saved job log: {dest.relative_to(ROOT)}")
        except Exception as exc:  # noqa: BLE001 - logs are best effort
            print(f"WARN: could not download log for job {j['id']}: {exc}")

    arts = api(token, f"/repos/{repo}/actions/runs/{run_id}/artifacts?per_page=100").get("artifacts", [])
    art = next((a for a in arts if a["name"] == "mdarena-results"), arts[0] if arts else None)
    if not art:
        print("No artifact found on this run.")
        return out
    zip_path = out / f"{art['name']}.zip"
    download(token, art["archive_download_url"], zip_path)
    print(f"Saved artifact: {zip_path.relative_to(ROOT)} ({zip_path.stat().st_size} bytes)")
    target = out / art["name"]
    target.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(zip_path) as zf:
        for info in zf.infolist():
            name = info.filename
            if name.startswith("/") or ".." in Path(name).parts:
                continue
            zf.extract(info, target)
    print(f"Extracted to: {target.relative_to(ROOT)}")
    return out


# --------------------------------------------------------------------------- #
# Summary + ledger
# --------------------------------------------------------------------------- #
def _one_line(text, limit=160):
    s = " ".join(str(text).split())
    return s if len(s) <= limit else s[: limit - 1].rstrip() + "..."


def summarize(run_id, run, out, update_ledger=True):
    trial_jsons = []
    job_stats = []
    for p in sorted(out.rglob("result.json")):
        try:
            data = json.loads(p.read_text(encoding="utf-8", errors="replace"))
        except (OSError, json.JSONDecodeError):
            continue
        if "trial_name" in data and "task_name" in data:
            trial_jsons.append((p, data))
        elif "stats" in data:
            job_stats.append(data)

    print(f"\n===== SUMMARY run {run_id} ({run.get('conclusion')}) =====")
    if not trial_jsons and not job_stats:
        print("No result.json found in the artifact (run may have failed before Harbor).")
    completed = 0
    errored = 0
    for p, data in trial_jsons:
        task = data.get("task_name", "?")
        trial = data.get("trial_name", "?")
        exc = data.get("exception_info")
        verifier = data.get("verifier_result")
        agent = (data.get("agent_info") or {}).get("name", "?")
        fa = list(p.parent.glob("**/final_answer.txt"))
        fa_excerpt = _one_line(fa[0].read_text(encoding="utf-8", errors="replace"), 120) if fa else ""
        ok = exc is None
        completed += int(ok)
        errored += int(not ok)
        print(f"- {task} | trial={trial} | agent={agent} | exception={'yes' if exc else 'no'} "
              f"| reward_valid={data.get('reward_valid')} | verifier={verifier}")
        if fa_excerpt:
            print(f"    final_answer: {fa_excerpt}")
    for j in job_stats:
        st = j.get("stats", {})
        print(f"- job stats: completed={st.get('n_completed_trials')} errored={st.get('n_errored_trials')}")

    if not update_ledger:
        return

    ledger = ROOT / "RESULTS.md"
    if not ledger.exists():
        ledger.write_text(
            "# MDArena CI Results\n\n"
            "Ledger of GitHub Actions runs (free tier: oracle agent, verification off).\n\n"
            "| Date (UTC) | Run | Task(s) | Conclusion | Trials | Notes | URL |\n"
            "|---|---:|---|---|---|---|---|\n",
            encoding="utf-8",
        )
    text = ledger.read_text(encoding="utf-8")
    if f"| {run_id} |" in text:
        print(f"Ledger already has run {run_id}; not duplicating.")
        return

    tasks = sorted({d.get("task_name", "?").split("/")[-1] for _, d in trial_jsons})
    if not tasks:
        tasks = ["-"]
    if len(tasks) > 3:
        tasks_cell = f"{len(tasks)} tasks"
    else:
        tasks_cell = ", ".join(tasks)
    notes = []
    fa_count = sum(1 for p, _ in trial_jsons if list(p.parent.glob("**/final_answer.txt")))
    if fa_count:
        for p, _ in trial_jsons:
            fa = list(p.parent.glob("**/final_answer.txt"))
            if fa:
                notes.append(f"final_answer: {_one_line(fa[0].read_text(encoding='utf-8', errors='replace'), 150)}")
                break
    if not notes and run.get("conclusion") != "success":
        notes.append("failed (see job log)")
    if not notes and not trial_jsons:
        notes.append("no trial results")
    date = (run.get("finished_at") or run.get("created_at") or "")[:10]
    cells = [
        date,
        str(run_id),
        tasks_cell,
        str(run.get("conclusion") or run.get("status")),
        f"{completed} ok / {errored} err",
        _one_line("; ".join(notes), 150).replace("|", "/"),
        run.get("html_url", ""),
    ]
    row = "| " + " | ".join(cells) + " |\n"
    if text and not text.endswith("\n"):
        text += "\n"
    ledger.write_text(text + row, encoding="utf-8")
    print(f"Ledger updated: {ledger.relative_to(ROOT)}")


# --------------------------------------------------------------------------- #
# CLI
# --------------------------------------------------------------------------- #
def main(argv=None):
    parser = argparse.ArgumentParser(description="Dispatch/watch/collect MDArena GitHub Actions runs")
    parser.add_argument("--repo", default=os.environ.get("MDARENA_REPO", DEFAULT_REPO))
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_run = sub.add_parser("run", help="dispatch a task (or 'all') and watch it")
    p_run.add_argument("task", help="task directory name or 'all'")
    p_run.add_argument("--ref", default="main")
    p_run.add_argument("--poll", type=int, default=30)
    p_run.add_argument("--no-wait", action="store_true", help="dispatch only, do not watch")

    p_watch = sub.add_parser("watch", help="watch an existing run and fetch its results")
    p_watch.add_argument("run_id", type=int)
    p_watch.add_argument("--poll", type=int, default=30)
    p_watch.add_argument("--no-fetch", action="store_true", help="only poll status, do not download")

    p_list = sub.add_parser("list", help="list recent workflow runs")
    p_list.add_argument("--limit", type=int, default=10)

    args = parser.parse_args(argv)
    token = get_token()

    if args.cmd == "list":
        return cmd_list(args)
    if args.cmd == "run":
        if args.task != "all":
            tasks_dir = ROOT / "tasks"
            if not (tasks_dir / args.task).is_dir():
                avail = sorted(p.name for p in tasks_dir.iterdir() if p.is_dir())
                raise SystemExit(f"Unknown task {args.task!r}. Example: {avail[:3]} ... or 'all'")
        run_id = dispatch(token, args.repo, args.task, args.ref)
        if args.no_wait:
            return 0
        run = watch(token, args.repo, run_id, poll=args.poll)
        return 0 if run.get("conclusion") == "success" else 1
    if args.cmd == "watch":
        run = watch(token, args.repo, args.run_id, poll=args.poll, fetch=not args.no_fetch)
        return 0 if run.get("conclusion") == "success" else 1
    return 2


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.exit(main())
