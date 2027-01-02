#!/usr/bin/env python3
"""Check the formulas that a pull request adds, changes or removes.

The person who publishes a package sees in a minute what is wrong, and the
reviewer does not have to download the release. The check makes sure that:
  - formulas/ holds only plain <name>.yaml files, named after the package;
  - each file reads the same for kdeps as for these checks (see formula.py);
  - name, version, type, github, tarball, sha256 and description are there;
  - the release is a tag or a release file of the repository in github:, it
    can be downloaded, and its checksum is the one of the formula;
  - a package that is in the registry stays with its GitHub repository, and
    only the owner of that repository removes it;
  - only kdeps changes the base- formulas, which `kdeps upgrade` installs.
check_paid_formulas.py checks the formulas with a price.

Usage: AUTHOR=LOGIN check_formulas.py BASE_DIR FILE...
BASE_DIR holds the formulas of the base branch (it can be missing). AUTHOR is
the account that opened the pull request, and KDEPS_SELLER_ACCOUNTS lists the
accounts of kdeps, separated by commas.
The script needs no package, and runs nothing of a release.
"""
import hashlib
import os
import re
import sys
import urllib.error
import urllib.request

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from formula import NAME, SHA256, accounts, top_level, unreadable, version_key  # noqa: E402

REQUIRED = ("name", "version", "type", "github", "tarball", "sha256", "description")
TYPES = ("workflow", "component", "agency", "asset-group", "profile")
KDEPS_PACKAGES = "kdeps/packages"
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


def from_repository(tarball, github):
    """Report whether tarball is a tag or a release file of the repository github.

    An address with a commit is not enough: GitHub serves the commits of each
    fork under the address of the first repository too.
    """
    repo, rest = re.escape(github), r"[A-Za-z0-9._+-]+(?:/[A-Za-z0-9._+-]+)*"
    places = [
        rf"https://github\.com/{repo}/archive/refs/tags/{rest}",
        rf"https://github\.com/{repo}/releases/download/{rest}",
        rf"https://codeload\.github\.com/{repo}/(?:tar\.gz|zip)/refs/tags/{rest}",
    ]
    if github.lower() == KDEPS_PACKAGES:
        places.append(rf"https://raw\.githubusercontent\.com/{repo}/main/{rest}")
    if any(part in (".", "..") for part in tarball.split("/")):
        return False
    return any(re.fullmatch(p, tarball, re.IGNORECASE) for p in places)


def fields(path, new, keys):
    """Return the problems of the fields of a free formula, without its release."""
    missing = [k for k in REQUIRED if k not in keys or new[k] in ("", "null")]
    if missing:
        return [f"{path}: these fields are missing or empty: {', '.join(missing)}. kdeps publish prints the whole formula"]
    problems = []
    name = new["name"]
    if os.path.basename(path) != f"{name}.yaml":
        problems.append(f"{path}: the package is {name}, so the file must be formulas/{name}.yaml")
    if not NAME.fullmatch(name):
        problems.append(f"{path}: {name} cannot name a package: use small letters, digits, '.', '_' and '-'")
    if not version_key(new["version"]):
        problems.append(f"{path}: version is {new['version']}. Use three numbers, such as 1.2.0")
    if not SHA256.fullmatch(new["sha256"]):
        problems.append(f"{path}: sha256 must be the 64 digits that kdeps publish prints")
    if not re.fullmatch(r"[A-Za-z0-9-]+/[A-Za-z0-9._-]+", new["github"]):
        problems.append(f"{path}: github must be <owner>/<repo>")
    elif not from_repository(new["tarball"], new["github"]):
        problems.append(
            f"{path}: tarball must be a tag or a release file of {new['github']}, "
            f"such as https://github.com/{new['github']}/archive/refs/tags/v{new['version']}.tar.gz"
        )
    return problems


def read_base(path, base_dir):
    """Return the values and keys of the formula in the base branch, or None."""
    old_path = os.path.join(base_dir, os.path.basename(path))
    if not os.path.exists(old_path):
        return None
    with open(old_path, encoding="utf-8") as f:
        return top_level(f.read())


def history(path, new, old):
    """Return the problems of a change from the formula in the base branch."""
    name, problems = new["name"], []
    if old.get("github", "").lower() != new["github"].lower():
        problems.append(f"{path}: {name} belongs to {old.get('github')}. Choose another metadata.name for your package")
    if old.get("version") == new["version"] and old.get("sha256", "").lower() != new["sha256"].lower():
        problems.append(f"{path}: {name} {new['version']} is published already. A change needs a new version")
    before, now = version_key(old.get("version", "")), version_key(new["version"])
    if before and now and now < before:
        problems.append(f"{path}: {name} is at {old['version']} already, and {new['version']} is older. Use a higher version")
    return problems


def removed(path, old, author, members):
    """Return the problems of removing the formula old."""
    if old is None or "pricing" in old[1]:
        return []  # nothing was there, or check_paid_formulas.py checks it
    github = old[0].get("github", "")
    if author in members or author == github.split("/")[0].lower():
        return []
    return [f"{path}: this package belongs to {github}. Only its owner can remove it: someone of kdeps must confirm this"]


def check(path, base_dir, author="", members=frozenset(), checksum=sha256_of):
    """Return the problems of one file of formulas/."""
    author, file = author.lower(), os.path.basename(path)
    if file.startswith("base-") and author not in members:
        return [f"{path}: base- names are for the assets of kdeps, which CI of kdeps/kdeps writes"]
    if os.path.islink(path):
        return [f"{path}: a formula must be a file, not a link"]
    old = read_base(path, base_dir)
    if not os.path.exists(path):
        return removed(path, old, author, members)
    if file.endswith(".yaml.sig"):
        return []  # the signature of a formula
    if not re.fullmatch(r"formulas/[^/]+\.yaml", path):
        return [f"{path}: formulas/ holds only <name>.yaml files, in no folder"]
    with open(path, encoding="utf-8", errors="replace", newline="") as f:
        text = f.read()
    why = unreadable(text)
    if why:
        return [f"{path}: {why}"]
    new, keys = top_level(text)
    if "pricing" in keys or file.startswith("base-"):
        return []  # check_paid_formulas.py, and the assets that CI of kdeps writes

    problems = fields(path, new, keys)
    if new.get("type", "") not in ("", "null") + TYPES:
        problems.append(f"{path}: type is {new['type']}. Use one of: {', '.join(TYPES)}")
    if problems:
        return problems
    if old and "pricing" not in old[1]:
        problems += history(path, new, old[0])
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
    author, members = os.environ.get("AUTHOR", ""), accounts(os.environ.get("KDEPS_SELLER_ACCOUNTS", ""))
    problems = []
    for path in files:
        problems += check(path, base_dir, author, members)
    for p in problems:
        print(f"::error::{p}")
    if not problems:
        print(f"checked {len(files)} changed formula file(s): no problem")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
