from pathlib import Path
import math
import html
import json
import xml.etree.ElementTree as ET
from PIL import ImageFont

OUT = Path(__file__).resolve().parent
W, H = 1920, 1080
C = dict(blue='#244B78', teal='#16867D', orange='#CD7738', ink='#26384C',
         gray='#798591', lightgray='#DCE2E8', palegray='#F5F7F9',
         paleblue='#F0F5FB', paleteal='#F3F9F7', paleorange='#FBF0E7', white='#FFFFFF')
FONT = 'Microsoft YaHei'
MATH = 'Cambria'
svg = []
mx = ET.Element('mxfile', host='app.diagrams.net', agent='Codex', version='26.0.0')
diagram = ET.SubElement(mx, 'diagram', id='rolling-purchase-overview', name='日内滚动购电优化')
model = ET.SubElement(diagram, 'mxGraphModel', dx=str(W), dy=str(H), grid='0', gridSize='10',
                      guides='1', tooltips='1', connect='1', arrows='1', fold='1', page='1',
                      pageScale='1', pageWidth=str(W), pageHeight=str(H), math='0', shadow='0',
                      background='#FFFFFF', adaptiveColors='none')
root = ET.SubElement(model, 'root')
ET.SubElement(root, 'mxCell', id='0')
ET.SubElement(root, 'mxCell', id='1', parent='0')
ids = set(['0', '1'])
texts = []
counter = 0
current_parent = '1'


def ident(name=None):
    global counter
    counter += 1
    v = name or f'element-{counter}'
    if v in ids:
        raise ValueError(v)
    ids.add(v)
    return v


def group(name):
    global current_parent
    current_parent = ident(name)
    cell = ET.SubElement(root, 'mxCell', id=current_parent, value='', style='group;', vertex='1', parent='1')
    ET.SubElement(cell, 'mxGeometry', x='0', y='0', width=str(W), height=str(H), **{'as': 'geometry'})
    svg.append(f'<g id="{name}">')


def endgroup():
    global current_parent
    members=[c for c in root.findall('mxCell') if c.get('parent')==current_parent]
    bounds=[]
    for c in members:
        g=c.find('mxGeometry')
        if c.get('vertex')=='1':
            x,y,w,h=[float(g.get(k,'0')) for k in ['x','y','width','height']]
            bounds.extend([(x,y),(x+w,y+h)])
        else:
            bounds.extend((float(p.get('x')),float(p.get('y'))) for p in g.iter('mxPoint'))
    if bounds:
        x0=min(x for x,y in bounds); y0=min(y for x,y in bounds)
        x1=max(x for x,y in bounds); y1=max(y for x,y in bounds)
        container=next(c for c in root.findall('mxCell') if c.get('id')==current_parent)
        container.find('mxGeometry').attrib.update(x=str(x0),y=str(y0),width=str(x1-x0),height=str(y1-y0))
        for c in members:
            g=c.find('mxGeometry')
            if c.get('vertex')=='1':
                g.set('x',str(float(g.get('x'))-x0)); g.set('y',str(float(g.get('y'))-y0))
            else:
                for p in g.iter('mxPoint'):
                    p.set('x',str(float(p.get('x'))-x0)); p.set('y',str(float(p.get('y'))-y0))
    svg.append('</g>')
    current_parent = '1'


def cellshape(x, y, w, h, style, value='', name=None):
    cell = ET.SubElement(root, 'mxCell', id=ident(name), value=value, style=style, vertex='1', parent=current_parent)
    ET.SubElement(cell, 'mxGeometry', x=str(x), y=str(y), width=str(w), height=str(h), **{'as': 'geometry'})
    return cell


