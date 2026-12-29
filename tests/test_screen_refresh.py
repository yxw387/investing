from argparse import Namespace
from datetime import date
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'outputs'))
import refresh
import blue


class RefreshTests(unittest.TestCase):
    def test_close_freshness_and_regression(self):
        target = {'US': date(2026, 12, 28)}
        def check(*days, previous=''):
            return refresh.check_close([{'market': 'US', 'date': d} for d in days],
                                       target, {'US': previous})

        self.assertEqual(check('2026-12-24'), {'US': '2026-12-24'})
        for days in [(), ('2026-12-29',), ('2026-12-23',), ('2026-12-24', '2026-12-28')]:
            with self.subTest(days=days), self.assertRaises(ValueError):
                check(*days)
        with self.assertRaises(ValueError):
            check('2026-12-24', previous='2026-12-28')

    def test_new_close_reprices_both_pb_and_display(self):
        old = {'bvps': 50, 'pb': 2, 'details': {'市净率': '2.00 倍'}}
        result = blue.reprice_bank(old, 120)
        self.assertEqual(result['pb'], 2.4)
        self.assertEqual(result['details']['市净率'], '2.40 倍')
        self.assertEqual(old['details']['市净率'], '2.00 倍')
        for bvps in (None, 0, -1):
            missing = blue.reprice_bank(dict(old, bvps=bvps), 120)
            self.assertIsNone(missing['pb'])
            self.assertNotIn('市净率', missing['details'])

    def test_reassigned_ticker_rejected(self):
        old = [{'symbol': 'EXAMPLE', 'cik': '0000000001'}]
        refresh.check_identity(old, old)
        with self.assertRaisesRegex(ValueError, 'CIK changed'):
            refresh.check_identity(old, [{'symbol': 'EXAMPLE', 'cik': '0000000002'}])

    def test_quote_update_cannot_reset_snapshot_age(self):
        with TemporaryDirectory() as tmp:
            source = Path(tmp)
            for name in refresh.SNAPSHOT:
                path = source / f'{name}.json'
                path.write_text('{}')
                stamp = refresh.datetime(2026, 12, 28, tzinfo=refresh.timezone.utc).timestamp()
                refresh.os.utime(path, (stamp, stamp))
            seed = [{'date': '2026-12-28'}]
            for day in ('2026-12-14', '2026-12-11', '2026-12-29'):
                (source / 'snapshot.json').write_text(json.dumps({'financial_snapshot': day}))
                if day == '2026-12-14':
                    actual = refresh.snapshot_day(source, seed, date(2026, 12, 28))
                    self.assertEqual(actual, day)
                else:
                    with self.assertRaises(ValueError):
                        refresh.snapshot_day(source, seed, date(2026, 12, 28))

    def test_validation_failure_preserves_published_result(self):
        with TemporaryDirectory() as tmp:
            daily = Path(tmp)
            (daily / 'outputs').mkdir()
            screen = daily / 'outputs' / 'screen.csv'
            screen.write_text('last known good')
            root = daily / 'attempt'
            root.mkdir()
            args = Namespace(markets='US', cached=False, quotes_only=False)
            failure = subprocess.CalledProcessError(1, ['run.py'])
            with patch.object(refresh, 'DAILY', daily), patch.dict(refresh.os.environ, SEC_USER_AGENT='test'), \
                    patch.object(refresh.subprocess, 'run', side_effect=failure), \
                    self.assertRaises(subprocess.CalledProcessError):
                refresh.refresh(root, args)
            self.assertEqual(screen.read_text(), 'last known good')
            self.assertFalse((daily / 'outputs' / 'refresh.json').exists())
