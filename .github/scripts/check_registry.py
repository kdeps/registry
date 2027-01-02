#!/usr/bin/env python3
"""Check the whole registry: each formula, not only the ones that changed.

CI of kdeps and the workflow "Paid listings" write to main with no pull
request, and a release can disappear after its formula was merged. The check
makes sure that:
  - each file of formulas/ reads the same for kdeps as for the checks, has the
    fields that kdeps needs, and is named after its package;
  - each package that a formula depends on is in the registry;
  - with --download, each free release is still there with its checksum.

Usage: check_registry.py [--download] [FORMULAS_DIR]
The script needs no package, and runs nothing of a release.
"""
import concurrent.futures
import os
import re
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from check_formulas import REQUIRED, from_repository, sha256_of  # noqa: E402
from formula import MARKET, NAME, SHA256, top_level, unreadable, version_key  # noqa: E402

WORKERS = 8
TRIES = 3


def dependencies(text):
    """Return the names under the top-level key dependencies:."""
    block = re.search(r"^dependencies:[^\n]*\n((?:[ \t]+[^\n]*(?:\n|$))*)", text, re.MULTILINE)
    return re.findall(r"^[ \t]+([A-Za-z0-9._-]+):", block.group(1), re.MULTILINE) if block else []


def check_file(file, text):
    """Return the values of one formula and its problems, without its release."""
    why = unreadable(text)
    if why:
        return {}, [f"{file}: {why}"]
    values, keys = top_level(text)
    paid = "pricing" in keys
    required = [k for k in REQUIRED if k != "github"] + ["seller" if paid else "github"]
    missing = [k for k in required if values.get(k, "") in ("", "null")]
    if missing:
        return {}, [f"{file}: these fields are missing or empty: {', '.join(missing)}"]
    problems = []
    name, version = values["name"], values["version"]
    if file != f"{name}.yaml" or not NAME.fullmatch(name):
        problems.append(f"{file}: the package is {name}")
    if not version_key(version):
        problems.append(f"{file}: {version} is not a version")
    if not SHA256.fullmatch(values["sha256"]):
        problems.append(f"{file}: sha256 is not a checksum")
    if paid and values["tarball"] != f"{MARKET}/{name}/{version}":
        problems.append(f"{file}: the tarball is not the download address of kdeps.io")
    if not paid and not from_repository(values["tarball"], values["github"]):
        problems.append(f"{file}: the tarball is not a release of {values['github']}")
    return values, problems


def release_problem(values, checksum=sha256_of, wait=time.sleep):
    """Say what is wrong with the release of a free formula, or None."""
    for attempt in range(1, TRIES + 1):
        got, reason = checksum(values["tarball"])
        if not reason:
            break
        if attempt < TRIES:
            wait(5 * attempt)
    if reason:
        return f"{values['name']}.yaml: kdeps cannot download {values['tarball']}: {reason}"
    if got != values["sha256"].lower():
        return f"{values['name']}.yaml: the release changed, its checksum is {got} now"
    return None


def check_all(formulas_dir, download=False, checksum=sha256_of, wait=time.sleep):
    """Return the number of formulas and the problems of the registry."""
    problems, packages, needs = [], {}, {}
    for file in sorted(os.listdir(formulas_dir)):
        path = os.path.join(formulas_dir, file)
        if file.endswith(".yaml.sig"):
            continue
        if not file.endswith(".yaml") or os.path.islink(path) or not os.path.isfile(path):
            problems.append(f"{file}: formulas/ holds only <name>.yaml files")
            continue
        with open(path, encoding="utf-8", errors="replace", newline="") as f:
            text = f.read()
        values, found = check_file(file, text)
        problems += found
        packages[file[: -len(".yaml")]] = values
        needs[file] = dependencies(text)
    for file, names in needs.items():
        problems += [f"{file}: it depends on {n}, which is not in the registry" for n in names if n not in packages]
    if download:
        free = [v for v in packages.values() if v and not v["tarball"].startswith(MARKET)]
        with concurrent.futures.ThreadPoolExecutor(WORKERS) as pool:
            problems += [p for p in pool.map(lambda v: release_problem(v, checksum, wait), free) if p]
    return len(packages), problems


def main(argv):
    args = [a for a in argv[1:] if a != "--download"]
    count, problems = check_all(args[0] if args else "formulas", "--download" in argv)
    for p in problems:
        print(f"::error::{p}")
    print(f"checked {count} formulas: {len(problems)} problem(s)")
    return 1 if problems or not count else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
