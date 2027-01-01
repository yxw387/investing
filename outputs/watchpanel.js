function valuationWatchlist(data) {
  const header = document.querySelector('header')
  const bar = document.createElement('nav')
  bar.id = 'watch-tabs'
  bar.innerHTML = '<button class="on">市场筛选</button><button>估值跟踪池｜Valuation Watchlist</button>'
  const host = document.createElement('div')
  host.id = 'watchlist-tab'
  const root = host.attachShadow({mode:'open'})
  header.after(bar,host)
  const screens = ['#markets','#nav','main'].map(s=>document.querySelector(s))
  const show = active => {
    screens.forEach(el=>{ if(el) el.style.display = active?'none':'' })
    header.querySelectorAll('small,#intro').forEach(x=>x.hidden=active)
    host.hidden = !active
    Array.from(bar.children).forEach((b,i)=>{
      b.style.background = i===+active?'#103e38':'white'
      b.style.color = i===+active?'white':'#103e38'
    })
  }
  bar.firstChild.onclick=()=>show(false)
  bar.lastChild.onclick=()=>show(true)
  show(location.hash==='#watchlist')
  const esc = x=>String(x??'UNKNOWN').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]))
  const fmt = x=>Number.isFinite(x)?x.toLocaleString('en-US',{maximumFractionDigits:2,minimumFractionDigits:2}):'—'
  const pct = x=>Number.isFinite(x)?(x*100).toFixed(1)+'%':'—'
  const model = c=>c.versions.at(-1)||{}
  const quote = c=>c.quote?.price
  const repo = path=>path?.startsWith('local/')?'本地归档 · '+esc(path):
    '<a target="_blank" rel="noopener" href="https://github.com/yxw387/investing/blob/main/'+esc(path)+'">'+esc(path)+'</a>'
  const companies=data.companies
  const count=fn=>companies.filter(fn).length
  const cards=[['已研究',count(c=>c.status!=='研究线索')],['正式估值',count(c=>c.versions.length)],['低于基准',count(c=>c.metrics.discount>0)],
    ['折价 ≥ 20%',count(c=>c.metrics.discount>=.2)],['本交易日触发',count(c=>c.tasks.some(t=>t.day===c.quote?.date))],
    ['待重估',count(c=>c.status==='REVALUATION REQUIRED')],['待判断',data.decisions]]
  const filters=[['行业',c=>c.industry],['研究状态',c=>c.status],['估值方法',c=>model(c).method],['触发状态',c=>c.trigger]]
  root.innerHTML=`<style>
    *{box-sizing:border-box}section,dialog{background:white;padding:20px;border-radius:16px;border:1px solid #dae5df;color:#193832}
    .cards{display:grid;grid-template-columns:repeat(7,1fr);gap:8px;margin:14px 0}
    .cards div{background:#ecf4ef;border-radius:10px;padding:11px 14px;font-size:13px}.cards b{font-size:25px;display:block}
    .filters{display:flex;gap:7px;flex-wrap:wrap;margin:17px 0}
    button,select,input{font:inherit;background:white;color:inherit;border:1px solid #c6d9d1;border-radius:9px;padding:7px;min-width:0}
    button,select,tr[data-i]{cursor:pointer}button:hover,tr[data-i]:hover{background:#eff8f3}
    table{width:100%;font-size:14px;border-collapse:collapse;font-variant-numeric:tabular-nums;white-space:nowrap}
    th,td{border-bottom:1px solid #e1e9e5;text-align:right;padding:10px 7px}th{background:#f1f6f3}
    td:first-child,th:first-child{text-align:left;position:sticky;left:0;background:white;z-index:1}
    td button{border:0;padding:0;font-weight:700;color:#006450}small{color:#57736b;display:block;max-width:166px;overflow:hidden;text-overflow:ellipsis}
    a,.pos{color:#007055}dialog{width:min(780px,96vw);max-height:90vh;overflow-wrap:anywhere}dialog::backdrop{background:#0b332d77}
    h2,h3{margin:6px 0}p{margin:7px 0}.scroll{overflow:auto}#close{float:right;position:sticky;top:0}
    .hint{font-size:13px;color:#536f67}svg{vertical-align:middle}.warn{color:#934d22}
    @media(max-width:850px){.cards{grid-template-columns:repeat(3,1fr)}.cards div{padding:8px;font-size:12px}
    .cards b{font-size:20px}section{padding:10px}.filters>*{flex:1 1 40%;max-width:100%}td:first-child small{max-width:96px}}
  </style><section><h2>估值跟踪池</h2>
  <div class="hint">收盘覆盖 ${count(c=>c.quote)} / ${companies.length}　·　刷新 ${esc(new Date(data.updated).toLocaleString('zh-CN'))}　·　仅供研究，非交易指令</div>
  <div class="cards">${cards.map(([k,n])=>'<div>'+k+'<b>'+n+'</b></div>').join('')}</div>
  <div class="filters"><input aria-label="搜索" placeholder="代码或公司名">
  ${filters.map(([label,fn])=>'<select aria-label="'+label+'"><option value="">全部'+label+'</option>'+
    [...new Set(companies.map(fn).filter(Boolean))].sort().map(s=>'<option>'+esc(s)+'</option>').join('')+'</select>').join('')}
  <select aria-label="排序"><option value="">复核优先</option><option value="discount">折价率 ↓</option><option value="upside">潜在回报 ↓</option>
  <option value="distance">距离最近</option><option value="date">估值最新</option></select></div>
  <p class="hint">● 当前价　<span class="pos">▬ Bear / Base / Bull</span>　<span class="warn">▴ 研究线</span>　·　— 数据不足或不适用　·　MODEL_ONLY 仅模型检查通过</p>
  <div class="scroll"><table><thead><tr>${'公司 当前价格 估值区间 Bear Base Bull 折价率 潜在回报 下一研究线 距触发 估值日期 状态'.split(' ').map(h=>'<th>'+h+'</th>').join('')}</tr></thead><tbody></tbody></table></div>
  <dialog><button id="close">关闭</button><article></article></dialog></section>`
  const $=s=>root.querySelector(s)
  function range(c,width=150){
    const vals=model(c).values, p=quote(c)
    if(!vals?.every(Number.isFinite))return '—'
    const points=vals.concat(c.lines.map(x=>x[0]),p??[])
    const lo=Math.min(...points), hi=Math.max(...points)
    const x=n=>7+(width-14)*(n-lo)/(hi-lo||1)
    return `<svg width="${width}" height="36" role="img" aria-label="估值区间">
      <path d="M7 16 H${width-7}" stroke="#d7e2dc" stroke-width="2"/>
      <path d="M${x(vals[0])} 16 H${x(vals[2])}" stroke="#83c0a6" stroke-width="6"/>
      ${vals.map(n=>'<path stroke="#12735b" stroke-width="2" d="M'+x(n)+' 10v12"><title>'+fmt(n)+'</title></path>').join('')}
      ${c.lines.map(([n])=>'<path fill="#b66b26" d="M'+x(n)+' 23l4 7h-8z"><title>'+fmt(n)+'</title></path>').join('')}
      ${p?'<circle fill="#102f31" cx="'+x(p)+'" cy="16" r="5"><title>'+fmt(p)+'</title></circle>':''}</svg>`
  }
  function chart(c){
    const history=Object.entries(c.series)
    const models=c.versions.filter(v=>v.symbol===model(c).symbol&&v.currency===model(c).currency&&v.values.every(Number.isFinite))
    const dates=[...new Set(history.map(x=>x[0]).concat(models.map(v=>v.date)))].sort()
    if(!dates.length)return '暂无可比数据'
    const all=history.map(x=>x[1]).concat(models.flatMap(v=>v.values))
    const min=Math.min(...all), max=Math.max(...all)
    const x=d=>18+550*(Date.parse(d)-Date.parse(dates[0]))/(Date.parse(dates.at(-1))-Date.parse(dates[0])||1)
    const y=n=>135-125*(n-min)/(max-min||1)
    const dot=(d,n,color)=>'<circle cx="'+x(d)+'" cy="'+y(n)+'" r="4" fill="'+color+'"><title>'+esc(d)+' · '+fmt(n)+'</title></circle>'
    return `<svg viewBox="0 0 590 150" width="100%"><polyline fill="none" stroke="#183a37" stroke-width="2" points="${history.sort().map(([d,n])=>x(d)+','+y(n)).join(' ')}"/>
      ${history.map(([d,n])=>dot(d,n,'#183a37')).join('')}
      ${models.map(v=>v.values.map((n,i)=>dot(v.date,n,['#c67935','#038763','#629bb3'][i])).join('')).join('')}</svg>
      <div class="hint">${esc(dates[0])} — ${esc(dates.at(-1))}　收盘黑线 · 各估值日情景点 橙 / 绿 / 蓝，未向历史回填</div>`
  }
  function detail(c){
    const v=model(c),m=c.metrics
    const field=(k,s)=>'<p><b>'+k+'</b>　'+esc(typeof s==='object'?JSON.stringify(s):s)+'</p>'
    $('article').innerHTML=`<h2>${esc(c.ticker)} · ${esc(c.name)}</h2>
      ${field('标识',[v.exchange,v.security,v.currency,v.cik||c.cik].map(x=>x||'UNKNOWN').join(' · '))}
      ${field('状态',[c.status,c.zone,v.validation,v.kind,v.method,v.version].filter(Boolean).join(' · '))}
      ${field('待复核',c.reason||v.failures)}${field('研究优先级',c.tasks.at(-1)?.priority||c.priority)}${field('人工确认',v.human)}
      ${field('收盘',fmt(quote(c))+' · '+(c.quote?.date||'UNKNOWN'))}
      ${range(c,225)}${field('研究线',c.rule)}${field('各档动作',c.lines)}
      ${field('研究价 / 价格变化 / 基准估值变化 / 最大回撤 / 模型天数',[fmt(v.price),pct(m.price_change),pct(m.value_change),pct(m.drawdown),m.age??'—'].join(' · '))}
      ${field('情景回报',[m.bear,m.upside,m.bull].map(pct).join(' / ')+' · '+(m.position||'—'))}
      ${field('对比上版 · 价格变化 / 价值减市价的差额变化',[pct(m.price_since_prior),fmt(m.gap_change)].join(' · '))}
      <h3>历史估值与收盘</h3>${chart(c)}
      ${c.versions.map(a=>'<p>'+esc(a.date)+'　'+a.values.map(fmt).join(' / ')+'　'+esc(a.validation)+' · '+pct(a.value_change)+'　'+repo(a.path)+'</p>').join('')}
      ${field('历史研究',c.history_note)}${field('模型假设',v.assumptions)}${field('投资逻辑',c.thesis)}
      ${field('反证',c.counter)}${field('失效',c.invalidation)}${field('风险',c.risks)}
      ${field('下次复核',c.checkpoint)}${field('估值验收编号',v.review)}
      ${c.last_review?field('最近研究复核',c.reviewed_at+' · '+c.last_review)+field('验证节点',c.review_trigger)+field('复核指标',c.follow_up):''}
      <h3>复核记录</h3>${c.tasks.map(t=>field(t.day,t.priority+' · '+t.action+' · '+t.status)).join('')||'—'}
      <p>${c.references.map(repo).join('<br>')}<br>${repo('research/universe/universe.csv')} ${c.idea!=='UNKNOWN'?repo(c.idea):''}</p>${field('研究来源',c.ledger)}`
    $('dialog').showModal()
    $('dialog').scrollTop=0
  }
  $('#close').onclick=()=>$('dialog').close()
  function render(){
    const text=$('input').value.trim().toLowerCase()
    const controls=[...root.querySelectorAll('select')], sort=controls.at(-1).value
    const rank=c=>sort==='date'?Date.parse(model(c).date)||0:sort?c.metrics[sort]??-Infinity:
      (c.trigger==='新触发'?6:c.trigger==='区间内'?5:c.status==='REVALUATION REQUIRED'?3:c.versions.length?2:0)+(c.metrics.discount||0)
    const rows=companies.filter(c=>(c.ticker+' '+c.name).toLowerCase().includes(text)&&
      filters.every(([,fn],i)=>!controls[i].value||controls[i].value===fn(c))).sort((a,b)=>rank(b)-rank(a))
    $('tbody').innerHTML=rows.map((c,i)=>{
      const v=model(c), m=c.metrics
      return `<tr data-i="${i}"><td><button>${esc(c.ticker)}</button><small>${esc(c.name)}</small></td>
      <td>${fmt(quote(c))}<small>${esc(c.quote?.currency||'')} ${esc(c.quote?.date||'')}</small></td><td>${range(c)}</td>
      ${(v.values||[null,null,null]).map(n=>'<td>'+fmt(n)+'</td>').join('')}
      <td class="${m.discount>0?'pos':''}">${pct(m.discount)}</td><td>${pct(m.upside)}</td><td>${fmt(m.target)}</td>
      <td>${pct(m.distance)}</td><td>${esc(v.date||'—')}</td><td>${esc(c.trigger)} · ${esc(c.zone==='UNKNOWN'?c.status:c.zone)}
      <small>${esc(v.validation||c.research)}　${esc(c.tasks.at(-1)?.status||'')}</small></td></tr>`
    }).join('')||'<tr><td colspan="12">无匹配公司</td></tr>'
    $('tbody').onclick=e=>{const row=e.target.closest('tr[data-i]');if(row)detail(rows[row.dataset.i])}
  }
  root.addEventListener('input',render)
  render()
}
