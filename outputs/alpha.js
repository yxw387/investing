const alphaExtra={alpha_score:'捡垃圾分',alpha_rank:'排名',alpha_bucket:'路径',fcf_spread:'FCF−门槛',earn_yield:'盈利收益率',rel_value:'同行便宜',value_gap:'折价缺口',implied_g:'隐含增速',growth_gap:'增速差',expected_return:'粗预期回报',excess_return:'超额回报',hurdle:'门槛利率',cycle_trap:'周期陷阱'}
Object.assign(extra,alphaExtra)
function alphaInfo(x){
 if(x.alpha_score==null)return
 const bits=[]
 if(x.alpha)bits.push('捡垃圾 #'+(x.alpha_rank||'—'))
 else bits.push('未进入捡垃圾')
 if(x.alpha_bucket)bits.push(x.alpha_bucket)
 const line='<div class="cap"><b>捡垃圾分 '+(x.alpha_score??'—')+' / 100　'+esc(bits.join(' · '))+'</b><p>'+esc(x.alpha_reason||'')+'</p><small>FCF−门槛 '+points(x.fcf_spread)+'　同行便宜 '+(x.rel_value==null?'—':(x.rel_value*100).toFixed(0)+'%')+'　隐含五年增速 '+pc(x.implied_g)+'　历史减隐含 '+points(x.growth_gap)+'<br>粗预期回报 = FCF 收益率 + 受限增速，再减门槛利率。这是研究排序，不是预测收益。</small></div>'
 $('panel').querySelector('h2').insertAdjacentHTML('afterend',line)
}
