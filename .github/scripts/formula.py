"""What the checks of this folder share: how to read a formula file.

The scripts need no package, so they read the top-level keys of a formula
with a regular expression, and kdeps reads the same file with a YAML parser.
unreadable() refuses a file that the two could read differently: without it, a
formula could show the checks one seller or address, and kdeps another.
"""
import re

MARKET = "https://kdeps.io/api/v1/download"
# The seller name of kdeps itself. Its accounts are in KDEPS_SELLER_ACCOUNTS.
KDEPS_SELLER = "kdeps"
NAME = re.compile(r"[a-z0-9][a-z0-9._-]{0,127}")
SHA256 = re.compile(r"[0-9a-fA-F]{64}")
VERSION = re.compile(r"(\d+)\.(\d+)\.(\d+)(?:-([0-9A-Za-z.-]+))?(?:\+[0-9A-Za-z.-]+)?")

KEY_LINE = re.compile(r"([A-Za-z0-9_-]+):(?:\s+(.*))?")
# A whole quoted text, and a quote that opens one, where a YAML value can start.
QUOTED = re.compile(r"""(?:(?<=[\s\[{,:])|^)(?:"(?:[^"\\]|\\.)*"|'(?:[^']|'')*')""")
OPEN_QUOTE = re.compile(r"""(?:^|[\s\[{,:])["']""")
# What can come before a value on its line: dashes, plain keys, tags and anchors.
BEFORE_VALUE = re.compile(r"""\s*(?:(?:[-?]|[&!]\S*|[^\s"'\[{&!-][^"'\[{]*?:)\s+)*""")
# The keys that say what a package is, whose it is, and where it comes from.
ONE_LINE = ("name", "version", "type", "github", "tarball", "sha256", "seller")


def top_level(text):
    """Return the top-level scalar keys of a YAML text, and the set of all top-level keys."""
    values, keys = {}, set()
    for line in text.split("\n"):
        m = KEY_LINE.fullmatch(line)
        if not m:
            continue
        key, value = m.group(1), re.split(r"(?:^|\s)#", m.group(2) or "")[0].strip()
        keys.add(key)
        if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
            value = value[1:-1]
        values[key] = value
    return values, keys


def runs_on(line):
    """Report whether a quoted text or a [list] of line can go on in the next line.

    Such a text may hold what looks like a key of its own at the line start.
    """
    value = line[BEFORE_VALUE.match(line).end():]
    if value[:1] not in tuple("\"'[{"):
        return False  # plain text ends at the next key
    rest = QUOTED.sub("", value)
    return bool(OPEN_QUOTE.search(rest)) or any(rest.count(a) != rest.count(b) for a, b in ("[]", "{}"))


def unreadable(text):
    """Say why a YAML parser could read text in another way than top_level, or None."""
    if any((ord(c) < 32 and c not in "\n\t") or c in "\x7f\x85\u2028\u2029\ufeff" for c in text):
        return "it has control characters. Save it as plain text with Unix line ends"
    seen, last = set(), ""
    for number, line in enumerate(text.split("\n"), 1):
        if not line.strip() or line.startswith("#") or (line == "---" and not seen):
            continue
        if runs_on(line):
            return f"line {number}: close each quote and bracket on the line that opens it"
        if line[0] in " \t":
            if last in ONE_LINE and not line.strip().startswith("#"):
                return f"line {number}: write the value of {last} on one line"
            continue
        if line == "-" or line.startswith("- "):
            continue
        m = KEY_LINE.fullmatch(line)
        if not m:
            return f"line {number}: write each field as `key: value`, with no quotes around the key"
        last = m.group(1)
        if last in seen:
            return f"line {number}: {last} is there two times"
        seen.add(last)
        if last in ONE_LINE and (m.group(2) or "")[:1] in tuple("&*!|>[{"):
            return f"line {number}: {last} must be plain text"
    return None


def version_key(version):
    """Return a key that sorts semantic versions, or None for another text."""
    m = VERSION.fullmatch(version)
    if not m:
        return None
    pre = [(0, int(p), "") if p.isdigit() else (1, 0, p) for p in (m.group(4) or "").split(".") if p]
    return tuple(int(n) for n in m.groups()[:3]), not pre, pre


def accounts(text):
    """Return the accounts of a list with commas, in small letters."""
    return {a.strip().lower() for a in text.split(",") if a.strip()}
