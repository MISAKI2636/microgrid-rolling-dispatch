from pathlib import Path
import html, json, math
import xml.etree.ElementTree as ET
from PIL import ImageFont

# Reuse the project's existing editable vector primitives and line icon family.
CORE = Path(__file__).with_name('figure16-drawing-core.py')
exec(compile(CORE.read_text(encoding='utf-8'), str(CORE), 'exec'))
OUT = Path(__file__).resolve().parent
W, H = 1920, 1080
C.update(blue='#285486', orange='#D77A32', teal='#15958C', ink='#293B4F',
         gray='#84909C', lightgray='#DCE3E9', paleblue='#F0F5FB',
         paleorange='#FCF3EB', paleteal='#EFF8F6')
diagram.set('name', '图16 滚动修正的时序机制')
diagram.set('id', 'rolling-correction-mechanism')
model.set('pageWidth', str(W)); model.set('pageHeight', str(H))

def roman_math(x,y,s,size,color):
    ff='Times New Roman'
    tw=ImageFont.truetype('C:/Windows/Fonts/times.ttf',round(size*8)).getlength(s)/8
    svg.append(f'<text x="{x}" y="{y+size}" font-family="{ff}" font-size="{size}" fill="{color}">{html.escape(s)}</text>')
    value=f'<div style="white-space:nowrap;font-family:{ff};font-size:{size}px;line-height:1.2;">{html.escape(s)}</div>'
    cellshape(x,y+size*.02,tw+4,size*1.2,f'text;html=1;whiteSpace=nowrap;overflow=visible;align=left;verticalAlign=middle;spacing=0;fontColor={color};fontFamily={ff};fontSize={size};strokeColor=none;fillColor=none;',value)
    texts.append(dict(text=s,x=round(x,1),y=y,width=round(tw,1),size=size))

def formula(x, y, tokens, size=25, color=None, align='left', name=None):
    # A token is text, or (base, subscript, superscript). Scripts share x position.
    color = color or C['ink']
    widths = []
    for token in tokens:
        if isinstance(token, str):
            widths.append(width(token, size, mathfont=True))
        else:
            base, sub, sup = token
            widths.append(width(base, size, mathfont=True) + max(
                width(sub, size*.62, mathfont=True) if sub else 0,
                width(sup, size*.62, mathfont=True) if sup else 0) + 1.5)
    tw = sum(widths)
    xx = x-tw/2 if align == 'center' else x-tw if align == 'right' else x
    for i, (token, advance) in enumerate(zip(tokens, widths)):
        nm = f'{name}-{i}' if name else None
        if isinstance(token, str):
            text(xx, y, token, size, color, mathfont=True, name=nm)
        else:
            base, sub, sup = token
            bw = text(xx, y, base, size, color, mathfont=True, name=nm)
            if sub: text(xx+bw+.8, y+size*.55, sub, size*.62, color, mathfont=True)
            if sup == 'act': roman_math(xx+bw+.8, y-size*.21, sup, size*.62, color)
            elif sup: text(xx+bw+.8, y-size*.21, sup, size*.62, color, mathfont=True)
        xx += advance
    return tw

def hatch(x,y,w,h):
    rect(x,y,w,h,'#EFF1F3','none',0)
    for c in range(-int(h), int(w)+int(h), 21):
        pts=[]
        if 0 <= c <= w: pts.append((x+c,y))
        if 0 <= c+h <= w: pts.append((x+c+h,y+h))
        if 0 <= -c <= h: pts.append((x,y-c))
        if 0 <= w-c <= h: pts.append((x+w,y+w-c))
        pts=list(dict.fromkeys(pts))
        if len(pts)==2: line(pts,'#BAC3CC',1.0)

def small_pv(x,y):
    sun(x+60,y+10,9,C['orange'])
    line([(x+5,y+39),(x+39,y+39),(x+48,y+66),(x,y+66),(x+5,y+39)],C['blue'],2.1)
    line([(x+17,y+39),(x+15,y+66)],C['blue'],1.8)
    line([(x+29,y+39),(x+33,y+66)],C['blue'],1.8)
    line([(x+3,y+53),(x+44,y+53)],C['blue'],1.8)
    line([(x+24,y+66),(x+24,y+73),(x+37,y+73),(x+11,y+73)],C['blue'],2.1)
    line([(x+51,y+65),(x+59,y+60),(x+67,y+44),(x+73,y+39),(x+80,y+45),(x+87,y+56)],C['orange'],2.5,rounded=True)

