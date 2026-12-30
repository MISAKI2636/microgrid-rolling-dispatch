"""Recompute and draw the four archived scenarios directly from TABLE_voi.tex."""
import csv,re
from decimal import Decimal
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
def main():
    rows=[]
    for line in (ROOT/'docs/TABLE_voi.tex').read_text(encoding='utf-8').splitlines():
        if '&' not in line: continue
        cells=[v.strip().replace('\\,','') for v in line.split('&')]
        if len(cells)!=6 or not cells[1].isdigit(): continue
        rows.append(dict(nodes=int(cells[1]),cost=Decimal(cells[2]),adjustment=Decimal(cells[3]),emergency=Decimal(cells[4])))
    assert len(rows)==4
    savings=rows[0]['cost']-rows[-1]['cost'];cost_pct=savings/rows[0]['cost']*100
    emergency_pct=(rows[0]['emergency']-rows[-1]['emergency'])/rows[0]['emergency']*100
    assert savings==Decimal('73.16') and round(cost_pct,2)==Decimal('5.21') and round(emergency_pct,2)==Decimal('86.87')
    out=ROOT/'docs/results';out.mkdir(exist_ok=True)
    with (out/'dispatch-summary.tsv').open('w',encoding='utf-8',newline='') as f:
        w=csv.DictWriter(f,fieldnames=rows[0],delimiter='\t',lineterminator='\n');w.writeheader();w.writerows(rows)
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    from matplotlib import font_manager
    names={f.name for f in font_manager.fontManager.ttflist};font=next(n for n in ('Microsoft YaHei','Noto Sans CJK SC','SimHei') if n in names)
    plt.rcParams.update({'font.family':font,'axes.unicode_minus':False})
    fig,axes=plt.subplots(2,1,figsize=(11,8),dpi=160,facecolor='white')
    fig.subplots_adjust(left=.22,right=.91,top=.80,bottom=.12,hspace=.55)
    fig.text(.06,.93,'预报更新后，重算剩余时段的购电计划',fontsize=23,weight='bold',color='#102B43')
    fig.text(.06,.86,'334 天留出期仿真 · 节省 73.16 万元（5.21%） · 紧急购电减少 86.87%',fontsize=14,color='#006E70')
    labels=['零点基线','00 + 12 时','00 + 12 + 18 时','00 + 06 + 12 + 18 时']
    colors=['#AE460E','#98ABBA','#98ABBA','#006E70']
    for ax,key,title,limit in zip(axes,('cost','emergency'),('A  合计费用（万元，已含调整费用）','B  紧急购电量（kWh）'),(1650,245000)):
        values=[float(r[key]) for r in rows];ax.barh(labels,values,color=colors,height=.58);ax.invert_yaxis()
        for i,v in enumerate(values):ax.text(v+limit*.015,i,f'{v:,.2f}',va='center',fontsize=12,color='#102B43')
        ax.set_xlim(0,limit);ax.set_title(title,loc='left',pad=13,color='#102B43',fontsize=14)
        ax.spines[['top','right','left']].set_visible(False);ax.grid(axis='x',alpha=.15);ax.set_axisbelow(True)
    fig.text(.06,.035,'来源：docs/TABLE_voi.tex，tab:voi。基线与滚动方案同时改变预报来源和决策时刻；不代表实际运营收入。',fontsize=11,color='#476079')
    fig.savefig(ROOT/'docs/figures/dispatch-costs.png',facecolor='white');plt.close(fig)
    print(f'PASS costs: savings={savings}; reduction={cost_pct:.6f}%; emergency={emergency_pct:.6f}%')
if __name__=='__main__':main()
