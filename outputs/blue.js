const extra={blue_qualified:'初筛',blue_base:'基准',blue_bear:'保守',blue_bull:'乐观',blue_upside:'相对空间',blue_mos:'安全边际',roic_used:'ROIC',wacc:'WACC',spread:'ROIC−WACC',ke:'股权成本',roe:'滚动 ROE',equity_spread:'ROE−Ke',pb:'P/B',bvps:'每股净资产',beta:'β',rf:'无风险利率',erp:'风险溢价'}
const pc=v=>v==null?'—':(100*v).toFixed(2)+'%',points=v=>v==null?'—':(100*v).toFixed(2)+' pp'
function cell(x,k){
 if(k==='blue_qualified')return x[k]?'<b class="positive">通过</b>':x.blue_reason.includes('核验')?'待核验':'未过'
 if(k==='alpha_bucket')return esc(x[k]||'—')
 if(k==='alpha_score'||k==='alpha_rank')return x[k]==null?'—':x[k]
 if(['spread','equity_spread','fcf_spread','growth_gap','earn_spread'].includes(k))return points(x[k])
 if(['beta','pb','bvps','blue_base','blue_bear','blue_bull'].includes(k))return fmt(x[k])
 return pc(x[k])
}
function switchTab(k){
 tab=k;key=({alpha:'alpha_score',stable:'blue_upside',bank:'blue_upside',valued:'upside',has_spread:'spread',drop:'r30'})[tab]||'dd52'
 sign=['r30','dd52'].includes(key)?1:-1
 $('status').value='all';$('sector').value='';$('query').value='';render()
}
function robustBlue(x){return x.blue_qualified&&x.blue_bear>x.price&&(x.bank?x.equity_spread:x.spread)>0}
function filterBlue(x){
 return !['bank','stable'].includes(tab)||({all:true,stress:robustBlue(x),passed:x.blue_qualified,discount:x.blue_discount,other:!x.blue_qualified})[$('status').value]
}
function capitalInfo(x){
 let c=x.capital,b=x.blue_info
 const src=urls=>[...new Set(urls.filter(u=>/^https:\/\//.test(u)))].map((u,i)=>'<a target="_blank" rel="noopener" href="'+esc(u)+'">来源 '+(i+1)+'</a>').join(' · ')
 let header=!x.bank&&x.wacc==null?'股权成本 '+pc(x.ke)+' · 暂无可比回报':x.bank?'滚动 ROE '+pc(x.roe)+' − Ke '+pc(x.ke)+' = '+points(x.equity_spread):'ROIC '+pc(x.roic_used)+' − WACC '+pc(x.wacc)+' = '+points(x.spread)
 let block='<div class="cap"><b>'+header+'</b><details><summary>资本成本与数据口径</summary>β '+fmt(c.beta)+(c.beta_industry?' · '+esc(c.beta_industry):'')+(c.beta_reg!=null?' · 回归 β '+fmt(c.beta_reg):'')+'<br>无风险利率 '+pc(c.rf)+'（'+esc(c.rf_date)+'）<br>风险溢价 '+pc(c.erp)+'（'+esc(c.erp_period)+'）'+'<br>CAPM 股权成本 '+pc(c.ke)+(x.wacc!=null?'<br>债务占比 '+pc(c.wd)+' · 税前债务成本 '+pc(c.kd)+' · 税率 '+pc(c.tax):'')+'<p>'+esc(x.cost_basis)+'</p>'+src([c.rf_url,c.erp_url,c.beta_source,c.source,c.ratio_url])+'</details></div>'
 if(x.model)block+='<small>'+(x.independent?'独立复核，未进复利池 · ':'')+esc(x.model.rate_note)+' · 估值折现率 '+pc(x.model.w)+'</small>'
 if(x.blue_group){
 let rows=Object.entries(b.details||{}).map(([k,v])=>'<p><b>'+esc(k)+'</b>　'+esc(v)+'</p>').join('')
 block='<b>'+x.blue_group+'　'+(x.blue_qualified?'初筛通过':'未入选')+'</b><p>'+esc(x.blue_reason)+'</p>'+(x.stable&&x.spread<0?'<p class="hint">当期 ROIC 低于资本成本。分红稳定仍需复核维持性资本开支和举债情况。</p>':'')+block+
 (x.blue_base!=null?'<div class="band"><b>'+esc(x.blue_method)+' · '+x.currency+'/股</b><div class="scenarios">'+['bear','base','bull'].map((k,i)=>'<div>'+['保守','基准','乐观'][i]+'<strong>'+fmt(x['blue_'+k])+'</strong></div>').join('')+'</div>收盘 '+fmt(x.price)+'　安全边际 '+pc(x.blue_mos)+'<br><small>'+(x.bank?'常态 ROE '+pc(b.normal_roe)+' · 模型 Ke '+pc(b.ke):'折现率 '+pc(b.discount_rate)+' · 终值占比 '+pc(b.terminal_weight))+'</small></div>':'')+'<details><summary>筛选依据与估值参数</summary>'+rows+src(b.sources||[])+'</details><hr>'
 }
 $('panel').querySelector('h2').insertAdjacentHTML('afterend',block)
}