group('white-canvas')
rect(0,0,W,H,C['white'],sw=0)
endgroup()

group('time-boundaries')
xs=[260+387.5*i for i in range(5)]
line([(xs[0],85),(xs[-1],85)],'#C8D4DF',2)
for i,(x,label,seg) in enumerate(zip(xs,['0:00 初始计划','6:00 更新','12:00 更新','18:00 更新','24:00 当日结束'],['第1段','第37段','第73段','第109段',''])):
    col=C['blue'] if i==0 else C['gray'] if i==4 else C['orange']
    text(x,35,label,26,col,True,align='center')
    ellipse(x-7,78,14,14,col,'#FFFFFF',2)
    if seg: text(x,103,seg,20,C['gray'],align='center')
    if 0<i<4: line([(x,138),(x,276)],'#DCE3E9',1,dashed=True)
bars=[]
for i,y in enumerate([145,180,215,250]):
    text(212,y-1,['0:00','6:00','12:00','18:00'][i],21,C['blue'] if i==0 else C['orange'],True,align='right')
    lock=387.5*i
    if i: hatch(260,y,lock,25)
    rect(260+lock,y,1550-lock,25,'#E7F0FA',C['blue'],1.25,name=f'revisable-horizon-{i}')
    if i:
        rect(260,y,lock,25,'none','#BEC8D1',1.1)
        line([(260+lock,y),(260+lock,y+25)],C['orange'],2.2,name=f'locked-boundary-{i}')
    bars.append({'node_hour':i*6,'locked_start':260,'locked_end':260+lock,'revisable_start':260+lock,'end':1810,'y':y})
for x in [xs[-1]]: line([(x,138),(x,277)],C['gray'],1.3)
hatch(260,294,43,17); rect(260,294,43,17,'none','#BAC3CC',1)
text(315,289,'已执行锁定',20,C['ink'])
rect(493,294,43,17,'#E7F0FA',C['blue'],1.1)
text(548,289,'剩余可修正',20,C['blue'])
text(870,289,'已执行部分不可改写',21,C['ink'],True)
text(1810,289,'优化终点固定为当日24:00',21,C['blue'],True,align='right')
text(260,325,'10分钟/段，共144段',20,C['gray'])
formula(1810,322,[('τ','k',''),' = 36(k − 1) + 1,   k = 1, 2, 3, 4'],23,C['gray'],align='right',name='decision-index')
endgroup()

group('information-inputs')
text(58,376,'节点可用信息',29,C['ink'],True)
small_pv(63,433)
text(169,438,'最新光伏预报',24,C['ink'],True)
text(169,477,'节点发布的当日剩余时段预报',18,C['gray'])
history_icon(66,554)
text(169,556,'历史负载与光伏',24,C['ink'],True)
text(169,595,'构建负载预测与光伏融合预测',18,C['gray'])
sensor_icon(57,670)
rect(135,692,21,36,C['white'],C['teal'],2,3)
rect(141,687,9,5,C['teal'],sw=0,r=1)
rect(140,702,11,21,'#B6DCD4',sw=0,r=1)
text(169,674,'已实现量与实测状态',24,C['ink'],True)
text(169,710,'已完成时段负载、光伏',18,C['gray'])
text(169,735,'及实际储电量',18,C['gray'])
line([(59,787),(59,837)],C['teal'],3)
text(77,786,'实测信息仅限此前已完成时段',20,C['ink'])
text(77,817,'未来实际负载与光伏不可作为已知输入',18,C['gray'])
endgroup()

group('rolling-optimization')
rect(600,358,690,465,C['paleblue'],sw=0,r=20,name='optimization-container')
text(630,376,'滚动购电优化',29,C['blue'],True)
rect(633,430,622,68,C['white'],'#DEE7F0',1.2,9,name='midnight-baseline')
document_icon(650,440,C['blue'],.79)
tw=text(704,437,'零时建立全日基准',24,C['blue'],True)
formula(704+tw+10,436,[('g','','0')],27,C['blue'],name='fixed-baseline-g0')
text(704,472,'后续调整的固定参考',18,C['gray'])
text(1237,445,'0:00 形成基准',17,C['blue'],align='right')
text(1237,470,'并开始执行',17,C['blue'],align='right')
line([(657,502),(657,517)],C['blue'],2,arrow=True)

