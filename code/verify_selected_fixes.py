"""只读核验选定问题；不导入求解器、不修改数组或工作簿。

核验完整结果矩阵、原附件、工作簿全部购电单元格、充放电和紧急区间。
输出审查证据和时间映射，供指定日期制表及修复报告使用。
"""
from pathlib import Path
import csv
import hashlib
import json
import datetime as dt
import numpy as np
import openpyxl

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / 'reports' / 'selected_fixes_20260913'
DATES = [dt.date(2025, 2, 1) + dt.timedelta(days=i) for i in range(334)]
SPEC = ['2025-03-20', '2025-06-21', '2025-09-23', '2025-12-21']


def read_json(name):
    return json.loads((ROOT / 'figures' / name).read_text(encoding='utf-8'))


def same(a, b, atol=1e-7):
    aa, bb = np.asarray(a, float), np.asarray(b, float)
    assert aa.shape == bb.shape, (aa.shape, bb.shape)
    assert np.isfinite(aa).all() and np.isfinite(bb).all()
    error = float(np.max(np.abs(aa-bb))) if aa.size else 0.
    assert error <= atol, error
    return error


def label(j, end=None):
    def hm(m):
        return f'{m//60:02d}:{m%60:02d}'
    return hm(j*10) + '-' + hm((j+1 if end is None else end)*10)


def intervals(arr):
    active = np.flatnonzero(np.asarray(arr) > 1e-6)
    groups = np.split(active, np.flatnonzero(np.diff(active) > 1)+1)
    return [{'start0': int(g[0]), 'end0_exclusive': int(g[-1]+1),
             'interval': label(int(g[0]), int(g[-1]+1)),
             'kwh': float(np.asarray(arr)[g].sum())}
            for g in groups if g.size]


def load_case(q):
    file_q = q.split('_')[0]
    r = read_json(f'problem_{file_q}_results.json')
    prefix = 'q'+q
    with np.load(ROOT/'figures'/f'problem_{file_q}_matrices.npz') as z:
        mp = 'p'+q[-1]+'_' if '_' in q else ''
        m = {k[len(mp):]: z[k].copy() for k in z.files if k.startswith(mp)}
    assert r[prefix+'_dates'] == [d.isoformat() for d in DATES]
    assert all(a.shape == (334, 144) for a in m.values())
    p, g, h, e = (m[k] for k in ['price', 'g0', 'g_tilde', 'e'])
    amounts = {'plan_cost': (p*np.minimum(g, h)).sum(1),
               'adjust_cost': (p*(.5*np.maximum(g-h, 0)+1.5*np.maximum(h-g, 0))).sum(1),
               'emergency_cost': (5*p*e).sum(1)}
    amounts['total_cost'] = sum(amounts.values())
    # 与代码三项计费不同写法的恒等式独立核对，防止重复扣费。
    same(amounts['total_cost'], (p*h+.5*p*np.abs(h-g)+5*p*e).sum(1))
    for k, a in amounts.items():
        same(a, r[prefix+'_daily_'+k])
        same(a.sum(), r[prefix+'_'+k+'_yuan'])
    for k, source in [('charge_kwh', 'c'), ('discharge_kwh', 'u'), ('emergency_kwh', 'e')]:
        same(m[source].sum(1), r[prefix+'_daily_'+k])
    s0 = np.array(r[prefix+'_daily_s0'])
    same(s0[1:], m['soc'][:-1, -1])
    same(m['soc'][:, 0], s0+.9*m['c'][:, 0]-m['u'][:, 0]/.9)
    same(m['soc'][:, -1], r[prefix+'_daily_s_end'])
    assert r[prefix+'_spec_dates'] == SPEC
    for k in ['g0', 'g_tilde', 'c', 'u', 'e', 'soc', 'price', 'load_act', 'pv_act']:
        inds = [DATES.index(dt.date.fromisoformat(s)) for s in SPEC]
        same(m[k][inds], r[prefix+'_spec_'+k])
    return r, m, amounts, s0


