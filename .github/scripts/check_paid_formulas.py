#!/usr/bin/env python3
"""Check the paid formulas that a pull request changes.

A paid formula has a top-level `pricing:` key. For each one, the check makes
sure that:
  - the seller is the GitHub account that opened the pull request;
  - the file is named after the package;
  - the tarball is the download address of kdeps.io for that name and version;
  - a formula that is already for sale keeps its seller.

Usage: check_paid_formulas.py AUTHOR BASE_DIR FILE...
BASE_DIR holds the formulas of the base branch (it can be missing).
The script reads YAML top-level keys only and needs no package.
"""
import os
import re
import sys

MARKET = "https://kdeps.io/api/v1/download"
# Accounts that may publish for the kdeps seller.
KDEPS_SELLER = "kdeps"


def top_level(text):
    """Return the top-level scalar keys of a YAML text, and the set of all top-level keys."""
    values, keys = {}, set()
    for line in text.splitlines():
        m = re.match(r"^([A-Za-z0-9_-]+):\s*(.*)$", line)
        if not m:
            continue
        key, value = m.group(1), m.group(2).split(" #")[0].strip()
        keys.add(key)
        if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
            value = value[1:-1]
        values[key] = value
    return values, keys


def check(path, author, base_dir, kdeps_members):
    """Return the problems of one formula file."""
    name = re.sub(r"\.ya?ml$", "", os.path.basename(path))
    old_seller = ""
    old_path = os.path.join(base_dir, os.path.basename(path))
    if base_dir and os.path.exists(old_path):
        with open(old_path, encoding="utf-8") as f:
            old, old_keys = top_level(f.read())
        if "pricing" in old_keys:
            old_seller = old.get("seller", "").lower()

    if not os.path.exists(path):
        # The formula is deleted: only its seller may take it off sale.
        if old_seller and not may_sell(author, old_seller, kdeps_members):
            return [f"{path}: only {old_seller} can remove this paid formula"]
        return []

    with open(path, encoding="utf-8") as f:
        new, keys = top_level(f.read())
    problems = []
    if old_seller and not may_sell(author, old_seller, kdeps_members):
        problems.append(f"{path}: this package is sold by {old_seller}; only that account can change it")
    if "pricing" not in keys:
        return problems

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
    members = {m.strip().lower() for m in os.environ.get("KDEPS_SELLER_ACCOUNTS", "").split(",") if m.strip()}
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
