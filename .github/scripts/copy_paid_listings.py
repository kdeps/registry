#!/usr/bin/env python3
"""Copy the paid listings of kdeps.io into formulas/.

A seller puts a package on sale with `kdeps publish` alone: kdeps.io checks
the upload and keeps the formula. The kdeps command looks packages up in this
repository, so this script writes each of those formulas as
formulas/<name>.yaml. It runs on a schedule (see paid-listings.yml).

kdeps.io decides who sells a listing. This script only makes sure that a copy
never takes the place of another package. It writes a formula when:
  - the name and the file are a plain package name, and the formula names it;
  - the formula has a price and a seller, and no github line;
  - the tarball is the download address of kdeps.io for that name and version;
  - the file is new, or is a paid formula of the same seller.

Usage: copy_paid_listings.py FORMULAS_DIR [JSON_FILE]
With no JSON_FILE the list is read from kdeps.io. It prints each file it wrote.
When kdeps.io does not answer, the script warns and the next run tries again.
An answer that is not a list of formulas is an error.
The script needs no package.
"""
import json
import os
import sys
import urllib.error
import urllib.request

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from formula import MARKET, NAME, top_level, unreadable  # noqa: E402

SOURCE = "https://kdeps.io/api/v1/market/formulas"
MAX_FORMULAS = 2000
MAX_BYTES = 64 * 1024


def problem(name, text, old_text):
    """Say why the formula text may not be written as formulas/<name>.yaml, or None."""
    if not isinstance(name, str) or not NAME.fullmatch(name) or name.startswith("base-"):
        return "the name is not a package name"
    if not isinstance(text, str) or len(text.encode("utf-8")) > MAX_BYTES:
        return "the formula is not text, or is too large"
    why = unreadable(text)
    if why:
        return f"the formula cannot be read: {why}"
    new, keys = top_level(text)
    if "pricing" not in keys or not new.get("seller"):
        return "the formula has no price or no seller"
    if "github" in keys:
        return "a paid formula of kdeps.io has no github line"
    if new.get("name") != name:
        return "the formula names another package"
    if new.get("tarball") != f"{MARKET}/{name}/{new.get('version', '')}":
        return "the tarball is not the download address of kdeps.io"
    if old_text is not None:
        old, old_keys = top_level(old_text)
        if "pricing" not in old_keys:
            return "a free package has this name"
        if old.get("seller", "").lower() != new["seller"].lower():
            return f"the package is sold by {old.get('seller', '')}"
    return None


def copy(formulas_dir, entries):
    """Write the formulas that changed. Return the names written and the problems."""
    written, problems = [], []
    for entry in entries[:MAX_FORMULAS]:
        name = entry.get("name") if isinstance(entry, dict) else None
        text = entry.get("yaml") if isinstance(entry, dict) else None
        path = os.path.join(formulas_dir, f"{name}.yaml")
        old_text = None
        if isinstance(name, str) and NAME.fullmatch(name) and os.path.exists(path):
            with open(path, encoding="utf-8") as f:
                old_text = f.read()
        why = problem(name, text, old_text)
        if why:
            problems.append(f"{name!r}: {why}")
            continue
        if not text.endswith("\n"):
            text += "\n"
        if text != old_text:
            with open(path, "w", encoding="utf-8") as f:
                f.write(text)
            written.append(name)
    return written, problems


def fetch():
    """Return the listings of kdeps.io, or None when the site gives none now."""
    req = urllib.request.Request(SOURCE, headers={"Accept": "application/json", "User-Agent": "kdeps-registry"})
    try:
        with urllib.request.urlopen(req, timeout=30) as res:
            return json.loads(res.read(8 * 1024 * 1024).decode("utf-8"))
    except (urllib.error.URLError, TimeoutError, ValueError) as err:
        print(f"::warning::kdeps.io gave no list of paid listings: {err}", file=sys.stderr)
        return None


def main(argv):
    if len(argv) < 2:
        print(__doc__)
        return 2
    if len(argv) > 2:
        with open(argv[2], encoding="utf-8") as f:
            data = json.load(f)
    else:
        data = fetch()
        if data is None:
            return 0
    entries = data.get("formulas") if isinstance(data, dict) else None
    if not isinstance(entries, list):
        print("::error::the answer of kdeps.io is not a list of formulas", file=sys.stderr)
        return 1
    print(f"kdeps.io has {len(entries)} paid listing(s) of its own", file=sys.stderr)
    written, problems = copy(argv[1], entries)
    for p in problems:
        print(f"::warning::not copied, {p}", file=sys.stderr)
    for name in written:
        print(name)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