def raw_sheet(name, sheet):
    w = openpyxl.load_workbook(ROOT/'user_data'/name, read_only=True, data_only=True)
    rows = list(w[sheet].values)
    w.close()
    return rows


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    a1 = raw_sheet('附件1.xlsx', 'Sheet1')
    al = raw_sheet('附件2.xlsx', '小区负载')
    ap = raw_sheet('附件2.xlsx', '光伏发电实际功率')
    a4 = raw_sheet('附件4.xlsx', 'Sheet1')
    raw_load = np.array([x[1:] for x in al[1:]], float)
    raw_pv = np.array([x[1:] for x in ap[1:]], float)
    raw_price = np.array([x[1:] for x in a4[1:]], float)
    for rows in [al, ap, a4]:
        assert [x[0].date() for x in rows[1:]] == [dt.date(2025,1,1)+dt.timedelta(days=i) for i in range(365)]
        for j, value in enumerate(rows[0][1:]):
            if j==143:
                assert value == '0:00+1'
            else:
                assert (value.hour*60+value.minute) == 10*(j+1)
    raw = np.load(ROOT/'figures'/'derived_raw_arrays.npz')
    same(raw_load, raw['a2_load_kw'], 0.)
    same(raw_pv, raw['a2_pv_kw'], 0.)
    net = raw_load-raw_pv
    zero, neg, pos = (int(np.count_nonzero(f(net))) for f in [lambda x:x==0, lambda x:x<0, lambda x:x>0])
    assert zero+neg+pos == 365*144
    report = {'scope': [1, 2, 4, 5, 7], 'no_solver_called': True,
              'time_label_status': 'UNRESOLVED_OFFICIAL_TEMPLATE_RULE',
              'net_load': {'n': net.size, 'negative': neg, 'zero': zero, 'positive': pos,
                           'negative_pct': neg/net.size*100, 'nonnegative_pct': (pos+zero)/net.size*100},
              'workbooks': {}, 'selected_dates': {}}
    mappings, date_rows = [], []
    q1 = read_json('problem_1_results.json')
    same(q1['price'], [x[1] for x in a1[1:]], 0.)
    same(q1['load_kw'], [x[2] for x in a1[1:]], 0.)
    same(q1['pv_kw'], [x[3] for x in a1[1:]], 0.)
    for j,row in enumerate(a1[1:]):
        value=row[0]
        if j==143:
            assert value=='0:00+1'
        else:
            hm=str(value).split(':')
            assert int(hm[0])*60+int(hm[1])==10*(j+1)
    w = openpyxl.load_workbook(ROOT/'result1.xlsx', read_only=True, data_only=True)
    t = openpyxl.load_workbook(ROOT/'user_data'/'result1.xlsx', read_only=True, data_only=True)
    plan = list(w['计划购电量'].values)
    tp = list(t['计划购电量'].values)
    same([row[1] for row in plan[1:]], q1['g_kwh'])
    assert len(plan)==145
    assert [x[0] for x in plan] == [x[0] for x in tp]
    same(np.dot(q1['g_kwh'], q1['price']), q1['q1_plan_cost_yuan'])
    cd = list(w['充放电量'].values)[1:]
    same([x[1:3] for x in cd], np.column_stack([np.array(q1[k]).reshape(6,24).sum(1) for k in ['c_kwh','u_kwh']]))
    same([cd[0][4], cd[1][4]], [6000., q1['soc_kwh'][-1]])
    for j in range(144):
        mappings.append(['result1.xlsx', '计划购电量', str(a1[j+1][0]), label(j), j, f'B{j+2}', plan[j+1][0]])
    report['q1_example'] = [{'cell': f'B{j+2}', 'index0': j, 'visible_label': plan[j+1][0],
                             'physical_interval': label(j), 'kwh': q1['g_kwh'][j]} for j in [71,72]]
    report['workbooks']['result1.xlsx'] = {'days': 1, 'segments': 144, 'max_purchase_error': 0.}
    w.close();t.close()
    for q in ['2','3','4_2','4_3']:
        r, m, amounts, s0 = load_case(q)
        fn = 'result'+q.replace('_','-')+'.xlsx'
        w = openpyxl.load_workbook(ROOT/fn, read_only=True, data_only=True)
        t = openpyxl.load_workbook(ROOT/'user_data'/fn, read_only=True, data_only=True)
        same(m['load_act'], raw_load[31:]/6)
        same(m['pv_act'], raw_pv[31:]/6)
        same(m['price'], raw_price[31:] if q.startswith('4') else np.tile(np.array([x[1] for x in a1[1:]]), (334,1)))
        stats = {'days': 334, 'segments_per_day': 144, 'start': str(DATES[0]), 'end': str(DATES[-1]),
                 'sheets': {}, 'carry_max_error': float(abs(s0[1:]-m['soc'][:-1,-1]).max())}
        for sheet, k in [('计划购电量','g0')]+([('调整购电量','g_tilde')] if q.endswith('3') else []):
            rows = list(w[sheet].values)
            hdr = next(t[sheet].values)
            assert rows[0] == hdr
            assert len(rows)==335 and len(rows[0])==147
            assert [x[0].date() for x in rows[1:]]==DATES
            err = same([x[1:145] for x in rows[1:]], m[k])
            same([x[145] for x in rows[1:]], m[k].sum(1))
            same([x[146] for x in rows[1:]], (m[k]*m['price']).sum(1))
            stats['sheets'][sheet] = {'checked_purchase_cells': 334*144, 'max_error': err,
                                    'daily_quantity_and_price_product_checked': 334}
            for j in range(144):
                col = openpyxl.utils.get_column_letter(j+2)
                mappings.append([fn, sheet, str(al[0][j+1]), label(j), j, f'{col}{{日期行}}', hdr[j+1]])
        for i, d in enumerate(DATES):
            date_rows.append([fn, d.isoformat(), i, i+2, 31+i, 33+i])
        cd = list(w['充放电量'].values)[1:]
        assert len(cd)==334*6
        for i,d in enumerate(DATES):
            rows = cd[6*i:6*i+6]
            assert rows[0][0].date()==d
            assert all(x[0] is None for x in rows[1:])
            for k,row in enumerate(rows):
                assert row[1] == f'{4*k}:00-{4*k+4}:00'
            same([x[2:4] for x in rows], np.column_stack([m[k][i].reshape(6,24).sum(1) for k in ['c','u']]))
            same([rows[0][5],rows[1][5]], [s0[i],m['soc'][i,-1]])
            assert rows[0][4] in [dt.time(0,0), '0:00', '00:00:00'] and rows[1][4]=='24:00'
        em_days = {}
        for row in list(w['紧急购电量'].values)[1:]:
            if row[0] is not None:
                d = row[0].date()
                assert d not in em_days
                em_days[d] = []
            em_days[d].append(row[1:3])
        assert list(em_days)==DATES
        for i,d in enumerate(DATES):
            expected = intervals(m['e'][i]);actual=em_days[d]
            if not expected:
                assert actual==[('无',0)]
            else:
                assert len(actual)==len(expected)
                for (lab,val), ex in zip(actual,expected):
                    # 对存储标签独立解析为分钟，核查首末、节点和跨日的统一区间口径。
                    a,b=lab.split('-')
                    mins=[int(x.split(':')[0])*60+int(x.split(':')[1]) for x in [a,b]]
                    assert mins==[ex['start0']*10, ex['end0_exclusive']*10]
                    same(val,ex['kwh'])
                same(sum(v for _,v in actual),m['e'][i].sum())
        stats['four_hour_blocks_checked']=334*6
        stats['emergency_days_checked']=334
        report['workbooks'][fn]=stats
        if q in ['2','3']:
            days=[]
            for date in SPEC:
                i=DATES.index(dt.date.fromisoformat(date))
                days.append({'date':date, 'row0':i, 'g0':m['g0'][i].tolist(), 'g_tilde':m['g_tilde'][i].tolist(),
                             'delta_g':(m['g_tilde'][i]-m['g0'][i]).tolist(),
                             'plan_kwh':float(m['g0'][i].sum()), 'adjusted_kwh':float(m['g_tilde'][i].sum()),
                             'actual_kwh':float((m['g_tilde'][i]+m['e'][i]).sum()),
                             'emergency_kwh':float(m['e'][i].sum()),
                             'charge_blocks':m['c'][i].reshape(6,24).sum(1).tolist(),
                             'discharge_blocks':m['u'][i].reshape(6,24).sum(1).tolist(),
                             's0':float(s0[i]),'s_end':float(m['soc'][i,-1]),'emergency':intervals(m['e'][i]),
                             **{k:float(a[i]) for k,a in amounts.items()}})
            report['selected_dates']['q'+q]=days
        w.close();t.close()
    q3=read_json('problem_3_results.json'); rows=q3['q3_voi_subsets']
    sens=read_json('sensitivity_results.json')
    # 各节点子集另有同次既有对照记录，按组合键匹配，不依赖显示顺序。
    report['voi']=[]
    for row in rows:
        other=next(r for r in sens['sens_node_subsets'] if r['subset']==row['subset'])
        same(row['total_cost_yuan'],other['total_cost_yuan'])
        same(other['plan_cost_yuan']+other['adjust_cost_yuan']+other['emergency_cost_yuan'],row['total_cost_yuan'])
        report['voi'].append({**row, 'plan_cost_yuan':other['plan_cost_yuan'],
                              'emergency_cost_yuan':other['emergency_cost_yuan'],
                              'net_saving_yuan':rows[0]['total_cost_yuan']-row['total_cost_yuan']})
    report['bound_probes']=sens['sens_bound_probes'][:3]
    for row in report['bound_probes']:
        same(row['objective_perturbed_yuan']-row['objective_base_yuan'],row['objective_delta_yuan'])
        assert row['n_days']==8 and row['delta_bound']==200
    report['boundary_scope']={'start':'2025-01-02','end':'2025-01-09','s0_each_day_kwh':6000,
                              'cost':'sum(price*g0), not settlement cost',
                              'source':'code/sensitivity_analysis.py:439 bound_direction_probes defaults and solve call'}
    manifest=json.loads((ROOT/'_tmp/selected-fixes-backup-20260913/protected_sha256.json').read_text(encoding='utf-8'))
    for rel,digest in manifest.items():
        assert hashlib.sha256((ROOT/rel).read_bytes()).hexdigest()==digest, rel
    report['protected_files_unchanged']=len(manifest)
    (OUT/'verification.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
    for name,headers,rows in [
        ('time_mapping.csv',['工作簿','工作表','原附件右端点时间戳','实际物理区间','数组下标0基','输出单元格','原模板可见标签'],mappings),
        ('date_mapping.csv',['工作簿','日期','留出集数组行0基','输出日期行','全年数组行0基','原附件日期行'],date_rows)]:
        with (OUT/name).open('w',encoding='utf-8-sig',newline='') as f:
            writer=csv.writer(f);writer.writerow(headers);writer.writerows(rows)
    print(json.dumps({'verified':list(report['workbooks']),'net_load':report['net_load'],
                      'protected_files_unchanged':len(manifest),'time_status':report['time_label_status']},ensure_ascii=False))
    return report


if __name__=='__main__':
    main()
