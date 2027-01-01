"""Collect dated SEC index evidence at trigger time. No semantic sign-off."""
import sys
from .quotes import ROOT
sys.path.insert(0,str(ROOT/'outputs'))
try:
    from events import get_submissions, filings
finally:
    sys.path.pop(0)


def start(task,model):
    cik=model['cik']
    if not cik.isdigit() or model['market']!='US':
        task['filing_status']='UNKNOWN'
        return
    try:
        data=get_submissions(int(cik))
        if task['ticker'] not in data['tickers'] or int(data['cik'])!=int(cik):
            raise ValueError('Security mismatch')
        recent=data['filings']['recent']
        if not recent['filingDate'] or max(recent['filingDate'])<model['date'][:4]+'-01-01':
            raise ValueError('Stale index')
        task['filings']=[dict(date=d,form=f,accession=a) for d,f,a in zip(
            recent['filingDate'],recent['form'],recent['accessionNumber'],strict=True)
            if model['date']<=d<=task['day']]
        task['last_reports']=[r for r in filings(data) if r['date']<=task['day']][:5]
        task['evidence'].append('https://data.sec.gov/submissions/CIK'+cik+'.json')
        task['checks'].append('SEC 主体及申报索引，尚未核读全部原文')
        task['filing_status']='INDEX_ONLY'
    except (ValueError,KeyError,TypeError,OSError,IndexError,AttributeError) as exc:
        task.update(filing_status='UNKNOWN',filing_error=type(exc).__name__)


def reprice(task):
    """Price-only counterfactual, holding all economic assumptions fixed."""
    from research.validation.valuation import cv
    from research.validation.record import fingerprint
    from .catalog import read
    path=(ROOT/task['path']).resolve()
    if not path.is_relative_to(ROOT/'valuations') or not path.is_file():
        return
    record=read(path)
    if fingerprint(record)!=task['model'] or record['tool']['name']!='value_fcff.py':
        return
    price=task['quote']['price']
    model=dict(record['model_input'],current_price=price)
    cases=cv.value_fcff.run(model)['scenario_results']
    task['constant_model']={v['name']:cv.per_share(v) for v in cases}
    task['checks'].append('历史输入不变，情景复算；不代表内在价值未变')
    driver=record.get('reverse_valuation',{}).get('primary',{}).get('driver')
    if record.get('reverse_case',{}).get('driver')=='flat EBIT margin':
        driver='ebit_margin'
    if driver not in ('ebit_margin','revenue_growth'):
        return
    try:
        low,high=(.001,.8) if driver=='ebit_margin' else (-.3,.5)
        task['price_only_reverse']=cv.value_fcff.reverse(model,price,driver,'Base',low,high)
    except (ValueError,ArithmeticError,cv.value_fcff.ModelError):
        task['unresolved'].append('当前价单变量反解不可用')
