"""Reconcile RMB million statements and isolate margin sensitivity in the saved USD models."""
import json
import sys
from pathlib import Path
from copy import deepcopy

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / '.cursor/skills/personal-valuation/scripts'))
import check_valuation as cv

# Revenue, cost of revenue, marketing, G&A, R&D (TME included in operating costs), EBIT.
PDD = {
    '2025': (431845.713,188801.753,125287.932,8157.733,16496.164,93102.131),
    '9M25': (307934,133646,90936,4946,11501,66905),
    'Q3 25': (108277,46841,30323,1755,4332,25026),
    'H1 26': (218587,94910,63441,3921,8985,47330),
    'Q2 26': (112358,48017,29668,2342,4567,27764),
    'Q3 26': (108341,45243,25296,1579,5059,31164)
}
# Revenue, gross profit, operating expenses, acquisition-related amortization if available.
TME = {
    '2025': (32902,14535,4857,None),
    '9M25': (24261,10673,3610,291),
    'Q3 25': (8463,3682,1311,97),
    'H1 26': (16828,7495,2506,246),
    'Q2 26': (8933,3949,1295,157),
    'Q3 26': (8941,3823,1532,225)
}


def combine(a, b, sign=1):
    return tuple(x + sign*y if x is not None and y is not None else None
                 for x,y in zip(a,b,strict=True))


def reconcile(ticker, data):
    data = data.copy()
    data['Q1 26'] = combine(data['H1 26'],data['Q2 26'],-1)
    data['9M26'] = combine(data['H1 26'],data['Q3 26'])
    data['LTM'] = combine(combine(data['2025'],data['9M25'],-1),data['9M26'])
    for period,row in data.items():
        if ticker == 'PDD':
            rev,cost,marketing,admin,rd,ebit = row
            assert abs(rev-cost-marketing-admin-rd-ebit) < .01
            metrics = [rev-cost,marketing,admin+rd,ebit]
        else:
            rev,gross,expense,amort = row
            metrics = [gross,expense,gross-expense]
            if amort is not None:
                metrics.append(gross-expense+amort)
            ebit = gross-expense
        print(ticker,period,[round(x/rev*100,2) for x in metrics])
    return rev,ebit


def review(ticker, data, path, grid):
    rev,ebit = reconcile(ticker,data)
    source = ROOT/'valuations'/ticker/'2026-12-29'/'record.json'
    old = json.loads(source.read_text())
    assert cv.evaluate(old,source)['passed']
    for key,amount in [('revenue',rev),('ebit',ebit)]:
        assert abs(old['history'][key]*6.7045-amount)<.01
    record = deepcopy(old)
    record.pop('saved_output')
    forecast = record['model_input']['scenarios'][1]['forecast']
    assert record['model_input']['scenarios'][1]['name']=='Base'
    forecast['ebit_margin'] = [v/100 for v in path]
    if ticker == 'TME':
        assert forecast['revenue_growth'][:4] == [0]*4
        record['model_input']['scenarios'][0]['forecast']['ebit_margin'][:2]=[.245,.24]
    record['assumptions']['assumptions'] = [
        x for x in record['assumptions']['assumptions'] if not
        ('Base margin' in x or 'First year growth' in x)]
    record['assumptions']['assumptions'].append(
        {'base EBIT margin %':path,'other inputs':'unchanged from parent'})
    if ticker=='TME':
        record['assumptions']['assumptions'].append('Bear year 1–2 margins 24.5% and 24% on continued channel spending. Minimum annual net reinvestment RMB 200m.')
    record['previous_record']='../record.json'
    record['change_explanation']='Margin-only review. See research/reviews/2026-12-29-pdd-tme.md.'
    record['saved_output']=cv.run_tool(record)
    assert record['saved_output']['model_version']=='2.0.0'
    record['sensitivity']={}
    stress=deepcopy(record)
    if ticker=='TME':
        stress['model_input']['scenarios'][1]['forecast']['revenue_growth'][4]=0
        label='delay_to_2032'
    else:
        stress['model_input']['base']['other_claims']+=100000/6.7045
        label='less_RMB100bn'
    record['sensitivity'][label]=cv.per_share(cv.base_scenario(cv.run_tool(stress)))
    print(label,record['sensitivity'][label])
    folder=source.parent/'margin-review'
    folder.mkdir(exist_ok=True)
    dest=folder/'record.json'
    report=cv.evaluate(record,dest)
    assert report['passed'],report['failed']
    report.pop('output',None)
    report['record']=str(dest.relative_to(ROOT))
    print(ticker,'review',report['value_per_share'])
    for margin in grid:
        case=deepcopy(record)
        case['model_input']['scenarios'][1]['forecast']['ebit_margin']=[margin/100]*10
        value=cv.per_share(cv.base_scenario(cv.run_tool(case)))
        record['sensitivity'][f'flat_{margin}pct']=value
        print(ticker,margin,round(value,3))
    reverse = deepcopy(record)
    reverse['model_input']['scenarios'][1]['forecast']['ebit_margin']=[record['reverse_case']['value']]*10
    recovered = cv.per_share(cv.base_scenario(cv.run_tool(reverse)))
    assert abs(recovered-record['identity']['price'])<.001
    assert cv.evaluate(record,dest)['passed']
    for filename, payload in [('record.json',record),('check-report.json',report)]:
        (folder/filename).write_text(json.dumps(payload,ensure_ascii=False,indent=2)+'\n')


if __name__=='__main__':
    review('PDD',PDD,[21,21]+[21.5]*8,[16,20,21.5,22,23])
    review('TME',TME,[25.5,25.5,26,26,26.5]+[27]*5,[23,25,26,27,29])
