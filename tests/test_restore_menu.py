import io
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from roadie import cli
from roadie.paths import Paths
from roadie.ui import Prompter


class RestoreMenuTest(unittest.TestCase):
    """Menu "Restore a backup": pick, key, warning, the word "restore", then the setup steps."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.paths = Paths(Path(self.tmp.name))
        self.archive = Path(self.tmp.name) / "roadie-backup-2026-11-20.tar.age"
        self.archive.write_text("x")
        self.env = mock.Mock()

    def tearDown(self):
        self.tmp.cleanup()

    def run_menu(self, lines, key_ok=True, restored=0):
        from roadie.ops import backup
        ui = Prompter(inp=io.StringIO("\n".join(lines) + "\n"), out=io.StringIO(), secret_reader=lambda p: "AGE-KEY")
        with mock.patch.object(backup, "archives", return_value=[self.archive]), \
                mock.patch.object(backup, "key_opens", return_value=key_ok), \
                mock.patch.object(backup, "restore_running", return_value=restored) as restore, \
                mock.patch.object(cli, "_run_setup", return_value=0) as setup, \
                mock.patch.object(cli.Answers, "restore"):
            code = cli._restore_menu(self.env, self.paths, ui, None, None)
        return code, restore, setup, ui.out.getvalue()

    def test_cancelled_without_the_word(self):
        code, restore, setup, out = self.run_menu(["1", ""])
        self.assertEqual(code, 0)
        restore.assert_not_called()
        setup.assert_not_called()

    def test_wrong_key_changes_nothing(self):
        code, restore, _, _ = self.run_menu(["1"], key_ok=False)
        self.assertEqual(code, 1)
        restore.assert_not_called()

    def test_restore_then_setup_runs_like_an_update(self):
        code, restore, setup, out = self.run_menu(["1", "restore"])
        self.assertEqual(code, 0)
        restore.assert_called_once_with(self.env, self.archive, "AGE-KEY")
        self.assertTrue(setup.call_args.kwargs.get("update"))

    def test_failed_restore_does_not_run_setup(self):
        code, _, setup, _ = self.run_menu(["1", "restore"], restored=1)
        self.assertEqual(code, 1)
        setup.assert_not_called()

    def test_back(self):
        code, restore, _, _ = self.run_menu(["2"])
        self.assertEqual(code, 0)
        restore.assert_not_called()


class BackupsMenuTest(unittest.TestCase):
    """Menu "Backups": create, restore, delete, back (a real user's wish, keeps the main menu short)."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.paths = Paths(Path(self.tmp.name))
        self.archive = Path(self.tmp.name) / "roadie-backup-2026-11-20.tar.age"
        self.archive.write_text("x")

    def tearDown(self):
        self.tmp.cleanup()

    def run_menu(self, lines):
        from roadie.ops import backup
        ui = Prompter(inp=io.StringIO("\n".join(lines) + "\n"), out=io.StringIO(), secret_reader=lambda p: "")
        with mock.patch.object(backup, "archives", return_value=[self.archive]), \
                mock.patch.object(backup, "run", return_value=0) as create, \
                mock.patch.object(backup, "delete") as delete, \
                mock.patch.object(cli, "_restore_menu", return_value=0) as restore:
            code = cli._backups_menu(mock.Mock(), self.paths, ui, None, None)
        return code, create, delete, restore

    def test_back(self):
        code, create, delete, restore = self.run_menu(["4"])
        self.assertEqual(code, 0)
        create.assert_not_called(), delete.assert_not_called(), restore.assert_not_called()

    def test_create_and_restore(self):
        self.assertEqual(self.run_menu(["1"])[1].call_count, 1)
        self.assertEqual(self.run_menu(["2"])[3].call_count, 1)

    def test_delete_asks_first(self):
        _, _, delete, _ = self.run_menu(["3", "1", "n", "4"])  # no: nothing deleted, back to the list
        delete.assert_not_called()
        _, _, delete, _ = self.run_menu(["3", "1", "y", "4"])
        delete.assert_called_once()
        self.assertEqual(delete.call_args.args[1], self.archive)


class UsenetMenuApplyTest(unittest.TestCase):
    def run_menu(self, changed):
        from roadie import usenet_menu
        ui = Prompter(inp=io.StringIO(""), out=io.StringIO())
        with tempfile.TemporaryDirectory() as tmp, \
                mock.patch.object(cli.Answers, "restore") as restore, \
                mock.patch.object(cli.Answers, "from_dict") as from_dict, \
                mock.patch.object(usenet_menu, "manage", return_value=changed), \
                mock.patch.object(cli, "_run_setup", return_value=0) as setup:
            restore.return_value.to_dict.return_value = {"usenet": {}, "_marker": 1}
            from_dict.return_value.secret_values.return_value = []
            cli._usenet_menu(mock.Mock(), Paths(Path(tmp)), ui, None, None)
        return setup, from_dict

    def test_nothing_changed_nothing_applied(self):
        setup, _ = self.run_menu(False)
        setup.assert_not_called()

    def test_change_applied_like_change_settings(self):
        setup, from_dict = self.run_menu(True)
        self.assertTrue(setup.call_args.kwargs.get("change"))
        self.assertNotIn("_marker", from_dict.call_args.args[0])  # markers stay in the state file
