"""PDD: reconcile 2026Q3 liquidity and replay sensitivities, RMB million unless stated."""
from copy import deepcopy
from pathlib import Path
import json
import sys

root = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(root / '.cursor/skills/personal-valuation/scripts'))
import check_valuation as cv

def run():
    path = root/'valuations/PDD/2026-12-29/margin-review/record.json'
    record = json.loads(path.read_text())
    assert cv.evaluate(record,path)['passed']
    assert cv.run_tool(record)==record['saved_output']
    assert record['saved_output']['model_version']=='2.0.0'
    fx, ads = 6.7045, 1474.25
    liquid = 125518+329862
    assert liquid == 455380
    assert 85134-55666-4485 == (125518+82197)-(108901+73831)
    assert 220422.862+66033.596+19599.692+7351.532 == 313407.682
    assert abs(31164+5389-408-70-36075)<.01
    merchant_gap = 111966+18895-82197
    print('Merchant stress RMB m',merchant_gap)
    credit = (liquid-45000)*.85+115747*.75
    print('asset amount RMB m, USD/ADS')
    for v in (liquid,liquid+115747,credit,liquid-merchant_gap,liquid+82197-208917):
        print(round(v,2),round(v/fx/ads,2))
    base = record['model_input']['base']
    assert abs((base['cash']+base['cross_holdings']-base['other_claims'])*fx-credit)<.01
    print('bridge fraction, USD per ADS: original margins, flat 16%, flat 16% and zero explicit growth')
    for weight in (1,.75,.5,0):
        answers=[]
        for case in range(3):
            model=deepcopy(record['model_input'])
            model['base']['other_claims'] += (1-weight)*credit/fx
            forecast=model['scenarios'][1]['forecast']
            if case:
                forecast['ebit_margin']=[.16]*10
            if case==2:
                forecast['revenue_growth']=[0]*10
                model['scenarios'][1]['terminal']['growth']=0
            answers.append(round(cv.per_share(cv.base_scenario(cv.value_fcff.run(model))),2))
        print(weight,answers)
    print('assumed tax, residual EBIT RMB m, % proxy GMV')
    for tax in (.15,.16,.17,.18,.19,.20):
        residual=36075-6570/tax
        print(tax,round(residual),round(100*residual/(18000*fx),2))
    prc_rate = 21430/125696.408
    residual = 36075-(6570-303/4)/prc_rate
    print('FY25 tax proxy, offshore PBT and EBIT with half net non-op offshore',
          prc_rate,residual,residual-(36075-31164)/2)
    for a,b,ga,gb in [(95060,64296,.038,.048),(118710,95060,.025,.038)]:
        print('implied online retail growth %',round(100*((a-b)/(a/(1+ga)-b/(1+gb))-1),2))
    for growth in (.05,.08):
        print('share gain pp, excess growth fraction',22*((1+growth)/1.02-1),(growth-.02)/growth)
    print('merchandise penetration',118710/407251)

if __name__=='__main__':
    run()
