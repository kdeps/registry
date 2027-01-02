"""Tests of the scripts that guard the registry. They use no network.

Run: python3 -m unittest discover -s .github/scripts/tests
"""
import contextlib
import io
import json
import os
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import check_formulas  # noqa: E402
import check_paid_formulas  # noqa: E402
import check_registry  # noqa: E402
import copy_paid_listings  # noqa: E402
import formula  # noqa: E402

SHA = "a" * 64
FREE = f"""name: bot
version: 1.2.0
type: workflow
github: acme/bot
tarball: https://github.com/acme/bot/archive/refs/tags/v1.2.0.tar.gz
sha256: {SHA}
description: Answers mail
tags: [llm, chat]
"""
PAID = f"""name: bot
version: 1.2.0
type: workflow
tarball: https://kdeps.io/api/v1/download/bot/1.2.0
sha256: {SHA}
description: Answers mail
pricing:
  monthly: 15
  currency: USD
seller: acme
"""
MEMBERS = {"joe"}


def good(_url):
    return SHA, ""


def quiet(function, *args):
    """Return the result of function and what it printed."""
    out = io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
        return function(*args), out.getvalue()


class Folder(unittest.TestCase):
    """A pull request in a temporary folder: formulas/ and base/."""

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.addCleanup(os.chdir, os.getcwd())
        os.chdir(folder.name)
        os.mkdir("formulas")
        os.mkdir("base")

    def write(self, text, file="bot.yaml", folder="formulas"):
        with open(os.path.join(folder, file), "w", encoding="utf-8", newline="") as f:
            f.write(text)

    def refuses(self, problems, words):
        self.assertTrue(any(words in p for p in problems), f"no {words!r} in {problems}")


class Reading(unittest.TestCase):
    def test_reads_top_level_keys(self):
        values, keys = formula.top_level("---\nname: 'bot' # mine\ntags:\n  - a\npricing:\n  monthly: 5\n")
        self.assertEqual(values, {"name": "bot", "tags": "", "pricing": ""})
        self.assertEqual(keys, {"name", "tags", "pricing"})

    def test_accepts_plain_formulas(self):
        for text in (
            FREE,
            PAID,
            "---\n# note\n" + FREE,
            FREE + "readme: |\n  It's [one\n",
            FREE + "homepage: the '90s\n",
            FREE.replace("Answers mail", "\"It's a \\\"bot\\\"\" # x"),
            FREE.replace("[llm, chat]", "\n- llm\n- 'a b'"),
        ):
            self.assertIsNone(formula.unreadable(text), text)

    def test_refuses_what_a_yaml_parser_reads_in_another_way(self):
        for text in (
            FREE + '"pricing": {monthly: 5}\n',
            FREE + "pricing : {monthly: 5}\n",
            FREE + "github: evil/bot\n",
            "{name: bot}\n",
            FREE + "---\nname: other\n",
            FREE + "\r\nseller: acme",
            FREE + "x: 1\u2028pricing: 2\n",
            FREE.replace("acme/bot\n", "acme/bot\n  other\n"),
            FREE.replace("github: acme", "github: !!str acme"),
            'readme: "one\n' + FREE + '"\n',
            "tags: [a,\n" + FREE + "]\n",
            'x:\n  - k: !!str "one\n' + FREE + '"\n',
        ):
            self.assertIsNotNone(formula.unreadable(text), text)

    def test_orders_versions(self):
        names = ["1.0.0-alpha", "1.0.0-alpha.2", "1.0.0-alpha.10", "1.0.0", "1.2.0", "1.10.0"]
        keys = [formula.version_key(n) for n in names]
        self.assertEqual(keys, sorted(keys))
        self.assertIsNone(formula.version_key("latest"))


