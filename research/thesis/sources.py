"""Reuse the SEC inbox without acknowledging anyone else's filings."""
import time
from datetime import date,timedelta
from research import monitor
from .registry import ROOT,now,fingerprint
from .ledger import ingest


def scan(db,companies,tickers,since=None,fetch=monitor.events.get_submissions,prices=(),root=ROOT):
    folder=root/'work/research'
    folder.mkdir(parents=True,exist_ok=True)
    sec=monitor.connect(folder/'inbox.sqlite')
    for ticker in tickers:
        cik='0000310158' if ticker=='MRK' else companies[ticker]['cik']
        last=db.execute("SELECT max(at) FROM checks WHERE issuer=? AND source='SEC' AND ok=1",(ticker,)).fetchone()[0]
        start=since or (str(date.fromisoformat(last[:10])-timedelta(days=2)) if last else now()[:10])
        recovery=db.execute('SELECT start FROM recovery WHERE issuer=?',(ticker,)).fetchone()
        if recovery:
            start=min(start,recovery[0])
        with db:
            db.execute('INSERT OR REPLACE INTO recovery VALUES(?,?)',(ticker,start))
        stamp=now()
        def checked(value):
            data=fetch(value)
            if ticker not in data['tickers']:
                raise ValueError('Ticker mismatch')
            return data
        for attempt in range(2):
            _,errors=monitor.poll(sec,{ticker:cik},checked)
            if not errors:
                break
            if attempt==0:
                time.sleep(.5)
        with db:
            if errors:
                db.execute('INSERT INTO checks VALUES(?,?,?,?,?)',(ticker,'SEC',stamp,0,'Source unavailable or identity mismatch'))
                n=db.execute("SELECT count(distinct substr(at,1,10)) FROM checks WHERE issuer=? AND source='SEC' AND at>?",(ticker,last or '')).fetchone()[0]
                if n>=3:
                    db.execute('INSERT OR IGNORE INTO alerts VALUES(?,?,?)',(fingerprint(ticker,last,'outage'),stamp,ticker+' SEC 持续不可用，需补查'))
                continue
            count=0
            for acc,day,form,url in sec.execute('SELECT accession,filed,form,url FROM filings WHERE cik=? AND filed BETWEEN ? AND ? ORDER BY filed',(int(cik),start,stamp[:10])):
                e=dict(issuer=ticker,publication_date=day,original_url=url,source_type='SEC',
                       accession_number=acc,source_location='EDGAR submissions',verification_status='index_only',
                       factual_summary=form+' · 申报索引，待核读正文',materiality='high',kind='filing')
                if ticker=='MRK':
                    e['related_theses']=[]
                count+=bool(ingest(db,e,prices))
            db.execute('DELETE FROM recovery WHERE issuer=?',(ticker,))
            db.execute('INSERT INTO checks VALUES(?,?,?,?,?)',(ticker,'SEC',stamp,1,str(count)))
    sec.close()
