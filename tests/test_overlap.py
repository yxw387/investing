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

    def run_data(self):
        (self.root/'manifest.json').write_text(json.dumps(dict(funds=[self.fund])))
        (self.root/'demo.json').write_text(json.dumps(self.fund))
        return collect(self.root, '2026-09-30')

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
