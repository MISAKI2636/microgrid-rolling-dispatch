from pathlib import Path
import copy
import html
import json
import math
import xml.etree.ElementTree as ET
from PIL import ImageFont

OUT = Path(__file__).resolve().parent
BASE = OUT.parent
CORE = BASE / '图16' / 'figure16-drawing-core.py'


class Figure:
    def __init__(self, w, h, name, stem, font='Microsoft YaHei'):
        self.ns = {'__file__': str(OUT / 'editable-primitives.py')}
        exec(compile(CORE.read_text(encoding='utf-8'), str(CORE), 'exec'), self.ns)
        self.w, self.h, self.name, self.stem = w, h, name, stem
        self.ns.update(W=w, H=h, FONT=font, MATH='Cambria')
        self.ns['diagram'].attrib.update(id=stem, name=name)
        self.ns['model'].attrib.update(pageWidth=str(w), pageHeight=str(h), dx=str(w), dy=str(h), adaptiveColors='none')
        self.colors = set()
        self.formulas = []

    def __getattr__(self, key):
        return self.ns[key]

    def line(self, points, color, sw=1.5, arrow=False, **kwargs):
        self.colors.add(color)
        self.ns['line'](points, color, sw, arrow=arrow, **kwargs)

    def label(self, x, y, value, size=19, color='#111111', bold=False, align='left', name=None):
        return self.ns['text'](x, y, value, size, color, bold, align, name=name)

    def math(self, x, y, tokens, size=23, color='#111111', align='left', name=None):
        # Each equation is one editable rich-text cell; the SVG contains real text.
        # Tokens: string (upright), (base, sub, sup), or {'frac': (numerator, denominator)}.
        def measure(s, z, italic=False):
            fp = 'cambriai.ttf' if italic else 'cambria.ttc'
            return ImageFont.truetype('C:/Windows/Fonts/' + fp, round(z * 8)).getlength(s) / 8

        def tw(t, z):
            if isinstance(t, str):
                return measure(t, z)
            if isinstance(t, dict):
                a, b = t['frac']
                return max(sum(tw(v, z*.83) for v in a), sum(tw(v, z*.83) for v in b)) + 5
            base, sub, sup = t
            return measure(base, z, True) + max(measure(sub, z*.62), measure(sup, z*.62)) + (1 if sub or sup else 0)

        total = sum(tw(t, size) for t in tokens)
        left = x - total/2 if align == 'center' else x-total if align == 'right' else x
        svg, values = [], []
        baseline = y + size

        def draw(t, xx, yy, z):
            if isinstance(t, str):
                svg.append(f'<text x="{xx}" y="{yy}" font-family="Cambria" font-size="{z}" fill="{color}">{html.escape(t)}</text>')
                return html.escape(t)
            if isinstance(t, dict):
                num, den = t['frac']
                ww = tw(t, z)
                for arr, by in [(num, yy-z*.42), (den, yy+z*.54)]:
                    nx = xx+(ww-sum(tw(v,z*.83) for v in arr))/2
                    for v in arr:
                        draw(v, nx, by, z*.83)
                        nx += tw(v,z*.83)
                svg.append(f'<path d="M {xx} {yy-z*.22} H {xx+ww}" stroke="{color}" stroke-width="1"/>')
                def plain(arr):
                    out=[]
                    for v in arr:
                        if isinstance(v,str): out.append(html.escape(v))
                        else:
                            b,s,u=v
                            out.append(f'<i>{html.escape(b)}</i>' + (f'<sub>{html.escape(s)}</sub>' if s else '') + (f'<sup>{html.escape(u)}</sup>' if u else ''))
                    return ''.join(out)
                return f'<span style="display:inline-block;vertical-align:middle;text-align:center;font-size:83%;line-height:1.08;margin:0 2px"><span style="display:block;border-bottom:1px solid {color};padding:0 2px">{plain(num)}</span><span style="display:block;padding:0 2px">{plain(den)}</span></span>'
            base, sub, sup = t
            bw = measure(base,z,True)
            svg.append(f'<text x="{xx}" y="{yy}" font-family="Cambria" font-size="{z}" font-style="italic" fill="{color}">{html.escape(base)}</text>')
            if sub:
                svg.append(f'<text x="{xx+bw+.5}" y="{yy+z*.24}" font-family="Cambria" font-size="{z*.62}" fill="{color}">{html.escape(sub)}</text>')
            if sup:
                svg.append(f'<text x="{xx+bw+.5}" y="{yy-z*.46}" font-family="Cambria" font-size="{z*.62}" fill="{color}">{html.escape(sup)}</text>')
            shtml=''
            if sub and sup:
                ww=max(measure(sub,z*.62),measure(sup,z*.62))+1
                shtml=f'<span style="display:inline-block;position:relative;width:{ww}px;height:1em;font-size:62%;vertical-align:baseline"><span style="position:absolute;top:-0.45em;left:0">{html.escape(sup)}</span><span style="position:absolute;top:0.64em;left:0">{html.escape(sub)}</span></span>'
            elif sub: shtml=f'<sub style="font-size:62%">{html.escape(sub)}</sub>'
            elif sup: shtml=f'<sup style="font-size:62%">{html.escape(sup)}</sup>'
            return f'<i>{html.escape(base)}</i>'+shtml

        xx=left
        for token in tokens:
            values.append(draw(token,xx,baseline,size))
            xx+=tw(token,size)
        self.ns['svg'].extend(svg)
        val=f'<div style="white-space:nowrap;font-family:Cambria;font-size:{size}px;line-height:1.2">'+''.join(values)+'</div>'
        self.cellshape(left,y,total+10,size*1.6,f'text;html=1;whiteSpace=nowrap;overflow=visible;align=left;verticalAlign=middle;spacing=0;fontColor={color};fontFamily=Cambria;fontSize={size};strokeColor=none;fillColor=none;',val,name)
        self.formulas.append({'tokens':str(tokens),'x':left,'y':y,'width':total,'size':size})
        return total

    def hatch(self, x, y, w, h, color='#8794A0', fill='#F8F8F8'):
        self.rect(x,y,w,h,fill,'none',0)
        # Editable diagonal segments clipped analytically to the rectangle.
        for c in range(0, math.ceil(w+h)+1, 15):
            pts=[]
            if 0<=c<=w: pts.append((x+c,y))
            if 0<=c-h<=w: pts.append((x+c-h,y+h))
            if 0<=c<=h: pts.append((x,y+c))
            if 0<=c-w<=h: pts.append((x+w,y+c-w))
            pts=list(dict.fromkeys(pts))
            if len(pts)==2: self.line(pts,color,.85)

    def link(self, name, source=None, target=None):
        # Bind the freely routed connector to native node groups for subsequent editing.
        root=self.ns['root']
        cells={c.get('id'):c for c in root.findall('mxCell')}
        edge=cells[name]
        geom=edge.find('mxGeometry')
        style=edge.get('style')
        for kind,node,point_kind,anchor in [('source',source,'sourcePoint','exit'),('target',target,'targetPoint','entry')]:
            if node is None: continue
            ng=cells[node].find('mxGeometry')
            px=geom.find(f"mxPoint[@as='{point_kind}']")
            nx,ny,nw,nh=[float(ng.get(k,'0')) for k in ['x','y','width','height']]
            x,y=float(px.get('x')),float(px.get('y'))
            edge.set(kind,node)
            style+=f'{anchor}X={(x-nx)/nw if nw else 0.5};{anchor}Y={(y-ny)/nh if nh else 0.5};{anchor}Dx=0;{anchor}Dy=0;{anchor}Perimeter=0;'
        edge.set('style',style)

    def save(self):
        # Gather colors from core-drawn icons as well as the wrapper's lines.
        import re
        colors=set(re.findall(r'(?:arrow|start)-([0-9A-Fa-f]{6})', '\n'.join(self.svg)))
        defs=[]
        for key in colors:
            defs.append(f'<marker id="arrow-{key}" viewBox="0 0 12 10" refX="10.5" refY="5" markerWidth="10" markerHeight="8" markerUnits="userSpaceOnUse" orient="auto"><path d="M 0 0 L 11 5 L 0 10 Z" fill="#{key}"/></marker>')
            defs.append(f'<marker id="start-{key}" viewBox="0 0 12 10" refX="1" refY="5" markerWidth="10" markerHeight="8" markerUnits="userSpaceOnUse" orient="auto"><path d="M 11 0 L 0 5 L 11 10 Z" fill="#{key}"/></marker>')
        ET.indent(self.mx)
        xml=ET.tostring(self.mx,encoding='unicode')
        (OUT/(self.stem+'.drawio')).write_text('<?xml version="1.0" encoding="UTF-8"?>\n'+xml,encoding='utf-8')
        header=f'<svg xmlns="http://www.w3.org/2000/svg" width="{self.w*2}" height="{self.h*2}" viewBox="0 0 {self.w} {self.h}" content="{html.escape(xml,quote=True)}"><title>{html.escape(self.name)}</title><defs>'+''.join(defs)+'</defs>'
        (OUT/(self.stem+'.svg')).write_text(header+'\n'+'\n'.join(self.svg)+'\n</svg>',encoding='utf-8')
        cells=list(self.root.findall('mxCell'))
        assert len({c.get('id') for c in cells})==len(cells)
        assert not any('image=' in c.get('style','') for c in cells)
        assert not any('<image ' in s for s in self.svg)
        assert all(c.find('mxGeometry') is not None for c in cells if c.get('edge')=='1')
        assert self.ns['current_parent']=='1'
        return {'file':self.stem+'.drawio','page':[self.w,self.h],'cells':len(cells),'editable_text_objects':sum(bool(c.get('value')) for c in cells),'groups':sum(c.get('style')=='group;' for c in cells),'edges':sum(c.get('edge')=='1' for c in cells),'raster_images':0}