class FreeFormulas(Folder):
    def check(self, file="bot.yaml", author="acme", checksum=good):
        return check_formulas.check(f"formulas/{file}", "base", author, MEMBERS, checksum)

    def test_accepts_new_and_newer_formulas(self):
        self.write(FREE)
        self.assertEqual(self.check(), [])
        self.write(FREE.replace("1.2.0", "1.1.9"), folder="base")
        self.assertEqual(self.check(), [])

    def test_refuses_wrong_fields(self):
        for old, new, words in (
            ("description: Answers mail\n", "", "missing or empty: description"),
            ("name: bot", "name: other", "must be formulas/other.yaml"),
            ("name: bot", "name: Bot", "cannot name a package"),
            ("version: 1.2.0", "version: latest", "three numbers"),
            ("type: workflow", "type: tool", "Use one of"),
            (SHA, "abc", "64 digits"),
            ("github: acme/bot", "github: acme", "<owner>/<repo>"),
        ):
            self.write(FREE.replace(old, new))
            self.refuses(self.check(), words)

    def test_refuses_a_tarball_from_somewhere_else(self):
        for address in (
            "https://evil.example/bot.tar.gz",
            "http://github.com/acme/bot/archive/refs/tags/v1.2.0.tar.gz",
            "https://github.com/evil/bot/archive/refs/tags/v1.2.0.tar.gz",
            "https://github.com/acme/bot/archive/0123456789abcdef.tar.gz",
            "https://github.com/acme/bot/archive/refs/tags/../../../../evil/bot/x.tar.gz",
            "https://raw.githubusercontent.com/acme/bot/main/bot.tar.gz",
        ):
            self.write(FREE.replace("https://github.com/acme/bot/archive/refs/tags/v1.2.0.tar.gz", address))
            self.refuses(self.check(), "tarball must be")

    def test_accepts_the_places_of_a_release(self):
        for address, github in (
            ("https://github.com/acme/bot/releases/download/v1.2.0/bot.kdeps", "acme/bot"),
            ("https://codeload.github.com/acme/bot/tar.gz/refs/tags/v1.2.0", "Acme/bot"),
            ("https://raw.githubusercontent.com/kdeps/packages/main/workflows/bot/1.2.0.kdeps", "kdeps/packages"),
        ):
            self.assertTrue(check_formulas.from_repository(address, github), address)

    def test_refuses_a_bad_release(self):
        self.write(FREE)
        self.refuses(self.check(checksum=lambda _: ("b" * 64, "")), "not the checksum")
        self.refuses(self.check(checksum=lambda _: ("", "gone")), "cannot download")

    def test_keeps_the_history_of_a_package(self):
        self.write(FREE)
        for old, new, words in (
            ("acme/bot", "other/bot", "belongs to other/bot"),
            (SHA, "b" * 64, "published already"),
            ("1.2.0", "1.10.0", "is older"),
        ):
            self.write(FREE.replace(old, new), folder="base")
            self.refuses(self.check(), words)

    def test_a_paid_package_can_become_free(self):
        self.write(FREE)
        self.write(PAID, folder="base")
        self.assertEqual(self.check(), [])

    def test_only_the_owner_removes_a_package(self):
        self.write(FREE, folder="base")
        self.refuses(self.check(author="eve"), "Only its owner")
        self.assertEqual(self.check(author="Acme"), [])
        self.assertEqual(self.check(author="joe"), [])

    def test_only_kdeps_changes_its_assets(self):
        self.write(FREE, "base-tool-x.yaml")
        self.refuses(self.check("base-tool-x.yaml", author="eve"), "assets of kdeps")
        self.refuses(self.check("base-gone.yaml", author=""), "assets of kdeps")
        self.assertEqual(self.check("base-tool-x.yaml", author="Joe"), [])

    def test_refuses_other_files(self):
        self.write(FREE, "bot.yml")
        self.refuses(self.check("bot.yml"), "only <name>.yaml")
        os.symlink("nowhere", "formulas/link.yaml")
        self.refuses(self.check("link.yaml"), "not a link")

    def test_main(self):
        self.write(FREE)
        with mock.patch.object(check_formulas, "check", return_value=["no"]):
            code, out = quiet(check_formulas.main, ["x", "base", "formulas/bot.yaml"])
        self.assertEqual((code, out), (1, "::error::no\n"))
        self.assertEqual(quiet(check_formulas.main, ["x", "base"])[0], 0)
        self.assertEqual(quiet(check_formulas.main, ["x"])[0], 2)


class PaidFormulas(Folder):
    def check(self, author="acme"):
        return check_paid_formulas.check("formulas/bot.yaml", author, "base", MEMBERS)

    def test_only_the_seller_publishes(self):
        self.write(PAID)
        self.assertEqual(self.check("Acme"), [])
        self.refuses(self.check("eve"), "Only the seller")
        self.write(PAID.replace("seller: acme", "seller: kdeps"))
        self.assertEqual(self.check("joe"), [])
        self.refuses(self.check("kdeps"), "Only the seller")

    def test_only_the_seller_changes_or_removes(self):
        self.write(PAID, folder="base")
        self.refuses(self.check("eve"), "can remove")
        self.assertEqual(self.check(), [])
        self.write(FREE)
        self.refuses(self.check("eve"), "sold by acme")
        self.write(PAID.replace("seller: acme", "seller: eve"))
        self.refuses(self.check("eve"), "sold by acme")

    def test_a_paid_formula_does_not_take_over_a_free_package(self):
        self.write(FREE, folder="base")
        self.write(PAID.replace("seller: acme", "seller: eve"))
        self.refuses(self.check("eve"), "free package of acme")
        self.write(PAID)
        self.assertEqual(self.check(), [])

    def test_refuses_wrong_fields(self):
        for old, new, words in (
            ("name: bot", "name: other", "name must be bot"),
            ("download/bot/1.2.0", "download/bot/1.1.0", "needs tarball"),
            ("seller: acme\n", "", "needs seller"),
            (f"sha256: {SHA}\n", "", "missing or empty: sha256"),
            (SHA, "abc", "64 digits"),
            ("version: 1.2.0", "version: new", "three numbers"),
            ("seller: acme", "seller: acme\n\"seller\": eve", "no quotes"),
        ):
            self.write(PAID.replace(old, new))
            self.refuses(self.check(), words)

    def test_main(self):
        self.write(PAID)
        args = ["x", "acme", "base", "formulas/bot.yaml"]
        self.assertEqual(quiet(check_paid_formulas.main, args)[0], 0)
        args[1] = "eve"
        self.assertEqual(quiet(check_paid_formulas.main, args)[0], 1)
        self.assertEqual(quiet(check_paid_formulas.main, ["x"])[0], 2)


