import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from research import refresh13f as sec
from research.overlap import collect


def document(period, filed, acc, quantity=2, form='13F-HR', amendment=''):
    row = f"""<infoTable><cusip>123456789</cusip><titleOfClass>COM</titleOfClass>
      <sshPrnamtType>SH</sshPrnamtType><sshPrnamt>{quantity}</sshPrnamt><value>90</value></infoTable>"""
    return f"""ACCESSION NUMBER: {acc}
FILED AS OF DATE: {filed.replace('-', '')}
<XML><cover><credentials><cik>1</cik></credentials>
<periodOfReport>{period[5:]}-{period[:4]}</periodOfReport>
<submissionType>{form}</submissionType><amendmentType>{amendment}</amendmentType>
<tableEntryTotal>2</tableEntryTotal><tableValueTotal>180</tableValueTotal></cover></XML>
<XML><informationTable>{row}{row}</informationTable></XML>"""


class Refresh13F(unittest.TestCase):
    def setUp(self):
        self.recent = dict(reportDate=['2025-03-31', '2024-12-31'],
                           form=['13F-HR', '13F-HR'],
                           accessionNumber=['0000000001-25-000002', '0000000001-25-000001'],
                           filingDate=['2025-05-08', '2025-02-01'],
                           acceptanceDateTime=['2025-05-08T13:20:00Z', '2025-02-01T14:30:00Z'])
        self.period = self.recent['reportDate'][0]
        self.meta = sec.select(self.recent, self.period)
        self.text = document(self.period, self.meta['filed'], self.meta['accession'])

    def test_identity_totals_and_invalid_positions(self):
        self.assertEqual(sec.parse(self.text, 1, self.meta)['rows'][0]['quantity'], 4)
        for before, after in [('>180<', '>179<'), ('<cik>1', '<cik>3'), ('03-31', '06-30'),
                              ('20250508', '20250507'), ('<sshPrnamt>2', '<sshPrnamt>-1'),
                              ('000002', '000003'), ('tableEntryTotal>2', 'tableEntryTotal>3')]:
            with self.assertRaises(ValueError):
                sec.parse(self.text.replace(before, after), 1, self.meta)

    def test_duplicate_and_conflicting_accessions(self):
        for series in self.recent.values():
            series.append(series[0])
        self.assertEqual(sec.select(self.recent, self.period), self.meta)
        self.recent['acceptanceDateTime'][-1] = '2025-05-09T12:00:00Z'
        with self.assertRaisesRegex(ValueError, 'conflicting duplicate'):
            sec.select(self.recent, self.period)
        self.recent['accessionNumber'][-1] = '0000000001-25-000099'
        with self.assertRaisesRegex(ValueError, 'multiple originals'):
            sec.select(self.recent, self.period)

    def test_only_complete_restatement_supersedes_original(self):
        for key, value in zip(self.recent, [self.period, '13F-HR/A', '0000000001-25-000003',
                                           '2025-05-09', '2025-05-09T10:30:00Z']):
            self.recent[key].append(value)
        latest = sec.select(self.recent, self.period)
        self.assertEqual(latest['form'], '13F-HR/A')
        txt = document(self.period, latest['filed'], latest['accession'], form='13F-HR/A',
                       amendment='RESTATEMENT')
        self.assertEqual(sec.parse(txt, 1, latest)['total'], 180)
        with self.assertRaisesRegex(ValueError, 'amendment'):
            sec.parse(txt.replace('RESTATEMENT', 'NEW HOLDINGS'), 1, latest)

    @patch.dict(os.environ, SEC_USER_AGENT='unit-test')
    @patch.object(sec.events, 'get_submissions')
    def test_cached_replay_and_failure_isolation(self, submissions):
        submissions.return_value = {'filings': {'recent': self.recent}}
        with tempfile.TemporaryDirectory() as tmp:
            source = Path(tmp)
            cache = source / 'cache'
            cache.mkdir()
            fund = dict(id='manager', name='Demo', cik='0000000001')
            (source/'manager.json').write_text(json.dumps(fund))
            (source/'manifest.json').write_text(json.dumps(dict(funds=[fund])))
            (source/'security-identifiers.json').write_text(json.dumps(
                {'123456789': dict(ticker='XYZ', symbolStatus='matched')}))
            for i, end in enumerate(self.recent['reportDate']):
                meta = sec.select(self.recent, end)
                txt = document(end, meta['filed'], meta['accession'], 2-i)
                (cache/(meta['accession']+'.txt')).write_text(txt)
            out = sec.refresh(source, self.period, cache)
            folder = Path(out['folder'])
            self.assertEqual(collect(folder, self.period)['rows']['XYZ'][1], [[0, 2, 4]])
            self.assertEqual(out['folder'], sec.refresh(source, self.period, cache)['folder'])
            (cache/(self.meta['accession']+'.txt')).write_text('broken')
            with self.assertRaisesRegex(ValueError, 'no verified'):
                sec.refresh(source, self.period, cache)
            self.assertEqual(collect(folder, self.period)['rows']['XYZ'][1], [[0, 2, 4]])
            self.assertEqual(json.loads((source/'manager.json').read_text()), fund)