rect(633,519,622,175,C['white'],sw=0,r=9,name='node-prediction-and-actual-state')
refresh_icon(657,546)
text(695,526,'节点更新预测与实际初值',24,C['ink'],True)
text(1237,556,'6:00 / 12:00 / 18:00 更新',16,C['orange'],align='right')
rect(668,578,546,40,C['paleorange'],sw=0,r=6,name='forecast-update-port')
text(684,584,'预测更新',20,C['orange'],True)
text(805,586,'更新剩余时段预测',19,C['ink'])
rect(668,628,546,57,C['paleteal'],sw=0,r=6,name='actual-state-initialization-port')
text(684,634,'状态初始化',20,C['teal'],True)
text(817,634,'承接实际储电量',20,C['ink'])
formula(817,661,['s = ',('S','d,τₖ−1','act'),',   k = 2, 3, 4'],20,C['teal'],name='actual-state-initialization-formula')
line([(657,696),(657,711)],C['blue'],2,arrow=True)

rect(633,713,581,96,C['white'],sw=0,r=9,name='remaining-horizon-linear-program')
document_icon(650,725,C['blue'],.79,chart=True)
tw=text(704,718,'重优化当日剩余购电计划',23,C['blue'],True)
formula(704+tw+8,716,['g̃'],28,C['blue'],name='reoptimized-plan')
text(704,751,'剩余时域线性规划',18,C['gray'])
formula(704,779,[('t','',''),' ≥ ',('τ','k','')],20,C['blue'],name='horizon-boundary')
text(641,780,'仅优化',18,C['blue'])
text(829,780,'执行至下一节点',18,C['blue'])
text(1214,828,'供需平衡 · 储能容量 · 充放电限制',18,C['gray'],align='right')
endgroup()

group('input-connectors')
# Forecast inputs merge only with one another, then enter the forecast update port.
line([(511,480),(560,480),(560,598)],C['orange'],2.2,rounded=True,name='latest-forecast-to-update')
line([(511,598),(560,598)],C['blue'],2.2,name='history-to-update-junction')
ellipse(556.5,594.5,7,7,C['orange'],sw=0)
line([(560,598),(668,598)],C['orange'],2.5,arrow=True,name='forecasts-enter-update')
# Realized observations initialize the actual state, via a separate corridor.
line([(511,713),(582,713),(582,657),(668,657)],C['teal'],2.5,arrow=True,rounded=True,name='measurements-enter-initialization')
endgroup()

group('current-plan-execution-link')
text(1370,509,'按当前购电',20,C['blue'],True,align='center')
text(1370,538,'计划执行',20,C['blue'],True,align='center')
line([(1290,578),(1447,578)],C['blue'],3.2,arrow=True,name='optimized-plan-to-execution')
endgroup()

group('microgrid-execution')
text(1460,376,'微网实际执行',29,C['teal'],True)
pv_icon(1506,443)
text(1558,524,'光伏',22,C['teal'],align='center')
grid_icon(1786,431)
text(1823,524,'外部电网',22,C['blue'],align='center')
ellipse(1642,553,76,76,C['white'],C['teal'],2.6,name='microgrid-node')
text(1680,576,'微网',23,C['teal'],True,align='center')
battery_icon(1510,684)
text(1550,740,'储能',22,C['teal'],align='center')
house_icon(1777,678)
text(1819,756,'居民负载',22,C['teal'],align='center')
line([(1558,554),(1558,591),(1641,591)],C['teal'],2.6,arrow=True,rounded=True,name='photovoltaic-to-microgrid')
line([(1823,554),(1823,591),(1719,591)],C['blue'],2.6,arrow=True,rounded=True,name='external-grid-to-microgrid')
line([(1592,707),(1614,707),(1614,649),(1653,622)],C['teal'],2.6,arrow=True,start=True,rounded=True,name='storage-microgrid-bidirectional')
line([(1707,619),(1743,642),(1743,715),(1774,715)],C['teal'],2.6,arrow=True,rounded=True,name='microgrid-to-residential-load')
text(1700,799,'执行至下一节点',23,C['teal'],True,align='center')
text(1700,834,'储能响应后，剩余缺口由紧急购电补足',18,C['gray'],align='center')
endgroup()

group('actual-storage-feedback')
ellipse(1506.5,704.5,7,7,C['teal'],sw=0)
line([(1510,708),(1420,708),(1420,855),(1240,855),(1240,657),(1214,657)],C['teal'],3,arrow=True,rounded=True,name='actual-storage-to-next-node-initialization')
text(1330,865,'实际储电量 → 下一节点初值',19,C['teal'],True,align='center')
endgroup()

