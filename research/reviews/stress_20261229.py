"""Reproduce screening sensitivities only, using the archived 28 Dec close."""
from pathlib import Path
import json
import sys

root = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(root/'outputs'), str(root/'.cursor/skills/personal-valuation/scripts')]
import dcf
import check_valuation as checker

def reverse(ticker, data, **changes):
    z = dict(data['model'], **changes)
    assert z['period'] <= data['date'] == z['fxdate'] == '2026-12-28'
    price = data['close']
    g, note = dcf.implied_growth(z, price)
    if g is None:
        print(ticker, changes, note)
        return
    value = dcf.value_at(z, g=g)
    assert abs(value-price) <= max(.01, price*.0001)
    print(ticker, changes, round(g*100, 3), round(value, 3))

if __name__ == '__main__':
    inputs = json.loads(Path(__file__).with_name('2026-12-29-inputs.json').read_text())
    for ticker, row in inputs.items():
        reverse(ticker, row)
    reverse('605499.SS', inputs['605499.SS'], shares=734.19931)
    reverse('605499.SS', inputs['605499.SS'], shares=734.19931, margin=.22)
    reverse('LULU', inputs['LULU'], margin=.15)
    for m in (.32, .30):
        reverse('ADBE', inputs['ADBE'], margin=m)
    reverse('ADBE', inputs['ADBE'], shares=388)
    for ticker in ('TCOM','YMM'):
        record = json.loads((root/f'valuations/{ticker}/2026-12-29/record.json').read_text())
        target = record['identity']['price']
        model = record['model_input']
        forecast = next(x['forecast'] for x in model['scenarios'] if x['name']=='Base')
        original = forecast['ebit_margin']
        def price_at(shift):
            forecast['ebit_margin'] = [m+shift for m in original]
            return checker.per_share(checker.base_scenario(checker.value_fcff.run(model)))
        delta = checker.value_fcff.solve_bisection(price_at, target, -.2, .2, tolerance=.0001)['driver']
        assert abs(price_at(delta)-target)<.001
        print(ticker, 'first EBIT margin %', round(100*(original[0]+delta),3), 'USD',price_at(delta))
        # Stress 25% of gross cash + cross-holdings as unavailable, leave debt unchanged.
        model['base']['cash'] -= .25*(model['base']['cash']+model['base']['cross_holdings'])
        delta = checker.value_fcff.solve_bisection(price_at, target, -.2, .2, tolerance=.0001)['driver']
        assert abs(price_at(delta)-target)<.001
        print(ticker, 'haircut 25%, first EBIT margin %', round(100*(original[0]+delta),3))
