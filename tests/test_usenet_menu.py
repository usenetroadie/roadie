"""Menu "Usenet and indexers": one provider or indexer at a time (a real user's wish)."""
import io
import unittest

from roadie import usenet_menu
from roadie.ui import Prompter
from tests.test_questions import FakeChecks, provider_no, stored_answers


def manage(lines, data, secrets=()):
    queue = list(secrets)
    out = io.StringIO()
    ui = Prompter(inp=io.StringIO("\n".join(lines) + "\n"), out=out, secret_reader=lambda p: queue.pop(0))
    changed = usenet_menu.manage(ui, data, FakeChecks())
    return changed, data, out.getvalue()


class UsenetMenuTest(unittest.TestCase):
    def test_back_changes_nothing(self):
        before = stored_answers()
        changed, data, _ = manage(["9"], stored_answers())
        self.assertFalse(changed)
        self.assertEqual(data, before)

    def test_add_a_backup_provider(self):
        changed, data, _ = manage(["1", provider_no("eweka"), "other-user", "30"], stored_answers(), ["pw2"])
        self.assertTrue(changed)
        providers = data["usenet"]["providers"]
        self.assertEqual(len(providers), 2)
        self.assertEqual(providers[1]["role"], "backup")
        self.assertEqual(providers[1]["username"], "other-user")

    def test_change_a_provider_keeps_the_others(self):
        data = stored_answers()
        data["usenet"]["providers"].append({**data["usenet"]["providers"][0], "username": "second", "role": "backup"})
        changed, data, _ = manage(["2", "2", "", "new-name", ""], data, [""])  # Enter keeps the password
        self.assertTrue(changed)
        self.assertEqual([p["username"] for p in data["usenet"]["providers"]], ["user", "new-name"])

    def test_remove_the_primary_makes_the_next_one_primary(self):
        data = stored_answers()
        data["usenet"]["providers"].append({**data["usenet"]["providers"][0], "username": "second", "role": "backup"})
        changed, data, _ = manage(["3", "1", "y"], data)
        self.assertTrue(changed)
        self.assertEqual([(p["username"], p["role"]) for p in data["usenet"]["providers"]], [("second", "primary")])

    def test_the_last_provider_cannot_be_removed(self):
        changed, data, out = manage(["3"], stored_answers())
        self.assertFalse(changed)
        self.assertEqual(len(data["usenet"]["providers"]), 1)

    def test_add_an_indexer_as_fallback(self):
        lines = ["5", "Spare", "https://spare.example.com", "", "", "n"]  # name, url, limits, not main
        changed, data, _ = manage(lines, stored_answers(), ["SPAREKEY"])
        self.assertTrue(changed)
        self.assertEqual([(ix["name"], ix.get("fallback")) for ix in data["indexers"]],
                         [("My indexer", False), ("Spare", True)])

    def test_remove_an_indexer_leaves_one_main(self):
        data = stored_answers()
        data["indexers"].append({**data["indexers"][0], "name": "Spare", "fallback": True})
        data["indexers"][0]["fallback"] = False
        changed, data, _ = manage(["7", "1", "y"], data)
        self.assertTrue(changed)
        self.assertEqual([(ix["name"], ix.get("fallback")) for ix in data["indexers"]], [("Spare", None)])

    def test_back_inside_a_pick(self):
        changed, _, _ = manage(["2", "2", "9"], stored_answers())  # change provider -> Back -> Back
        self.assertFalse(changed)

    def test_make_a_backup_the_main_provider(self):
        data = stored_answers()
        first = data["usenet"]["providers"][0]
        data["usenet"]["providers"] += [{**first, "username": "second", "role": "backup"},
                                        {**first, "username": "third", "role": "backup"}]
        changed, data, _ = manage(["4", "2"], data)  # pick the second backup
        self.assertTrue(changed)
        self.assertEqual([(p["username"], p["role"]) for p in data["usenet"]["providers"]],
                         [("third", "primary"), ("user", "backup"), ("second", "backup")])

    def test_make_primary_needs_a_backup(self):
        changed, data, out = manage(["4"], stored_answers())
        self.assertFalse(changed)
        self.assertIn("no backup provider", out)
