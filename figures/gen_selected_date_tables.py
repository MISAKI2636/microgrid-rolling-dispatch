"""从已核验的既有结果生成题面表1/2/3所需四个日期表；不求解模型。"""
from pathlib import Path
import json
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/'code'))
from verify_selected_fixes import main as verify, label


def fmt(v):
    if abs(v)<.005:
        v=0.
    return f'{v:.2f}'


def table(caption, key, headers, rows, note='', subheaders=None):
    # 四日期并列，保留题面全部字段；避免逐日重复表头占用正文页数。
    n=len(rows[0])-1
    out=[r'\begin{table}[!htbp]',r'\centering',r'\setlength{\tabcolsep}{1.25pt}',
         r'\caption{'+caption+r'}',r'\label{tab:'+key+r'}',
         r'\begin{tabular*}{\textwidth}{@{\extracolsep{\fill}}l'+('r'*n)+r'@{}}',r'\toprule']
    out.append(' & '.join(headers)+r' \\')
    if subheaders:
        out.append(' & '.join(subheaders)+r' \\')
    out.append(r'\midrule')
    for row in rows:
        out.append(' & '.join(row)+r' \\')
    out += [r'\bottomrule',r'\end{tabular*}']
    if note:
        out += [r'\par\vspace{2pt}\parbox{\textwidth}{\footnotesize '+note+r'}']
    out += [r'\end{table}','']
    (ROOT/'figures'/('TABLE_'+key+'.tex')).write_text('\n'.join(out),encoding='utf-8')


def main():
    report=verify()
    paper_values=[]
    for q in ['q2','q3']:
        days=report['selected_dates'][q]
        dates=[d['date'][5:] for d in days]
        qname='问题二' if q=='q2' else '问题三'
        pair=q=='q3'
        heads=['时段/日指标']+([r'\multicolumn{2}{c}{'+d+'}' for d in dates] if pair else dates)
        rows=[]
        for h in [10,12,14,16,18,20]:
            idx=h*6
            vals=[fmt(d[k][idx]) for d in days for k in (['g0','g_tilde'] if pair else ['g0'])]
            rows.append([label(idx)]+vals)
            for d in days:
                for k in (['g0','g_tilde'] if pair else ['g0']):
                    paper_values.append({'table':q+'_dates_purchase','date':d['date'],'field':k,
                                         'index0':idx,'value':d[k][idx], 'display':fmt(d[k][idx])})
        if pair:
            for title,k in [('日计划量','plan_kwh'),('日调整后量','adjusted_kwh')]:
                rows.append([title]+[r'\multicolumn{2}{r}{'+fmt(d[k])+'}' for d in days])
            rows.append(['日调整差额']+[r'\multicolumn{2}{r}{'+fmt(d['adjusted_kwh']-d['plan_kwh'])+'}' for d in days])
            for title,k in [('日紧急量','emergency_kwh'),('日实际购电量','actual_kwh'),
                            ('计划结算费','plan_cost'),('调整费','adjust_cost'),
                            ('紧急费','emergency_cost'),('总费用','total_cost')]:
                rows.append([title]+[r'\multicolumn{2}{r}{'+fmt(d[k])+'}' for d in days])
            sub=['']+[v for _ in days for v in [r'$g^0$',r'$\tilde g$']]
        else:
            for title,k in [('全日计划量','plan_kwh'),('全日紧急量','emergency_kwh'),
                            ('全日实际购电量','actual_kwh'),('计划费用（元）','plan_cost'),
                            ('紧急费用（元）','emergency_cost'),('总费用（元）','total_cost')]:
                rows.append([title]+[fmt(d[k]) for d in days])
            sub=None
        table(qname+'四个指定日期的购电量及费用（kWh，元）',q+'_dates_purchase',heads,rows,
              '日期均为2025年。全日量按完整144段计算；总费用含紧急购电费'+
              ('及调整费，计划结算部分为'+r'$\sum_t\pi_t\min(g_t^0,\tilde g_t)$。' if pair else '。'),sub)
        heads=['四小时区间']+[r'\multicolumn{2}{c}{'+d+'}' for d in dates]
        rows=[]
        for b in range(6):
            rows.append([label(b*24,(b+1)*24)]+[fmt(d[k][b]) for d in days for k in ['charge_blocks','discharge_blocks']])
        for title,k in [(r'$0{:}00$ 储电量','s0'),(r'$24{:}00$ 储电量','s_end')]:
            rows.append([title]+[r'\multicolumn{2}{r}{'+fmt(d[k])+'}' for d in days])
        table(qname+'四个指定日期的充放电及首末储电量（kWh）',q+'_dates_storage',heads,rows,
              '充放电量按母线侧实际执行量计，储电量为设备内部电量；日期均为2025年。',
              ['']+[v for _ in days for v in ['充电','放电']])
        heads=[r'\multicolumn{2}{c}{'+d+'}' for d in dates]
        emrows=[]
        for i in range(max(1,max(len(d['emergency']) for d in days))):
            row=[]
            for d in days:
                if i<len(d['emergency']):
                    row.extend([d['emergency'][i]['interval'],fmt(d['emergency'][i]['kwh'])])
                elif i==0:
                    row.extend(['无','0.00'])
                else:
                    row.extend(['---','---'])
            emrows.append(row)
        emrows.append([v for d in days for v in ['全日合计',fmt(d['emergency_kwh'])]])
        # 紧急表按题面表3的日期/时段/电量并列结构。
        table(qname+'四个指定日期的紧急购电结果（kWh）',q+'_dates_emergency',heads,emrows,
              '连续正紧急购电段合并；无紧急购电标为“无”，横线表示无后续区间。合计先以未舍入值求和再保留两位小数。',
              [v for _ in days for v in ['时间段','电量']])
    (ROOT/'reports/selected_fixes_20260913'/'paper_selected_cells.json').write_text(
        json.dumps(paper_values,ensure_ascii=False,indent=2),encoding='utf-8')
    print('Generated six specified-date tables from unchanged matrices.')


if __name__=='__main__':
    main()