def rect(x, y, w, h, fill, stroke='none', sw=2.6, r=0, name=None):
    svg.append(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="{r}" fill="{fill}" stroke="{stroke}" stroke-width="{sw}"/>')
    style = f'rounded={int(r>0)};absoluteArcSize=1;arcSize={r*2};whiteSpace=wrap;html=1;fillColor={fill};strokeColor={stroke};strokeWidth={sw};'
    cellshape(x,y,w,h,style,name=name)


def ellipse(x, y, w, h, fill='none', stroke='none', sw=2.6, name=None):
    svg.append(f'<ellipse cx="{x+w/2}" cy="{y+h/2}" rx="{w/2}" ry="{h/2}" fill="{fill}" stroke="{stroke}" stroke-width="{sw}"/>')
    cellshape(x,y,w,h,f'ellipse;html=1;fillColor={fill};strokeColor={stroke};strokeWidth={sw};',name=name)


def line(points, color, sw=2.6, arrow=False, start=False, dashed=False, rounded=False, name=None):
    p = [(float(x),float(y)) for x,y in points]
    if rounded and len(p)>2:
        d = f'M {p[0][0]} {p[0][1]}'
        for i in range(1,len(p)-1):
            a,b,c = p[i-1],p[i],p[i+1]
            l1=math.hypot(b[0]-a[0],b[1]-a[1]); l2=math.hypot(c[0]-b[0],c[1]-b[1])
            rr=min(14,l1/2,l2/2)
            q=(b[0]+(a[0]-b[0])*rr/l1,b[1]+(a[1]-b[1])*rr/l1)
            z=(b[0]+(c[0]-b[0])*rr/l2,b[1]+(c[1]-b[1])*rr/l2)
            d+=f' L {q[0]} {q[1]} Q {b[0]} {b[1]} {z[0]} {z[1]}'
        d+=f' L {p[-1][0]} {p[-1][1]}'
    else:
        d='M '+' L '.join(f'{x} {y}' for x,y in p)
    key = color.strip('#')
    attrs = (f' marker-end="url(#arrow-{key})"' if arrow else '')+(f' marker-start="url(#start-{key})"' if start else '')
    if dashed: attrs+=' stroke-dasharray="6 7"'
    svg.append(f'<path d="{d}" fill="none" stroke="{color}" stroke-width="{sw}" stroke-linecap="round" stroke-linejoin="round"{attrs}/>')
    style=f'edgeStyle=none;rounded={int(rounded)};arcSize=14;html=1;strokeColor={color};strokeWidth={sw};endArrow={"block" if arrow else "none"};endFill=1;endSize=9;startArrow={"block" if start else "none"};startFill=1;startSize=9;dashed={int(dashed)};'
    cell=ET.SubElement(root,'mxCell',id=ident(name),value='',style=style,edge='1',parent=current_parent)
    geom=ET.SubElement(cell,'mxGeometry',relative='1',**{'as':'geometry'})
    ET.SubElement(geom,'mxPoint',x=str(p[0][0]),y=str(p[0][1]),**{'as':'sourcePoint'})
    ET.SubElement(geom,'mxPoint',x=str(p[-1][0]),y=str(p[-1][1]),**{'as':'targetPoint'})
    if len(p)>2:
        arr=ET.SubElement(geom,'Array',**{'as':'points'})
        for x,y in p[1:-1]: ET.SubElement(arr,'mxPoint',x=str(x),y=str(y))


def width(s, size, bold=False, mathfont=False):
    f = ('cambriai.ttf' if mathfont else ('msyhbd.ttc' if bold else 'msyh.ttc'))
    font = ImageFont.truetype('C:/Windows/Fonts/'+f, round(size*8))
    return font.getlength(s)/8


def text(x, y, s, size=24, color=None, bold=False, align='left', mathfont=False, name=None):
    color=color or C['ink']
    ff=MATH if mathfont else FONT
    tw=width(s,size,bold,mathfont)
    left=x-tw/2 if align=='center' else x-tw if align=='right' else x
    anchor=dict(left='start',center='middle',right='end')[align]
    svg.append(f'<text x="{x}" y="{y+size}" font-family="{ff}" font-size="{size}" font-weight="{600 if bold else 400}" font-style="{"italic" if mathfont else "normal"}" fill="{color}" text-anchor="{anchor}">{html.escape(s)}</text>')
    # Text anchors share the same baseline in both renderers; the box is a little wider to avoid reflow.
    val=f'<div style="white-space:nowrap;font-family:{ff};font-size:{size}px;font-weight:{600 if bold else 400};font-style:{"italic" if mathfont else "normal"};line-height:1.2;">{html.escape(s)}</div>'
    style=f'text;html=1;whiteSpace=nowrap;overflow=visible;align=left;verticalAlign=middle;spacing=0;spacingTop=0;fontColor={color};fontFamily={ff};fontSize={size};fontStyle={(1 if bold else 0)+(2 if mathfont else 0)};strokeColor=none;fillColor=none;'
    cellshape(left,y+size*.02,tw+8,size*1.2,style,val,name)
    texts.append(dict(text=s,x=round(left,1),y=y,width=round(tw,1),size=size))
    return tw


def rich(x,y,parts,size=28,color=None,align='left',name=None):
    # A run is (content, kind). Math runs use a serif italic face; superscripts and subscripts stay editable.
    sizes=[size*(.64 if k in ['sup','sub','roman-sup','roman-sub'] else 1) for _,k in parts]
    widths=[width(s,z,False,k not in ['cn','roman-sup','roman-sub']) for (s,k),z in zip(parts,sizes)]
    total=sum(widths)
    xx=x-total/2 if align=='center' else x-total if align=='right' else x
    for j,((s,k),sz,ww) in enumerate(zip(parts,sizes,widths)):
        yy=y+(-.22*size if 'sup' in k else .53*size if 'sub' in k else 0)
        text(xx,yy,s,sz,color,mathfont=(k not in ['cn','roman-sup','roman-sub']),name=f'{name}-{j}' if name else None)
        xx+=ww
    return total


def document_icon(x,y,color,scale=1,chart=False):
    def p(a): return [(x+u*scale,y+v*scale) for u,v in a]
    line(p([(4,0),(29,0),(42,13),(42,51),(4,51),(4,0)]),color)
    line(p([(29,0),(29,13),(42,13)]),color)
    if chart:
        line(p([(12,39),(12,23)]),color,2)
        line(p([(12,39),(34,39)]),color,2)
        line(p([(14,34),(21,28),(28,31),(34,20)]),color,2.6)
    else:
        for yy,rr in [(24,30),(33,33),(42,26)]: line(p([(13,yy),(rr,yy)]),color,2.4)


def sun(cx,cy,r,color):
    ellipse(cx-r,cy-r,r*2,r*2,'none',color)
    for a in range(0,360,45):
        a=math.radians(a)
        line([(cx+(r+5)*math.cos(a),cy+(r+5)*math.sin(a)),(cx+(r+11)*math.cos(a),cy+(r+11)*math.sin(a))],color,2.4)


def forecast_icon(x,y):
    sun(x+55,y+10,10,C['orange'])
    line([(x,y+24),(x,y+66),(x+83,y+66)],C['gray'],2.4)
    line([(x+8,y+57),(x+19,y+55),(x+28,y+44),(x+39,y+33),(x+51,y+39),(x+62,y+50),(x+77,y+54)],C['orange'],3,rounded=True)
    line([(x+8,y+51),(x+22,y+52),(x+36,y+40),(x+51,y+43),(x+64,y+48),(x+77,y+49)],C['lightgray'],2,dashed=True)


def history_icon(x,y):
    line([(x,y),(x,y+64),(x+76,y+64)],C['gray'],2.4)
    line([(x+8,y+49),(x+17,y+33),(x+25,y+39),(x+35,y+16),(x+43,y+31),(x+54,y+22),(x+64,y+38),(x+75,y+29)],C['gray'],2.7)
    line([(x+7,y+54),(x+18,y+50),(x+30,y+42),(x+41,y+45),(x+54,y+39),(x+64,y+48),(x+75,y+47)],'#B7C2CC',2.4)


def sensor_icon(x,y):
    rect(x+8,y+10,62,58,C['white'],C['teal'],2.6,7)
    rect(x+22,y+4,33,12,C['white'],C['teal'],2.6,3)
    line([(x+19,y+41),(x+28,y+41),(x+34,y+30),(x+42,y+51),(x+49,y+38),(x+60,y+38)],C['teal'],2.7)
    ellipse(x+53,y+62,22,22,C['white'],C['teal'],2.4)
    line([(x+58,y+73),(x+63,y+78),(x+71,y+69)],C['teal'],2.3)


def refresh_icon(cx,cy):
    for a0,a1 in [(35,185),(215,365)]:
        pts=[(cx+21*math.cos(math.radians(a)),cy+21*math.sin(math.radians(a))) for a in range(a0,a1+1,6)]
        line(pts,C['orange'],2.7,arrow=True)


def pv_icon(x,y):
    sun(x+84,y-7,11,C['orange'])
    line([(x+13,y+15),(x+87,y+15),(x+103,y+60),(x,y+60),(x+13,y+15)],C['teal'])
    for f in [1/3,2/3]:
        line([(x+13+74*f,y+15),(x+103*f,y+60)],C['teal'],2.2)
    line([(x+6.5,y+37.5),(x+95,y+37.5)],C['teal'],2.2)
    line([(x+51,y+60),(x+51,y+74)],C['teal'])
    line([(x+29,y+74),(x+73,y+74)],C['teal'])


def grid_icon(x,y):
    line([(x+31,y),(x+10,y+77)],C['blue'])
    line([(x+41,y),(x+64,y+77)],C['blue'])
    line([(x+24,y+23),(x+49,y+23),(x+16,y+51),(x+58,y+51),(x+10,y+77)],C['blue'],2.2)
    line([(x+49,y+23),(x+16,y+51)],C['blue'],2.2)
    line([(x+24,y+23),(x+58,y+51),(x+10,y+77)],C['blue'],2.2)
    line([(x+7,y+23),(x+66,y+23)],C['blue'])
    line([(x,y+41),(x+74,y+41)],C['blue'])
    for dx,yy in [(7,23),(66,23),(0,41),(74,41)]: line([(x+dx,y+yy),(x+dx,y+yy+9)],C['blue'],2.2)
    line([(x+23,y),(x+48,y)],C['blue'])


def battery_icon(x,y):
    rect(x,y,74,46,C['white'],C['teal'],2.6,7)
    rect(x+74,y+15,7,16,C['teal'],C['teal'],1,2)
    for dx in [11,29,47]: rect(x+dx,y+12,11,22,'#B6DCD4','none',0,2)


def house_icon(x,y):
    line([(x,y+30),(x+42,y),(x+84,y+30)],C['teal'])
    line([(x+9,y+27),(x+9,y+71),(x+75,y+71),(x+75,y+27)],C['teal'])
    rect(x+35,y+44,17,27,C['white'],C['teal'],2.4,1)
    rect(x+20,y+38,10,12,C['white'],C['teal'],2.2,1)
    rect(x+58,y+38,9,12,C['white'],C['teal'],2.2,1)
    line([(x+59,y+10),(x+59,y+1),(x+69,y+1),(x+69,y+19)],C['teal'],2.4)


def fee_icon(x,y,kind,color):
    if kind=='base': document_icon(x,y,color,.69)
    elif kind in ['up','down']:
        ellipse(x-1,y-1,40,40,'none',color,2.5)
        if kind=='up': line([(x+19,y+29),(x+19,y+9)],color,2.5,arrow=True)
        else: line([(x+19,y+9),(x+19,y+29)],color,2.5,arrow=True)
    else:
        line([(x+23,y-2),(x+6,y+21),(x+19,y+21),(x+13,y+39),(x+35,y+12),(x+22,y+12),(x+23,y-2)],color,2.6)



