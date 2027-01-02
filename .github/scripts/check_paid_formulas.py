#!/usr/bin/env python3
"""Check the paid formulas that a pull request changes.

A paid formula has a top-level `pricing:` key. For each one, the check makes
sure that:
  - the seller is the GitHub account that opened the pull request;
  - the file is named after the package;
  - the tarball is the download address of kdeps.io for that name and version;
  - a formula that is already for sale keeps its seller;
  - a free package is not taken over by a paid one of another account.

Usage: check_paid_formulas.py AUTHOR BASE_DIR FILE...
BASE_DIR holds the formulas of the base branch (it can be missing).
The script reads YAML top-level keys only and needs no package.
"""
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from formula import KDEPS_SELLER, MARKET, NAME, SHA256, accounts, top_level, unreadable, version_key  # noqa: E402

REQUIRED = ("name", "version", "type", "tarball", "sha256", "description")


def check(path, author, base_dir, kdeps_members):
    """Return the problems of one formula file."""
    name = re.sub(r"\.ya?ml$", "", os.path.basename(path))
    old_seller, free_owner = "", ""
    old_path = os.path.join(base_dir, os.path.basename(path))
    if base_dir and os.path.exists(old_path):
        with open(old_path, encoding="utf-8") as f:
            old, old_keys = top_level(f.read())
        if "pricing" in old_keys:
            old_seller = old.get("seller", "").lower()
        else:
            free_owner = old.get("github", "").split("/")[0].lower()

    if not os.path.exists(path):
        # The formula is deleted: only its seller may take it off sale.
        if old_seller and not may_sell(author, old_seller, kdeps_members):
            return [f"{path}: only {old_seller} can remove this paid formula"]
        return []

    with open(path, encoding="utf-8", errors="replace", newline="") as f:
        text = f.read()
    new, keys = top_level(text)
    problems = []
    if old_seller and not may_sell(author, old_seller, kdeps_members):
        problems.append(f"{path}: this package is sold by {old_seller}; only that account can change it")
    if "pricing" not in keys:
        return problems  # check_formulas.py checks a free formula

    why = unreadable(text)
    if why:
        return problems + [f"{path}: {why}"]
    if free_owner and author.lower() != free_owner and author.lower() not in kdeps_members:
        problems.append(f"{path}: {name} is a free package of {free_owner}. Choose another metadata.name for your package")
    missing = [k for k in REQUIRED if new.get(k, "") in ("", "null")]
    if missing:
        problems.append(f"{path}: these fields are missing or empty: {', '.join(missing)}. kdeps publish prints the whole formula")
    if not NAME.fullmatch(name):
        problems.append(f"{path}: {name} cannot name a package: use small letters, digits, '.', '_' and '-'")
    if new.get("version") and not version_key(new["version"]):
        problems.append(f"{path}: version is {new['version']}. Use three numbers, such as 1.2.0")
    if new.get("sha256") and not SHA256.fullmatch(new["sha256"]):
        problems.append(f"{path}: sha256 must be the 64 digits that kdeps publish prints")

    seller = new.get("seller", "").lower()
    if not seller:
        problems.append(f"{path}: a paid formula needs seller: (your GitHub login)")
    elif not may_sell(author, seller, kdeps_members):
        problems.append(f"{path}: seller is {seller}, and the pull request is from {author}. Only the seller can publish a paid formula")
    if new.get("name") != name:
        problems.append(f"{path}: name must be {name}, the name of the file")
    want = f"{MARKET}/{name}/{new.get('version', '')}"
    if new.get("tarball") != want:
        problems.append(f"{path}: a paid formula needs tarball: {want}")
    return problems


def may_sell(author, seller, kdeps_members):
    author = author.lower()
    if seller == KDEPS_SELLER:
        return author in kdeps_members
    return author == seller


def main(argv):
    if len(argv) < 3:
        print(__doc__)
        return 2
    author, base_dir, files = argv[1], argv[2], argv[3:]
    members = accounts(os.environ.get("KDEPS_SELLER_ACCOUNTS", ""))
    problems = []
    for path in files:
        if re.fullmatch(r"formulas/[^/]+\.ya?ml", path):
            problems += check(path, author, base_dir, members)
    for p in problems:
        print(f"::error::{p}")
    if not problems:
        print(f"checked {len(files)} changed formula file(s): no problem")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
