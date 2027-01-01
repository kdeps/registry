#!/usr/bin/env python3
"""Check the free formulas that a pull request adds or changes.

The person who publishes a package sees in a minute what is wrong, and the
reviewer does not have to download the release. For each formula with no
pricing: the check makes sure that:
  - the file is named after the package, in small letters;
  - name, version, type, github, tarball, sha256 and description are there;
  - the release can be downloaded, and its checksum is the one of the formula;
  - a package that is in the registry stays with its GitHub repository.

Usage: check_formulas.py BASE_DIR FILE...
BASE_DIR holds the formulas of the base branch (it can be missing).
It reads YAML top-level keys only, and runs nothing of a release.
"""
import hashlib
import os
import re
import sys
import urllib.error
import urllib.request

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from check_paid_formulas import top_level  # noqa: E402

REQUIRED = ("name", "version", "type", "github", "tarball", "sha256", "description")
TYPES = ("workflow", "component", "agency", "asset-group", "profile")
MAX_BYTES = 200 << 20


def sha256_of(url):
    """Return the checksum of the file at url, and the reason when there is none."""
    digest, size = hashlib.sha256(), 0
    try:
        with urllib.request.urlopen(url, timeout=60) as r:
            while chunk := r.read(1 << 20):
                size += len(chunk)
                if size > MAX_BYTES:
                    return "", "it is larger than 200 MB"
                digest.update(chunk)
    except urllib.error.HTTPError as e:
        if e.code == 404:
            return "", "it is not there. Push the tag, and make the repository public"
        return "", f"the server answered {e.code}"
    except (OSError, ValueError) as e:
        return "", str(e)
    return digest.hexdigest(), ""


def check(path, base_dir, checksum=sha256_of):
    """Return the problems of one formula file."""
    if not os.path.exists(path):
        return []
    with open(path, encoding="utf-8") as f:
        new, keys = top_level(f.read())
    file = os.path.basename(path)
    if "pricing" in keys or file.startswith("base-"):
        return []  # check_paid_formulas.py, and the assets that CI of kdeps writes

    missing = [k for k in REQUIRED if k not in keys or new[k] in ("", "null")]
    if missing:
        return [f"{path}: these fields are missing or empty: {', '.join(missing)}. kdeps publish prints the whole formula"]
    problems = []
    name = new["name"]
    if file != f"{name}.yaml":
        problems.append(f"{path}: the package is {name}, so the file must be formulas/{name}.yaml")
    if not re.fullmatch(r"[a-z0-9][a-z0-9._-]*", name):
        problems.append(f"{path}: {name} cannot name a package: use small letters, digits, '.', '_' and '-'")
    if new["type"] not in TYPES:
        problems.append(f"{path}: type is {new['type']}. Use one of: {', '.join(TYPES)}")
    old_path = os.path.join(base_dir, file)
    if os.path.exists(old_path):
        with open(old_path, encoding="utf-8") as f:
            old, _ = top_level(f.read())
        if old.get("github", "").lower() != new["github"].lower():
            problems.append(f"{path}: {name} belongs to {old.get('github')}. Choose another metadata.name for your package")
        if old.get("version") == new["version"] and old.get("sha256") != new["sha256"]:
            problems.append(f"{path}: {name} {new['version']} is published already. A change needs a new version")
    if not new["tarball"].startswith("https://"):
        problems.append(f"{path}: tarball must be an https address")
        return problems
    got, reason = checksum(new["tarball"])
    if reason:
        problems.append(f"{path}: kdeps cannot download {new['tarball']}: {reason}")
    elif got != new["sha256"].lower():
        problems.append(f"{path}: sha256 is not the checksum of the release ({got}). Run kdeps publish again. Do not move a tag after that")
    return problems


def main(argv):
    if len(argv) < 2:
        print(__doc__)
        return 2
    base_dir, files = argv[1], argv[2:]
    problems = []
    for path in files:
        if re.fullmatch(r"formulas/[^/]+\.ya?ml", path):
            problems += check(path, base_dir)
    for p in problems:
        print(f"::error::{p}")
    if not problems:
        print(f"checked {len(files)} changed formula file(s): no problem")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