group('cost-attribution')
line([(58,905),(1862,905)],C['lightgray'],1.4)
for xx,label,kind,col in [(88,'零时基准费用','base',C['blue']),(543,'上调支付','up',C['orange']),(999,'下调退还','down',C['orange']),(1456,'实际紧急购电','emergency',C['teal'])]:
    fee_icon(xx,947,kind,col)
    text(xx+65,921,label,24,col,True)
formula(153,955,[('π','t',''),('g','t','0')],31,C['blue'],name='baseline-cost')
formula(608,955,['1.5',('π','t',''),('a','t','')],31,C['orange'],name='upward-adjustment-payment')
formula(1064,955,['0.5',('π','t',''),('b','t','')],31,C['orange'],name='downward-adjustment-refund')
formula(1521,955,['5',('π','t',''),('e','t','act')],31,C['teal'],name='actual-emergency-purchase-cost')
for xx,op in [(464,'＋'),(920,'−'),(1378,'＋')]: text(xx,946,op,31,C['gray'],align='center')
formula(960,990,[('g̃','t',''),' = ',('g','t','0'),' + ',('a','t',''),' − ',('b','t','')],25,C['ink'],align='center',name='final-plan-relative-to-fixed-baseline')
rich(960,1023,[('a','math'),('t','sub'),('、','cn'),('b','math'),('t','sub'),('为相对零时基准的最终上下调量；按各时段最终执行计划与实际紧急购电结算。','cn')],18,C['gray'],align='center',name='settlement-note')
text(960,1050,'图16 滚动修正的时序机制',23,C['ink'],True,align='center',name='figure-caption')
endgroup()

defs=[]
for color in [C['blue'],C['orange'],C['teal'],C['gray']]:
    key=color.strip('#')
    defs.append(f'<marker id="arrow-{key}" viewBox="0 0 12 10" refX="10.5" refY="5" markerWidth="10" markerHeight="8" markerUnits="userSpaceOnUse" orient="auto"><path d="M 0 0 L 11 5 L 0 10 Z" fill="{color}"/></marker>')
    defs.append(f'<marker id="start-{key}" viewBox="0 0 12 10" refX="1" refY="5" markerWidth="10" markerHeight="8" markerUnits="userSpaceOnUse" orient="auto"><path d="M 11 0 L 0 5 L 11 10 Z" fill="{color}"/></marker>')
stem='rolling-correction-mechanism-paper-16x9'
ET.indent(mx)
ET.ElementTree(mx).write(OUT/(stem+'.drawio'),encoding='utf-8',xml_declaration=True)
embedded=html.escape(ET.tostring(mx,encoding='unicode'),quote=True)
head=f'<svg xmlns="http://www.w3.org/2000/svg" width="3840" height="2160" viewBox="0 0 1920 1080" content="{embedded}" role="img" aria-labelledby="figure-title figure-desc"><title id="figure-title">图16 滚动修正的时序机制</title><desc id="figure-desc">四个决策节点的历史锁定与剩余可修正时域，最新预测和实际储电量进入模型，微网执行后的实际储电量反馈到下一节点。费用以固定零时基准及最终调整量和实际紧急购电结算。</desc><defs>{"".join(defs)}</defs>'
(OUT/(stem+'.svg')).write_text(head+'\n'+'\n'.join(svg)+'\n</svg>',encoding='utf-8')
(OUT/'figure16-layout-check.json').write_text(json.dumps({'canvas':[3840,2160],'timeline':bars,'texts':texts,'native_elements':len(ids),'renderer':'native SVG and draw.io XML; raster exported with sharp','generation_reference':'rolling-correction-mechanism-reference.png'},ensure_ascii=False,indent=2),encoding='utf-8')
assert all(b['end']==1810 for b in bars)
assert [b['locked_end'] for b in bars]==xs[:4]
assert all(t['x']>=0 and t['x']+t['width']<=W and t['y']>=0 and t['y']+t['size']<=H+2 for t in texts), [t for t in texts if t['x']<0 or t['x']+t['width']>W or t['y']+t['size']>H+2]
assert len(ids)==len(set(ids))
print(json.dumps({'canvas':[W,H],'native_elements':len(ids),'text_runs':len(texts),'output_stem':stem},ensure_ascii=False))