def first():
    d=Figure(1024,1024,'图2 模型体系架构（按原图重绘）','figure-2-editable')
    teal,blue,orange,gray='#087D70','#142E80','#C7560A','#666666'
    d.ns['C'].update(teal=teal,blue=blue,orange=orange,gray=gray)
    d.rect(0,0,1024,1024,'#FFFFFF','none',0)

    # Left: each input card is a movable native group, with separate editable labels.
    d.group('attachment-1')
    d.rect(35,16,229,111,'#FAFDFC',teal,1.5,6)
    d.label(46,22,'1. 附件1：典型日数据',18.5,teal,True)
    d.label(47,47,'2. 负载',18)
    d.math(112,45,[('L','t',''),'、'],20)
    d.label(47,71,'3. 电网',18)
    d.math(112,69,[('P','t',''),'、'],20)
    d.label(47,95,'4. 电价',18)
    d.math(112,93,[('π','t','')],20)
    d.endgroup()
    d.group('attachment-2')
    d.rect(35,147,229,89,'#FAFDFC',teal,1.5,6)
    d.label(46,153,'1. 附件2：全年实测数据',17.8,teal,True)
    d.label(47,180,'2. 365 天 × 144 段，',18)
    d.label(47,205,'3. 负载与电网',18)
    d.endgroup()
    d.group('attachment-3')
    d.rect(35,256,229,90,'#FAFDFC',teal,1.5,6)
    d.label(46,262,'1. 附件3：电网预报',18.5,teal,True)
    d.label(46,291,'2. 0:00、6:00、12:00、18:00',14.3)
    d.label(47,315,'3. 未来 24 小时预报',18)
    d.endgroup()
    d.group('attachment-4')
    d.rect(35,368,229,87,'#FAFDFC',teal,1.5,6)
    d.label(46,374,'1. 附件4：波动电价',18.5,teal,True)
    d.label(47,400,'2. 365 天 × 144 段',18)
    d.label(47,425,'3. 逐日逐段电价',18)
    d.endgroup()
    d.group('storage-parameters')
    d.rect(35,474,229,68,'#FAFAFA',gray,1.3,5)
    d.label(149.5,481,'储能参数与模型口径',18.5,'#111111',True,'center')
    d.math(149.5,510,[('η','',''),', ',('S','min',''),', ',('S','max',''),', ',('S','0',''),', ',('Ē','',''),', ',('ρ','',''),', ',('λ','','')],18.2,align='center')
    d.endgroup()

    d.group('time-and-forecast-preparation')
    d.rect(12,582,418,143,'#FAFDFC',teal,1.5,6)
    d.label(221,591,'时间离散与预测构造',19,teal,True,'center')
    for x,w,a,b in [(18,84,'10 分钟离散','144 段/日'),(124,92,'历史信息筛选','同型最近日'),(235,85,'节点预报融合','官方预报'),(337,87,'状态与价格对齐','节点实测')]:
        d.rect(x,629,w,78,'#FFFFFF',teal,1.3,6)
        fs=min(13.2,(w-8)/d.width(a,1,True))
        d.label(x+w/2,640,a,fs,'#111111',True,'center')
        d.label(x+w/2,676,b,17,'#111111',True,'center')
    for x0,x1 in [(102,122),(216,233),(320,335)]: d.line([(x0,661),(x1,661)],teal,1.4,True)
    d.endgroup()

    d.group('shared-mathematical-model')
    d.rect(431,217,244,358,'#FCFCFF',blue,1.8,8)
    d.label(553,226,'共享数学模型',20,blue,True,'center')
    d.math(462,260,[('g','t',''),' + ',('P','t',''),' + ',('u','t',''),' − ',('c','t',''),' ≥ ',('L','t','')],21.5)
    d.math(462,299,[('S','t',''),' = ',('S','t−1',''),' + ',('η','',''),('c','t',''),' − ',{'frac':([('u','t','')],[('η','','')])}],21.5)
    d.math(462,338,[('S','min',''),' ≤ ',('S','t',''),' ≤ ',('S','max','')],21.5)
    d.math(462,371,['0 ≤ ',('c','t',''),', ',('u','t',''),' ≤ ',('Ē','','')],21.5)
    d.math(462,403,[('g','t',''),', ',('c','t',''),', ',('u','t',''),' ≥ 0'],21.5)
    d.rect(448,447,216,49,'#FFFFFF',blue,1.5,6)
    d.math(556,458,['min ',('∑','t',''),('π','t',''),('g','t',''),' − ',('λ','',''),('S','T',''),' + ',('ε','',''),('∑','',''),'(',('c','t',''),' + ',('u','t',''),')'],17,align='center',name='objective-function')
    d.label(553,515,'前缀和减少状态变量',18.5,'#111111',True,'center')
    d.label(553,543,'约束 → 求解',18.5,'#111111',True,'center')
    d.endgroup()

    d.group('question-1')
    d.rect(793,47,209,108,'#FFFCF7',orange,1.4,7)
    d.label(897.5,55,'问题一：确定性基准',18.5,orange,True,'center')
    d.math(836,90,[('S','T',''),' = ',('S','0','')],23)
    d.math(836,122,[('g','t',''),',  ',('c','t',''),',  ',('u','t',''),',  ',('S','t','')],22)
    d.endgroup()
    d.group('question-2')
    d.rect(793,206,209,110,'#FFFCF7',orange,1.4,7)
    d.label(897.5,214,'问题二：逐日计划',18.5,orange,True,'center')
    d.label(834,250,'双侧备用裕度',18.5,'#111111',True)
    d.math(957,249,[('ρ','','')],22)
    d.label(897.5,279,'全年逐日计划',19,'#111111',True,'center')
    d.endgroup()
    d.group('question-3')
    d.rect(793,361,209,177,'#FFFCF7',orange,1.4,7)
    d.label(897.5,369,'问题三：滚动修正',18.5,orange,True,'center')
    d.label(835,411,'0:00 建立',18.5,'#111111',True)
    d.math(923,407,[('g','','0')],23)
    d.math(835,442,[('g̃','',''),',  ',('e','','ct')],23)
    d.label(897.5,500,'已执行时段锁定',19,'#111111',True,'center')
    d.endgroup()
    d.group('question-4')
    d.rect(793,587,209,113,'#FFFCF7',orange,1.4,7)
    d.label(897.5,595,'问题四：电价情景',18.5,orange,True,'center')
    d.label(897.5,638,'替换固定电价',19,'#111111',True,'center')
    d.label(897.5,667,'成本和轨迹',19,'#111111',True,'center')
    d.endgroup()

    routes=[('input-typical-day',[(264,71),(375,71),(375,290),(429,290)],teal,False,'attachment-1','shared-mathematical-model'),
            ('input-annual-data',[(264,192),(352,192),(352,361),(429,361)],teal,False,'attachment-2','shared-mathematical-model'),
            ('input-grid-forecast',[(267,302),(354,302),(354,305),(429,305)],teal,True,'attachment-3','shared-mathematical-model'),
            ('input-price',[(267,409),(429,409)],teal,True,'attachment-4','shared-mathematical-model'),
            ('preparation-to-model',[(380,629),(380,482),(429,482)],teal,False,'time-and-forecast-preparation','shared-mathematical-model'),
            ('model-to-q1',[(675,388),(722,388),(722,101),(791,101)],orange,False,'shared-mathematical-model','question-1'),
            ('model-to-q2',[(722,280),(791,280)],orange,False,None,'question-2'),
            ('q1-to-q2-extension',[(722,249),(791,249)],gray,True,None,'question-2'),
            ('model-to-q3',[(675,415),(743,415),(743,511),(791,511)],gray,True,'shared-mathematical-model','question-3'),
            ('model-to-q4',[(675,442),(722,442),(722,639),(791,639)],orange,False,'shared-mathematical-model','question-4')]
    for nm,pts,col,dashed,s,t in routes:
        d.line(pts,col,1.5,True,dashed=dashed,rounded=True,name=nm)
        d.link(nm,s,t)
    for yy in [302,409]: d.ellipse(264,yy-2.5,5,5,teal,'none',0)

    # Bottom execution and validation chain.
    items=[(43,115,'优化决策','optimized-decision'),(215,143,'实际逐段执行','actual-execution'),(416,131,'现金费用结算','cash-cost'),(604,160,'可行性与一致性校验','feasibility-check'),(826,157,'购电与充放电计划','purchase-storage-plan')]
    for x,w,s,key in items:
        d.group(key)
        d.rect(x,809,w,37,'#FAFAFA',gray,1.2,5)
        d.label(x+w/2,817,s,16.5,'#111111',True,'center')
        d.endgroup()
    for i in range(4):
        x,w,_,key=items[i]; xx,_,_,target=items[i+1]
        nm=f'execution-flow-{i}'
        d.line([(x+w+5,827),(xx-5,827)],gray,1.3,True,name=nm)
        d.link(nm,key,target)
    for x,a,b in [(286,'实际负载与电网','电池优先响应'),(482,'计划购电费','5π 紧急购电费'),(684,'供需平衡','储电量上下界'),(905,'储电量轨迹','成本与紧急购电统计')]:
        d.line([(x,849),(x,873)],gray,1.1,True)
        d.label(x,880,a,18,'#111111',True,'center')
        d.line([(x,906),(x,921)],gray,1.1,True)
        d.label(x,927,b,17.5,'#111111',True,'center')
    return d


