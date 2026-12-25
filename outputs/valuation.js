function presentValue(z,g,w,t,margin,roc) {
  let rate=Math.max(z.invest,Math.max(0,g)/roc), profit=z.rev*margin*(1-z.tax),pv=0,years=[]
  for(let y=1;y<=10;y++){
    let a=Math.max(0,(y-5)/5), growth=g+(t-g)*a, reinvest=rate+(t/.12-rate)*a
    profit*=1+growth
    let cash=profit*(1-reinvest),discounted=cash/(1+w)**y
    pv+=discounted
    years.push([y,growth,reinvest,cash,discounted])
  }
  let tv=profit*(1+t)*(1-t/.12)/(w-t)/(1+w)**10
  return {years,pv,tv,price:Math.max(0,(pv+tv+z.net-z.minority)/z.shares*z.fx),rate}
}
function valuation(x){
 const z=x.model, panel=$('panel')
 if(!z){if(x.dcf_error)panel.querySelector('h2').insertAdjacentHTML('afterend','<p class="hint">估值数据不足，待核验</p>');return}
 let controls=[['growth','前五年增速',z.g],['discount','折现率 WACC',z.w],['terminal','永续增速',z.t],['margin','营业利润率',z.margin],['roi','增量 ROIC',z.roc]]
 let box=document.createElement('div')
 box.id='valuation'
 box.innerHTML='<div class="dcftitle"><b>现金流折现 · '+x.currency+'/股</b><button id="resetDCF">还原</button></div><div id="fair"></div><div class="scenarios">'+['保守','基准','乐观'].map((n,j)=>'<button class="'+(j===1?'on':'')+'" data-j="'+j+'">'+n+'<strong>'+fmt([x.dcf_bear,x.dcf,x.dcf_bull][j])+'</strong></button>').join('')+'</div><div class="assumptions">'+controls.map(([id,name])=>'<label>'+name+' %<input type="number" step="any" id="'+id+'"></label>').join('')+'</div><small>仅试算当前个股，列表和导出保留基准假设。</small><div id="flow"></div><details open><summary>折现率与永续增速敏感度</summary><div id="sensitivity"></div></details><details><summary>现金流与每股估值明细</summary><div id="bridge"></div></details><details><summary>模型输入与报表来源</summary><p>滚动期末 '+z.period+' · '+z.ccy+' 百万<br>收入 '+fmt(z.rev)+' · 营业利润 '+fmt(z.op)+'<br>过去三年营收年化增长 '+fmt(z.historical,true)+'<br>税率 '+fmt(z.tax,true)+' · 历史再投资基准 '+fmt(z.invest,true)+'<br>参考财年 '+z.inv_periods.join('、')+'<br>滚动 FCFF 估算 '+fmt(z.actual)+'<br>现金及短投减债务 '+fmt(z.net)+'<br>少数股权与优先股 '+fmt(z.minority)+'<br>加权股数 '+fmt(z.shares)+' 百万股</p>'+(z.fx===1?'':'<p>'+z.fxdate+' · 1 '+z.ccy+' = '+z.fx.toFixed(5)+' '+x.currency+'</p>')+['income-statement','balance-sheet','cash-flow-statement'].map((p,i)=>'<a target="_blank" href="'+esc(z.url+p+'/')+'">'+['利润表','资产负债表','现金流量表'][i]+'</a>').join(' · ')+'</details>'+(z.actual==null?'<p class="hint">滚动现金流明细不全，再投资基准取历史年度中位数。</p>':'')
 panel.querySelector('h2').after(box)
 const buttons=Array.from(box.querySelectorAll('[data-j]'))
 function update(s){
    buttons.forEach((b,j)=>b.classList.toggle('on',j-1===s))
    const [g,w,t,m,r]=controls.map(([id])=>$(id).value=== $(id).dataset.display?Number($(id).dataset.raw):$(id).valueAsNumber/100)
    const tmax=z.tmax==null?.12:Math.min(.12,z.tmax)
    if(![g,w,t,m,r].every(Number.isFinite)||g<=-1||g>1||w<=t||w<=0||w>1||t<0||t>tmax||m<=0||m>1||r<=0||r>2){
      $('fair').textContent='请检查假设。永续增速须在 0% 至报表币种无风险利率之间，且低于折现率。'
      $('sensitivity').innerHTML=$('bridge').innerHTML=$('flow').innerHTML='';return
    }
    const a=presentValue(z,g,w,t,m,r),v=a.price, ratio=v/x.price-1
    $('fair').innerHTML='<small>'+(s==null?'自定义': ['保守','基准','乐观'][s+1])+'估值　收盘 '+fmt(x.price)+'</small><div><strong>'+fmt(v)+'</strong>　<span class="'+(ratio<0?'loss':'')+'">'+(ratio>0?'+':'')+fmt(ratio,true)+'</span></div><small>相对现价空间 · 安全边际 '+(v?fmt(1-x.price/v,true):'—')+'</small>'
    $('flow').innerHTML='<p>前五年再投资率 '+fmt(a.rate,true)+'<br>终值占企业价值 '+(a.pv+a.tv>0?fmt(a.tv/(a.pv+a.tv),true):'—')+'</p>'+(a.rate>=1?'<small>再投资率达到或超过 100%，前期现金流非正。</small>':'')
    const levels=[t-.005,t,t+.005]
    $('sensitivity').innerHTML='<small>行是 WACC，列是永续增速 · '+x.currency+'/股</small><table><thead><tr><th>WACC</th>'+levels.map(v=>'<th>'+fmt(v,true)+'</th>').join('')+'</tr></thead><tbody>'+[w-.01,w,w+.01].map((cost,i)=>'<tr><th>'+fmt(cost,true)+'</th>'+levels.map((term,j)=>'<td class="'+(i===1&&j===1?'base':'')+'">'+(term>=0&&term<=tmax&&cost>term?fmt(presentValue(z,g,cost,term,m,r).price):'—')+'</td>').join('')+'</tr>').join('')+'</tbody></table>'
    $('bridge').innerHTML='<small>'+z.ccy+' 百万 · 年末折现</small><table><thead><tr><th>年</th><th>增速</th><th>再投资率</th><th>FCFF</th><th>现值</th></tr></thead><tbody>'+a.years.map(([y,b,c,d,e])=>'<tr><td>'+y+'</td><td>'+fmt(b,true)+'</td><td>'+fmt(c,true)+'</td><td>'+d.toFixed(0)+'</td><td>'+e.toFixed(0)+'</td></tr>').join('')+'</tbody></table><p>十年现金流现值 '+fmt(a.pv)+'<br>终值现值 '+fmt(a.tv)+'<br>企业价值 '+fmt(a.pv+a.tv)+'<br>加净现金 '+fmt(z.net)+'<br>减少数股权及优先股 '+fmt(z.minority)+'<br>普通股价值 '+fmt(a.pv+a.tv+z.net-z.minority)+'<br>除以 '+fmt(z.shares)+' 百万股 × 汇率 '+z.fx.toFixed(5)+'<br><b>'+x.currency+' '+fmt(v)+' / 股</b></p>'
 }
 function chooseCase(s){
    controls.forEach(([id,name,base],i)=>{let v=base+s*[.03,-.01,.005,0,0][i];if(id==='terminal'&&z.tmax!=null)v=Math.min(v,z.tmax);$(id).dataset.raw=v;$(id).value=+(100*v).toFixed(2);$(id).dataset.display=$(id).value})
    update(s)
 }
 controls.forEach(([id])=>$(id).oninput=()=>update(null))
 buttons.forEach((b,j)=>b.onclick=()=>chooseCase(j-1))
 $('resetDCF').onclick=()=>chooseCase(0)
 chooseCase(0)
}
