"""Read-only comparison of the current checkout with the public Recaps repository."""

import argparse
import json
import re
import subprocess
import sys
from pathlib import Path
from urllib.error import HTTPError
from urllib.parse import quote, urlencode
from urllib.request import ProxyHandler, build_opener

REPO = "mirzasnowy/recaps"
EVIDENCE_PR = 43
CHECKLIST = "docs/legacy/checklist.md"
PUBLIC = build_opener(ProxyHandler({}))


def run(*command):
    return subprocess.run(
        command,
        check=True,
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=75,
    ).stdout.strip()


def git(*args):
    return run("git", "--no-optional-locks", "-c", "core.fsmonitor=false", *args)


def github(path):
    with PUBLIC.open(
        f"https://api.github.com/repos/{REPO}/{path}", timeout=15
    ) as response:
        return json.load(response)


def count_tasks(markdown):
    tasks = re.findall(r"^[ \t]*[-*+] \[([xX ])\](?:[ \t]|$)", markdown, re.MULTILINE)
    if not tasks:
        raise ValueError("Checklist tanpa butir tugas")
    return f"{len(tasks) - tasks.count(' ')}/{len(tasks)}"


def latest_memory():
    root = Path(git("rev-parse", "--path-format=absolute", "--git-common-dir")).parent
    memory = root / "data/agent-mem0"
    if not (memory / "mem.py").is_file() or not (memory / "store/meta.json").is_file():
        print("Mem0 belum tersedia di checkout utama.")
        return False
    rows = run(sys.executable, "-I", "-B", str(memory / "mem.py"), "latest")
    for line in rows.splitlines():
        entry = json.loads(line)
        print("Mem0", entry["topic"], entry["sha"], entry["time"])
    return bool(rows)


def target(pr_number, branch):
    if pr_number:
        pr = github(f"pulls/{pr_number}")
    else:
        query = urlencode({"state": "open", "head": f"{REPO.split('/')[0]}:{branch}"})
        matches = github(f"pulls?{query}")
        if len(matches) > 1:
            raise ValueError("Beberapa PR memakai branch ini. Pilih --pr NOMOR.")
        if not matches:
            sha = github(f"branches/{quote(branch, safe='')}")["commit"]["sha"]
            print("Tidak ada PR terbuka untuk", branch)
            return branch, sha, False
        pr = matches[0]
    head, base = pr["head"], pr["base"]
    if not head["repo"] or head["repo"]["full_name"] != REPO:
        raise ValueError("Head di luar repository Recaps atau sudah hilang")
    print(
        f"PR #{pr['number']} {pr['state']} draft={pr['draft']} basis {base['ref']} {base['sha']}"
    )
    try:
        git("merge-base", "--is-ancestor", base["sha"], head["sha"])
    except subprocess.CalledProcessError as error:
        print(
            "Basis tertinggal."
            if error.returncode == 1
            else "Riwayat basis belum tersedia lokal."
        )
        return head["ref"], head["sha"], False
    return head["ref"], head["sha"], pr["state"] == "open" and not pr["draft"]


def check_ci(sha):
    checks = github(f"commits/{sha}/check-runs?per_page=100")
    runs = checks["check_runs"]
    statuses = github(f"commits/{sha}/status?per_page=100")
    if not runs:
        print("Belum ada hasil CI untuk SHA ini.")
        return False
    passed = sum(r["conclusion"] == "success" for r in runs)
    print(f"CI {passed}/{checks['total_count']} lulus.")
    if statuses["total_count"]:
        print("Status tambahan", statuses["total_count"], statuses["state"])
    for check in runs:
        if check["conclusion"] != "success":
            print(check["name"], check["conclusion"] or check["status"])
    return passed == checks["total_count"] and (
        not statuses["total_count"] or statuses["state"] == "success"
    )


def checklist_at(sha):
    with PUBLIC.open(
        f"https://raw.githubusercontent.com/{REPO}/{sha}/{CHECKLIST}", timeout=15
    ) as response:
        return response.read().decode("utf-8-sig").replace("\r\n", "\n")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    options = parser.add_mutually_exclusive_group()
    options.add_argument("--pr", type=int)
    options.add_argument("--branch")
    args = parser.parse_args()
    root = Path(git("rev-parse", "--show-toplevel"))
    branch = git("branch", "--show-current")
    sha = git("rev-parse", "HEAD")
    changes = git("status", "--short")
    print("Git", branch or "detached", sha, f"({len(changes.splitlines())} perubahan)")
    if changes:
        print("PERINGATAN perubahan lokal masih draf.")
    local_file = root / CHECKLIST
    local = local_file.read_text(encoding="utf-8-sig") if local_file.is_file() else None
    try:
        memory_ok = latest_memory()
    except (OSError, ValueError, KeyError, subprocess.SubprocessError) as error:
        print("Mem0 belum terverifikasi.", type(error).__name__)
        memory_ok = False
    reference, evidence_sha, pr_ok = target(EVIDENCE_PR, None)
    print("Acuan beta", reference, evidence_sha)
    ci_ok = check_ci(evidence_sha)
    try:
        official = checklist_at(evidence_sha)
    except HTTPError as error:
        if error.code != 404:
            raise
        print("Checklist tidak tersedia pada SHA acuan.")
        return 1
    print(f"Checklist beta #{EVIDENCE_PR}", count_tasks(official))
    if local == official:
        print("Isi checklist lokal cocok dengan acuan.")
    else:
        print("PERINGATAN checklist lokal berbeda atau belum tersedia.")

    remote_branch, remote_sha = reference, evidence_sha
    if args.pr not in (None, EVIDENCE_PR) or args.branch not in (None, reference):
        remote_branch, remote_sha, task_ok = target(args.pr, args.branch)
        print("Target tugas", remote_branch, remote_sha)
        ci_ok = check_ci(remote_sha) and ci_ok
        pr_ok = task_ok and pr_ok
    if (branch, sha) != (remote_branch, remote_sha):
        print("PERINGATAN branch atau SHA checkout berbeda dari target.")
        return 1
    if remote_sha == evidence_sha and local != official:
        return 1
    return 0 if not changes and pr_ok and ci_ok and memory_ok else 1


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (OSError, ValueError, KeyError, subprocess.SubprocessError) as error:
        print(
            "Pemeriksaan belum lengkap.",
            type(error).__name__,
            getattr(error, "code", ""),
        )
        sys.exit(2)