class PaidListings(Folder):
    def copy(self, text, name="bot"):
        return copy_paid_listings.copy("formulas", [{"name": name, "yaml": text}])

    def test_writes_new_and_changed_formulas(self):
        self.assertEqual(self.copy(PAID.rstrip("\n")), (["bot"], []))
        with open("formulas/bot.yaml", encoding="utf-8") as f:
            self.assertEqual(f.read(), PAID)
        self.assertEqual(self.copy(PAID), ([], []))

    def test_never_takes_the_place_of_another_package(self):
        for old, words in ((FREE, "free package"), (PAID.replace("acme", "other"), "sold by other")):
            self.write(old)
            written, problems = self.copy(PAID)
            self.assertEqual(written, [])
            self.refuses(problems, words)

    def test_refuses_bad_entries(self):
        for name, text in (
            ("../bot", PAID),
            ("base-bot", PAID),
            (None, PAID),
            ("bot", None),
            ("bot", FREE),
            ("bot", PAID + "github: acme/bot\n"),
            ("other", PAID),
            ("bot", PAID.replace("kdeps.io", "evil.example")),
            ("bot", PAID + "seller: eve\n"),
            ("bot", PAID + "#" * copy_paid_listings.MAX_BYTES),
        ):
            written, problems = self.copy(text, name)
            self.assertEqual((written, len(problems)), ([], 1), (name, text))
        self.assertEqual(os.listdir("formulas"), [])

    def test_main(self):
        for data, code in (({"formulas": [{"name": "bot", "yaml": PAID}]}, 0), ({"error": "x"}, 1), ([], 1)):
            with open("list.json", "w", encoding="utf-8") as f:
                json.dump(data, f)
            self.assertEqual(quiet(copy_paid_listings.main, ["x", "formulas", "list.json"])[0], code)
        with mock.patch.object(copy_paid_listings, "fetch", return_value=None):
            self.assertEqual(quiet(copy_paid_listings.main, ["x", "formulas"])[0], 0)


class WholeRegistry(Folder):
    def check(self, checksum=good):
        return check_registry.check_all("formulas", True, checksum, lambda _: None)

    def test_accepts_a_good_registry(self):
        self.write(FREE + "dependencies:\n  shop: any\n")
        self.write(PAID.replace("bot", "shop"), "shop.yaml")
        self.assertEqual(self.check(), (2, []))

    def test_finds_problems(self):
        for text, words in (
            (FREE + "dependencies:\n  gone: '>=1.0.0'\n", "depends on gone"),
            (FREE.replace("name: bot", "name: other"), "the package is other"),
            (FREE.replace("github: acme/bot\n", ""), "missing or empty: github"),
            (FREE.replace("github.com/acme", "github.com/eve"), "not a release of acme/bot"),
            (PAID.replace("download/bot", "download/other"), "download address"),
            (FREE + "name: bot\n", "two times"),
        ):
            self.write(text)
            self.refuses(self.check()[1], words)
        self.write("x", "note.txt")
        self.refuses(self.check()[1], "note.txt")

    def test_finds_lost_and_changed_releases(self):
        self.write(FREE)
        self.refuses(self.check(lambda _: ("b" * 64, ""))[1], "the release changed")
        tries = []
        self.refuses(self.check(lambda url: (tries.append(url) or "", "gone"))[1], "cannot download")
        self.assertEqual(len(tries), check_registry.TRIES)

    def test_an_empty_registry_is_an_error(self):
        self.assertEqual(quiet(check_registry.main, ["x", "formulas"])[0], 1)


if __name__ == "__main__":
    unittest.main()
