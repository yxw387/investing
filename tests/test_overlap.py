import json
import tempfile
import unittest
from pathlib import Path
from research.overlap import collect


class Overlap(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.row = dict(key='one', type='Holding', unit='SH', ticker='ABC.A',
                        cusip='000000001', previousQuantity=0, quantity=1,
                        symbolStatus='matched')
        self.fund = dict(id='demo', name='Demo', cik='1', comparable=True,
                         valueVerified=True, previousValueVerified=True,
                         current=dict(period='2026-09-30', filed='2026-11-12',
                                      accession='demo', source='https://www.sec.gov/'),
                         previous=dict(period='2026-06-30'), changes=[self.row])

    def run_data(self, identifiers=None):
        (self.root/'manifest.json').write_text(json.dumps(dict(funds=[self.fund])))
        (self.root/'demo.json').write_text(json.dumps(self.fund))
        return collect(self.root, '2026-09-30', identifiers)

    def test_options_unmatched_and_aggregation(self):
        self.fund['changes'].extend([dict(self.row,key='two',quantity=3),
                                    dict(self.row,key='three',type='Call'),
                                    dict(self.row,key='four',symbolStatus='unresolved')])
        data = self.run_data()
        self.assertEqual(data['rows']['ABC-A'][1], [[0,0,4]])
        self.assertEqual(data['missing'],1)

    def test_wrong_prior(self):
        self.fund['previous']['period']='2026-03-31'
        with self.assertRaises(ValueError):
            self.run_data()

    def test_duplicate(self):
        self.fund['changes'].append(self.row)
        with self.assertRaises(ValueError):
            self.run_data()

    def test_cross(self):
        from io import StringIO
        from research.overlap import cross
        data = self.run_data()
        head = 'symbol,date,market,alpha_rank,alpha_bucket\n'
        row = 'ABC-A,2026-11-16,US,1,demo\n'
        result = cross(data,StringIO(head+row+'OTHER,2026-11-16,US,,\nX,2026-11-15,HK,,'))
        self.assertEqual(result['unmatched'],1)
        self.assertFalse(result['results'][0]['both'])
        data['rows']['ABC-A'][1].append([1,1,2])
        self.assertTrue(cross(data,StringIO(head+row))['results'][0]['both'])
        for bad in [row+row,row.replace('11-16','11-11'),row+'X,2026-11-17,US,,']:
            with self.assertRaises(ValueError):
                cross(data,StringIO(head+bad))

    def test_exact_mapping_and_coverage_dates(self):
        from io import StringIO
        from research.overlap import cross
        self.row.update(ticker=None, symbolStatus=None, cusip='037833100')
        directory = dict(rows={'037833100':'AAPL'}, as_of='2026-11-13', source='test')
        data = self.run_data(directory)
        self.assertEqual(data['mapping']['recovered_positions'], 1)
        self.assertEqual(data['rows']['AAPL'][0], '037833100')
        screen = 'symbol,date,market,alpha_rank,alpha_bucket\nAAPL,2026-11-16,US,1,test\n'
        self.assertEqual(cross(data, StringIO(screen))['unmatched'], 0)
        for day in ['2026-11-17', '2026-11-05']:
            data['mapping']['as_of'] = day
            with self.assertRaisesRegex(ValueError, 'Stale or future'):
                cross(data, StringIO(screen))

    def test_conflicting_cusip_or_ticker_is_quarantined(self):
        self.row.update(ticker='SYY', cusip='871829107')
        for rows in [{'87184T101':'SYY'}, {'871829107':'OTHER'}]:
            data = self.run_data(dict(rows=rows, source='test', as_of='2026-11-12'))
            self.assertIn('SYY', data['ambiguous'])
            self.assertFalse(data['rows'])
        self.fund['changes'].append(dict(self.row, key='two', ticker='OTHER'))
        self.assertEqual(self.run_data()['ambiguous'], ['OTHER', 'SYY'])

    def test_spy_workbook_checks(self):
        from research.identifiers import load_spy, valid_cusip
        from zipfile import ZipFile
        self.assertTrue(valid_cusip('037833100'))
        self.assertTrue(valid_cusip('67066G104'))
        self.assertFalse(valid_cusip('037833101'))
        self.assertFalse(valid_cusip('37833100'))
        path = self.root/'partial.xlsx'
        with ZipFile(path, 'w') as archive:
            archive.writestr('xl/sharedStrings.xml', '<sst>' + ''.join(
                f'<si><t>{s}</t></si>' for s in ['SPY','As of 24-Dec-2026',
                    'Ticker','Identifier','Local Currency']) + '</sst>')
            archive.writestr('xl/worksheets/sheet1.xml', '''<worksheet><sheetData>
                <row r="2"><c r="B2" t="s"><v>0</v></c></row>
                <row r="3"><c r="B3" t="s"><v>1</v></c></row>
                <row r="5"><c r="B5" t="s"><v>2</v></c><c r="C5" t="s"><v>3</v></c>
                <c r="H5" t="s"><v>4</v></c></row></sheetData></worksheet>''')
        with self.assertRaisesRegex(ValueError, 'Incomplete'):
            load_spy(path)