def second():
    d=Figure(1672,941,'图16 滚动修正的时序机制（按原图重绘）','figure-16-editable')
    blue,orange,teal,gray='#17558F','#F36C06','#008F94','#667C95'
    pale_blue,pale_teal='#F1F7FE','#F1FAF7'
    d.ns['C'].update(blue=blue,orange=orange,teal=teal,gray=gray,white='#FFFFFF')
    d.rect(0,0,1672,941,'#FFFFFF','none',0)
    d.group('daily-timeline')
    xs=[205,517,836,1156,1468]
    d.line([(205,51),(1468,51)],'#7890A7',1.5)
    for i,(x,lab,seg) in enumerate(zip(xs,['0:00 初始计划','6:00 更新','12:00 更新','18:00 更新','24:00 当日结束'],['第 1 段','第 37 段','第 73 段','第 109 段',''])):
        col=blue if i==0 else gray if i==4 else orange
        d.label(x,10,lab,20,col,True,'center')
        d.ellipse(x-7,44,14,14,col,col,1)
        if seg: d.label(x,67,seg,17,gray,False,'center')
    d.ellipse(1462,69,19,19,'none',gray,1.5)
    d.line([(1471.5,72),(1471.5,78.5),(1476.5,82)],gray,1.5)
    d.label(1493,68,'10 分钟 / 段，共 144 段',15.5,gray)
    d.endgroup()

    for i,y in enumerate([106,150,193,237]):
        d.group(f'rolling-horizon-{i}')
        d.label(110,y-4,['0:00 节点','6:00 节点','12:00 节点','18:00 节点'][i],17,blue,True,'center')
        d.label(110,y+17,f'(起于第 {[1,37,73,109][i]} 段)',16.5,gray,False,'center')
        lock=xs[i]-205
        if lock: d.hatch(205,y,lock,33)
        d.rect(xs[i],y,1468-xs[i],33,'#D8ECFC','#4299E9',1.2)
        if lock: d.rect(205,y,lock,33,'none','#6A7D8C',1)
        d.endgroup()
    for x in xs[1:-1]: d.line([(x,106),(x,270)],gray,1,dashed=True)
    d.group('timeline-legend')
    d.hatch(205,290,56,23)
    d.rect(205,290,56,23,'none',gray,1)
    d.label(275,292,'已执行锁定（已执行部分不可改写）',17,gray)
    d.rect(574,290,57,23,'#D8ECFC','#4299E9',1.2)
    d.label(646,292,'剩余可修正',17,gray)
    d.label(904,292,'优化终点固定为当日 24:00',17,gray)
    d.math(1205,288,[('τ','k',''),' = 36(',('k','',''),' − 1) + 1,   ',('k','',''),' = 1, 2, 3, 4'],19,gray)
    d.endgroup()

    d.group('information-panel-background')
    d.rect(25,338,486,411,pale_blue,'none',0,15)
    d.label(45,347,'节点可用信息',26,blue,True)
    d.endgroup()
    for name,y in [('latest-forecast-input',396),('history-input',489),('actual-state-input',583)]:
        d.group(name)
        d.rect(45,y,362,81,'#FFFFFF','none',0,11)
        d.endgroup()

    d.group('forecast-icon')
    d.sun(97,416,9,orange)
    d.line([(68,443),(97,443),(104,462),(62,462),(68,443)],blue,2)
    for x1,x2 in [(77,74),(87,91)]: d.line([(x1,443),(x2,462)],blue,1.7)
    d.line([(65,452),(100,452)],blue,1.7)
    d.line([(83,462),(83,468),(96,468),(70,468)],blue,2)
    d.line([(105,450),(112,436),(121,440),(129,451),(137,456)],orange,2.2,rounded=True)
    d.endgroup()
    d.label(153,412,'最新光伏预报',20,blue,True)
    d.label(153,442,'节点发布的当日剩余时段预报',16,gray)

    d.group('history-icon')
    d.line([(65,503),(65,553),(133,553)],blue,2)
    d.line([(70,539),(83,517),(95,529),(112,512),(122,525),(132,518)],blue,2.3)
    d.line([(70,545),(83,534),(95,545),(108,530),(119,540),(132,537)],orange,2.3)
    d.endgroup()
    d.label(153,506,'历史负载与光伏',20,blue,True)
    d.label(153,536,'构建负载预测与光伏融合预测',16,gray)

    d.group('observations-icon')
    d.rect(55,603,41,43,'#FFFFFF',teal,2.2,4)
    d.rect(64,598,22,8,'#FFFFFF',teal,2,2)
    d.line([(61,625),(68,625),(73,617),(80,633),(84,623),(90,623)],teal,2)
    d.rect(111,613,26,38,'#FFFFFF',teal,2.2,3)
    d.rect(118,609,12,4,teal,'none',0)
    d.rect(116,620,16,26,'#A3DAD2','none',0,2)
    d.endgroup()
    d.label(153,600,'已实现量与实测状态',20,blue,True)
    d.label(153,630,'已完成时段负载、光伏及实际储电量',14.6,gray)
    d.group('completed-observations-only')
    d.rect(45,677,450,61,'none','#B6C5D5',1.2,8)
    # Make the constraint box dashed, matching the supplied figure.
    d.root.findall('mxCell')[-1].set('style',d.root.findall('mxCell')[-1].get('style')+'dashed=1;dashPattern=5 4;')
    d.svg[-1]=d.svg[-1].replace('/>',' stroke-dasharray="6 5"/>')
    d.ellipse(64,695,23,23,'#FFFFFF',gray,1.7)
    d.label(75.5,692,'i',19,gray,True,'center')
    d.label(108,686,'实测信息仅限此前已完成时段',16.5,gray)
    d.label(108,709,'未来实际负载与光伏不可作为已知输入',16,gray)
    d.endgroup()

    d.group('optimization-panel-background')
    d.rect(544,338,611,411,pale_blue,'none',0,15)
    d.label(569,347,'滚动购电优化',26,blue,True)
    d.endgroup()
    for name,x,y,w,h in [('midnight-baseline-card',633,384,499,82),('update-card',633,479,499,106),('remaining-plan-card',633,598,399,140)]:
        d.group(name)
        d.rect(x,y,w,h,'#FFFFFF','none',0,13)
        d.endgroup()
    for cy,n,col in [(420,'1','#2F78AD'),(514,'2','#FB8833'),(637,'3','#2F78AD')]:
        d.ellipse(574,cy-21,42,42,col,'#FFFFFF',1.5)
        d.label(595,cy-14,n,21,'#FFFFFF',True,'center')
    d.group('midnight-document-icon')
    d.document_icon(639,397,blue,.77)
    d.endgroup()
    d.label(696,398,'零时建立全日基准',20,blue,True)
    d.math(871,394,[('g','','0')],25,blue)
    d.label(696,426,'后续调整的固定参考',16,gray)
    d.rect(960,394,164,59,'#EDF5FE','none',0,10)
    d.label(979,402,'0:00 形成基准',16,blue)
    d.label(979,426,'并开始执行',16,blue)
    d.line([(656,447),(656,477)],blue,2,True)

    d.group('node-update-icon')
    for a0,a1 in [(35,180),(215,360)]:
        pts=[(657+17*math.cos(math.radians(a)),510+17*math.sin(math.radians(a))) for a in range(a0,a1+1,5)]
        d.line(pts,orange,2.2,True)
    d.endgroup()
    d.label(696,488,'节点更新预测与实际初值',20,blue,True)
    d.rect(686,519,131,51,'#FDF2EC','none',0,8)
    d.label(697,524,'预测更新：',15.5,orange,True)
    d.label(697,547,'更新剩余时段预测',13.3,blue)
    d.rect(828,519,121,51,'#EAF8F5','none',0,8)
    d.label(839,524,'状态初始化：',14.7,teal,True)
    d.label(839,547,'承接实际储电量',13.3,teal)
    d.rect(960,489,165,59,'#EDF5FE','none',0,10)
    d.label(974,497,'6:00 / 12:00 / 18:00',15.1,blue)
    d.label(974,521,'进行更新',16,blue)
    d.math(963,553,[('s','',''),' = ',('S','d,τₖ−1','act'),',  ',('k','',''),' = 2, 3, 4'],17,blue)
    d.line([(656,538),(656,596)],blue,2,True)

    d.group('plan-document-icon')
    d.document_icon(639,611,blue,.77,chart=True)
    d.endgroup()
    d.label(696,607,'重优化当日剩余购电计划',20,blue,True)
    d.math(932,604,[('g̃','','')],25,blue)
    d.label(696,635,'剩余时域线性规划',16,gray)
    d.rect(650,663,182,29,'#FFFFFF','#DDE9F6',1,7)
    d.label(697,669,'仅优化',15,blue)
    d.math(747,666,[('t','',''),' ≥ ',('τ','k','')],17,blue)
    d.rect(837,663,182,29,'#FFFFFF','#DDE9F6',1,7)
    d.label(928,667,'执行至下一节点',16,blue,True,'center')
    d.rect(650,698,369,29,'#EDF5FE','none',0,7)
    d.label(834.5,703,'供需平衡 · 储能容量 · 充放电限制',15.5,blue,False,'center')

    for nm,y,label,col in [('latest-forecast-to-optimization',442,'预测更新',orange),('history-to-optimization',534,'预测更新',blue),('observations-to-initial-state',629,'状态初始化',teal)]:
        d.line([(409,y),(543,y)],col,2,True,name=nm)
        d.label(458,y-29,label,17,col,True,'center')
    d.label(1199,487,'按当前购电',17,blue,True,'center')
    d.label(1199,511,'计划执行',17,blue,True,'center')
    d.line([(1155,545),(1250,545)],blue,2.5,True,name='current-purchase-plan-to-microgrid')

    d.group('execution-panel-background')
    d.rect(1252,338,400,411,pale_teal,'none',0,15)
    d.label(1271,347,'微网实际执行',26,teal,True)
    d.endgroup()
    d.group('photovoltaic-generator')
    d.sun(1384,407,9,orange)
    d.line([(1330,424),(1382,424),(1393,456),(1321,456),(1330,424)],teal,2.2)
    for a,b in [(1347,1343),(1365,1369)]: d.line([(a,424),(b,456)],teal,1.8)
    d.line([(1326,440),(1388,440)],teal,1.8)
    d.line([(1356,456),(1356,462)],teal,1.6)
    d.label(1339,465,'光伏',20,teal,False,'center')
    d.endgroup()
    d.group('external-power-grid')
    # Scale the editable tower primitive to fit the supplied diagram.
    ns=d.ns; base_line=ns['line']
    def scaled_line(points,color,sw=2.6,**kw):
        base_line([(1535+(x-1535)*.76,402+(y-402)*.72) for x,y in points],color,sw*.82,**kw)
    ns['line']=scaled_line
    d.grid_icon(1535,402)
    ns['line']=base_line
    d.label(1561,465,'外部电网',20,blue,False,'center')
    d.endgroup()
    d.group('microgrid-hub')
    d.ellipse(1413,485,73,73,'#FFFFFF',teal,2.3)
    d.label(1449.5,507,'微网',23,teal,True,'center')
    d.endgroup()
    d.group('storage-device')
    d.rect(1292,559,62,37,'#FFFFFF',teal,2.2,6)
    d.rect(1354,571,5,12,teal,'none',0,1)
    for x in [1302,1318,1334]: d.rect(x,568,8,19,'#A1DAD0','none',0,2)
    d.label(1327,605,'储能',21,teal,False,'center')
    d.endgroup()
    d.group('residential-load')
    d.line([(1546,568),(1576,546),(1608,570)],teal,2.2)
    d.line([(1552,565),(1552,601),(1602,601),(1602,565)],teal,2.2)
    d.rect(1572,580,14,21,'#FFFFFF',teal,1.8)
    d.rect(1560,575,7,10,'#FFFFFF',teal,1.7)
    d.rect(1590,575,7,10,'#FFFFFF',teal,1.7)
    d.line([(1589,553),(1589,546),(1597,546),(1597,559)],teal,1.8)
    d.label(1576,611,'居民负载',20,blue,False,'center')
    d.endgroup()
    for name,pts,col,src,tgt in [
        ('pv-to-microgrid',[(1373,475),(1384,493),(1411,502)],blue,'photovoltaic-generator','microgrid-hub'),
        ('grid-to-microgrid',[(1519,484),(1507,496),(1488,503)],blue,'external-power-grid','microgrid-hub'),
        ('storage-to-microgrid',[(1363,563),(1385,556),(1413,542)],teal,'storage-device','microgrid-hub'),
        ('microgrid-to-storage',[(1415,556),(1394,571),(1364,579)],teal,'microgrid-hub','storage-device'),
        ('microgrid-to-load',[(1481,541),(1509,561),(1538,570)],teal,'microgrid-hub','residential-load')]:
        d.line(pts,col,2.3,True,rounded=True,name=name)
        d.link(name,src,tgt)
    d.rect(1284,653,344,74,'#FFFFFF','none',0,10)
    d.label(1456,662,'执行至下一节点',21,teal,True,'center')
    d.label(1456,695,'储能响应后，剩余缺口由紧急购电补足',15.5,gray,False,'center')
    d.line([(1283,578),(1262,578),(1262,729),(1045,729),(1045,596)],teal,2.7,True,rounded=True,name='actual-storage-feedback')
    d.label(1153,699,'实际储电量 → 下一节点初值',15.5,teal,True,'center')

    d.group('settlement-formula')
    d.line([(25,776),(1648,776)],'#C1CEDC',1.3)
    d.document_icon(158,795,blue,.78)
    d.label(221,787,'零时基准费用',20,blue,True)
    d.math(221,815,[('π','t',''),('g','t','0')],27,blue)
    d.label(438,799,'+',27,gray,True,'center')
    d.fee_icon(534,795,'up',orange)
    d.label(597,787,'上调支付',20,orange)
    d.math(597,815,['1.5',('π','t',''),('a','t','')],27,orange)
    d.label(801,799,'−',27,gray,False,'center')
    d.fee_icon(906,795,'down',orange)
    d.label(971,787,'下调退还',20,orange)
    d.math(971,815,['0.5',('π','t',''),('b','t','')],27,orange)
    d.label(1167,799,'+',27,gray,True,'center')
    d.fee_icon(1295,795,'emergency',teal)
    d.label(1355,787,'实际紧急购电',20,blue,True)
    d.math(1355,815,['5',('π','t',''),('e','t','act')],27,blue)
    d.math(836,848,[('g̃','t',''),' = ',('g','t','0'),' + ',('a','t',''),' − ',('b','t','')],22,gray,'center')
    d.math(529,880,[('a','t',''),', ',('b','t','')],17,gray)
    d.label(590,880,'为相对零时基准的最终上下调量；按各时段最终执行计划与实际紧急购电结算。',16,gray)
    d.label(836,906,'图 16  滚动修正的时序机制',22,'#111111',True,'center')
    d.endgroup()
    return d


if __name__=='__main__':
    figs=[first(),second()]
    audit=[f.save() for f in figs]
    combined=ET.Element('mxfile',host='app.diagrams.net',agent='Codex',version='26.0.0')
    for f in figs: combined.append(copy.deepcopy(f.diagram))
    ET.indent(combined)
    ET.ElementTree(combined).write(OUT/'two-figures-editable.drawio',encoding='utf-8',xml_declaration=True)
    (OUT/'verification.json').write_text(json.dumps(audit,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps(audit,ensure_ascii=False))
