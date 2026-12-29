"""Replay five saved cases and independently check the alternative reverse scenarios."""
from copy import deepcopy
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / '.cursor/skills/personal-valuation/scripts'))
import check_valuation as cv


def reprice(record, high_margin=False):
    case = deepcopy(record)
    ticker = case['identity']['ticker']
    model = case['model_input']
    base = model['scenarios'][1]
    model['scenarios'] = [base]
    target = record['reverse_case']['value']
    if ticker == 'MRNA':
        branch = base['branches'][2]
        ramp = [0, .08, .22, .43, .65, .83, .95, 1, 1, 1, 1, .95, .9, .8, .65, .45]
        for row, share in zip(branch['cashflows'][2:], ramp, strict=True):
            row['amount'] += (target - 17000) * share * .5 * (.55 * .79 - .05)
    else:
        forecast = base['forecast']
        if ticker in ('TME', 'PDD'):
            forecast['ebit_margin'] = [target] * 10
            if ticker == 'TME':
                assert forecast['revenue_growth'][:4] == [0] * 4
        else:
            if high_margin:
                target = record['sensitivity']['growth_at_30pct_margin']
                margins = forecast['ebit_margin']
                forecast['ebit_margin'] = [
                    m + (.30 - margins[-1]) * i / 9 for i, m in enumerate(margins)
                ]
            forecast['revenue_growth'][1:] = [target] * 9
    recovered = cv.per_share(cv.run_tool(case)['scenario_results'][0])
    assert abs(recovered - case['identity']['price']) < .001
    return round(recovered, 4)


if __name__ == '__main__':
    for ticker in ('TME', 'PDD', 'MRNA', 'TWST', 'TSLA'):
        path = ROOT / 'valuations' / ticker / '2026-12-29' / 'record.json'
        record = json.loads(path.read_text())
        assert cv.run_tool(record) == record['saved_output']
        assert cv.evaluate(record, path)['failed'] == json.loads(
            path.with_name('check-report.json').read_text()
        )['failed']
        recovered = [reprice(record)]
        if ticker in ('TWST', 'TSLA'):
            recovered.append(reprice(record, True))
        print(ticker, recovered)
