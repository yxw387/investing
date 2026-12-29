import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from outputs import watchlist


class Coverage(unittest.TestCase):
    def test_explicit_local_choice_including_empty_file(self):
        with tempfile.TemporaryDirectory() as folder:
            local = Path(folder) / "local.txt"
            shared = Path(folder) / "shared.txt"
            shared.write_text("ABC\nABC\n9988.HK\n")
            with patch.object(watchlist, 'WATCHLIST', local), patch.object(watchlist, 'COVERAGE', shared):
                self.assertEqual(watchlist.symbols('US'), {'ABC'})
                self.assertEqual(watchlist.load(local), [])
                local.write_text("")
                self.assertEqual(watchlist.load(), [])
                local.write_text("XYZ")
                self.assertEqual(watchlist.symbols('US'), {'XYZ'})
