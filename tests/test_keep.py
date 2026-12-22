"""0.4.0 step 5: `sf-load-order keep` (made-up files only)."""
import contextlib
import io
import os
import shutil
import tempfile
import unittest

from sf_load_order import cli, keep


def write(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="") as f:
        f.write(text)
    return path


class KeepTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)
        self.src = write(os.path.join(self.tmp, "src", "Plugins.txt"), "*A.esm\r\nB.esp\r\n")
        self.out = os.path.join(self.tmp, "orders")

    def run_keep(self, *extra, orders=None):
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf), contextlib.redirect_stderr(io.StringIO()):
            code = cli.main(["keep", "--orders", orders or self.out, *extra])
        return code, buf.getvalue()

    def names(self):
        return sorted(os.listdir(self.out)) if os.path.isdir(self.out) else []

    def test_copies_creating_the_folder(self):
        code, out = self.run_keep("--plugins-txt", self.src)
        self.assertEqual(code, 0)
        n = self.names()
        self.assertEqual(len(n), 1)
        self.assertRegex(n[0], r"^plugins-\d{8}-\d{6}\.txt$")
        with open(os.path.join(self.out, n[0]), "rb") as f:
            self.assertEqual(f.read(), b"*A.esm\r\nB.esp\r\n")
        self.assertIn("1 file(s) copied, 0 unchanged", out)

    def test_unchanged_is_skipped_changed_is_kept_too(self):
        self.run_keep("--plugins-txt", self.src)
        code, out = self.run_keep("--plugins-txt", self.src)
        self.assertEqual(code, 0)
        self.assertIn("same as the newest copy", out)
        self.assertEqual(len(self.names()), 1)
        write(self.src, "*A.esm\r\n*B.esp\r\n")
        self.run_keep("--plugins-txt", self.src)
        self.assertEqual(len(self.names()), 2)  # same second: the name moves on, nothing is overwritten

    def test_never_overwrites_a_same_second_file(self):
        import datetime
        now = datetime.datetime(2026, 1, 2, 3, 4, 5)
        os.makedirs(self.out)
        old = write(os.path.join(self.out, "plugins-20260102-030405.txt"), "*Z.esm\r\n")
        status, path, _ = keep.keep_one(self.out, self.src, "plugins", ".txt", now)
        self.assertEqual(status, "copied")
        self.assertTrue(path.endswith("plugins-20260102-030406.txt"))
        with open(old, "rb") as f:
            self.assertEqual(f.read(), b"*Z.esm\r\n")

    def test_vortex_export_copied_as_well(self):
        vx = write(os.path.join(self.tmp, "src", "export.json"), '[{"id": "A.esm", "name": "A.esm", "enabled": true}]')
        code, out = self.run_keep("--plugins-txt", self.src, "--vortex-loadorder", vx)
        self.assertEqual(code, 0)
        n = self.names()
        self.assertEqual(len(n), 2)
        self.assertTrue(any(x.startswith("vortex-loadorder-") and x.endswith(".json") for x in n))
        self.assertIn("2 file(s) copied", out)

    def test_log_refuses_a_kept_copy_anywhere(self):
        # 0.4.1: a kept copy's name is refused even outside --orders (it may sit in another orders
        # folder), and so is a .json inside --orders (0.5.0: .txt, .json and .zip only)
        self.assertEqual(self.run_keep("--plugins-txt", self.src)[0], 0)
        kept = os.path.join(self.out, self.names()[0])
        moved = write(os.path.join(self.tmp, "other", os.path.basename(kept)), "*A.esm\r\n")
        for target in (kept, moved, os.path.join(self.out, "keep.json")):
            code, out = self.run_keep("--plugins-txt", self.src, "--log", target)
            self.assertEqual(code, 2, target)
            self.assertIn("RESULT: CANNOT CHECK: can't use", out)
        with open(moved, "rb") as f:
            self.assertEqual(f.read(), b"*A.esm\r\n")
        self.assertEqual(len(self.names()), 1)

    def test_orders_path_is_a_file(self):
        code, out = self.run_keep("--plugins-txt", self.src, orders=self.src)
        self.assertEqual(code, 2)
        self.assertIn("is a file", out)

    def test_missing_source_makes_no_folder(self):
        code, out = self.run_keep("--plugins-txt", os.path.join(self.tmp, "nope.txt"))
        self.assertEqual(code, 2)
        self.assertIn("isn't a file", out)
        self.assertFalse(os.path.exists(self.out))

    def test_no_default_without_localappdata(self):
        old = os.environ.pop("LOCALAPPDATA", None)
        try:
            code, out = self.run_keep()
        finally:
            if old is not None:
                os.environ["LOCALAPPDATA"] = old
        self.assertEqual(code, 2)
        self.assertIn("--plugins-txt", out)

    def test_kept_copies_are_read_back_by_scan(self):
        from sf_load_order import orderfiles
        self.run_keep("--plugins-txt", self.src)
        files, notes = orderfiles.scan([self.out])
        self.assertEqual((len(files), notes), (1, []))
        self.assertEqual(files[0].time_from, "name")

    def test_kept_copy_time_reads_back_as_utc_now(self):
        # keep names the copy in local time; scan must read that stamp back as UTC (the save's time is UTC), so on a
        # PC that isn't on UTC the time is still within a few seconds of the real UTC time.
        import datetime
        from sf_load_order import orderfiles
        self.run_keep("--plugins-txt", self.src)
        files, _ = orderfiles.scan([self.out])
        now = datetime.datetime.now(datetime.timezone.utc).replace(tzinfo=None)
        self.assertLess(abs((files[0].time - now).total_seconds()), 10)


if __name__ == "__main__":
    unittest.main()
