from datetime import date
from unittest import TestCase
from research.ideas.pipeline import ROOT, rows, screen, validate, normalize


class IdeaChecks(TestCase):
    day = date(2026,12,29)

    def test_archive(self):
        data = screen(ROOT/'universe/screen-2026-12-29.csv',self.day)
        records = sum([rows(ROOT/f'{folder}/2026-12-29.tsv','\t') for folder in ('ideas','rejected')],[])
        self.assertEqual(len(data),904)
        self.assertTrue({t for t,r in data.items() if r['alpha_rank']} <= validate(records,self.day))
        self.assertEqual(normalize('605499'),'605499.SS')
        self.assertEqual(normalize('2020'),'2020.HK')
        with self.assertRaises(ValueError):
            screen(ROOT/'universe/screen-2026-12-29.csv',date(2026,12,27))

    def test_reject_duplicate_and_invalid(self):
        row = rows(ROOT/'ideas/2026-12-29.tsv','\t')[0]
        with self.assertRaises(ValueError):
            validate([row,row],self.day)
        for change in [dict(scores='26/10/13/10/9/9/5'),dict(priority='99'),
                       dict(discovery_date='2027-01-01'),dict(research_status='BUY')]:
            with self.assertRaises(ValueError):
                validate([{**row,**change}],self.day)

    def test_review_preserves_first_screen(self):
        from research.ideas.pipeline import latest_records
        latest = latest_records(self.day)
        self.assertEqual(len(latest), 8)
        for ticker in ('ADBE', '605499.SS'):
            self.assertEqual(latest[ticker]['research_status'], 'REJECTED')
        for ticker in ('YMM', 'TCOM', 'NVR'):
            self.assertEqual(latest[ticker]['research_status'], 'WATCH')
        self.assertFalse(latest_records(date(2026,12,28)))
