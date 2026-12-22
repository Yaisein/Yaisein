#!/usr/bin/env python3
"""Render an animated GIF of Katsumi exploring the public GitHub contribution calendar."""
import argparse
import datetime as dt
import json
import math
import os
import random
import sys
import urllib.error
import urllib.request
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

ROOT=Path(__file__).resolve().parents[1]
SPRITES=ROOT/'assets'/'katsumi'
OUTPUT=ROOT/'assets'/'katsumi-contributions.gif'
FONT_PATH='/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf'
BOLD_PATH='/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf'
BG='#0d192c'
CELL=['#233149','#245e64','#2c8d8b','#45b5aa','#80e3cb']
TEXT='#e7eef9'
MUTED='#9db2cd'
PINK='#f6a6bc'
TEAL='#82e3cd'
W,H=1000,302
GRID_X,GRID_Y,PITCH,CELL_SIZE=94,126,16,12
MONTHS=['ene','feb','mar','abr','may','jun','jul','ago','sep','oct','nov','dic']
LEVELS={'NONE':0,'FIRST_QUARTILE':1,'SECOND_QUARTILE':2,'THIRD_QUARTILE':3,'FOURTH_QUARTILE':4}
QUERY="""query($login:String!){
 user(login:$login){
  contributionsCollection {
   contributionCalendar {
    totalContributions
    weeks { contributionDays { date weekday contributionCount contributionLevel } }
   }
  }
 }
}"""

def get_calendar(login, token):
    if not token:
        raise RuntimeError('GITHUB_TOKEN no está definido. En GitHub Actions se configura automáticamente.')
    payload=json.dumps({'query':QUERY,'variables':{'login':login}}).encode()
    req=urllib.request.Request('https://api.github.com/graphql',data=payload,
        headers={'Authorization':'Bearer '+token,'Content-Type':'application/json','User-Agent':'Katsumi-contributions'})
    try:
        with urllib.request.urlopen(req,timeout=40) as response:
            data=json.load(response)
    except urllib.error.HTTPError as exc:
        raise RuntimeError(f'GitHub API: HTTP {exc.code}; revisa los permisos del flujo.') from exc
    if data.get('errors'):
        raise RuntimeError('GitHub GraphQL: '+ '; '.join(e.get('message','Error') for e in data['errors']))
    user=data.get('data',{}).get('user')
    if not user:
        raise RuntimeError('No se encontró al usuario '+login)
    calendar=user['contributionsCollection']['contributionCalendar']
    if not calendar.get('weeks'):
        raise RuntimeError('GitHub devolvió un calendario sin semanas.')
    return calendar

def demo_calendar():
    # Sample data ONLY; explicitly identified in the rendered GIF and never used after an API failure.
    end=dt.date(2026,12,21)
    start=end-dt.timedelta(days=364)
    first=start-dt.timedelta(days=(start.weekday()+1)%7)
    rng=random.Random(176)
    weeks=[];total=0
    for i in range(54):
        days=[]
        for row in range(7):
            date=first+dt.timedelta(days=7*i+row)
            if start<=date<=end:
                n=rng.choices([0,1,2,4,8],[52,15,15,12,6])[0]
                if i<12 and rng.random()<0.7: n=0
                level={0:0,1:1,2:2,4:3,8:4}[n]
                days.append({'date':date.isoformat(),'weekday':row,'contributionCount':n,
                             'contributionLevel':list(LEVELS)[level]})
                total+=n
        if days: weeks.append({'contributionDays':days})
    return {'weeks':weeks,'totalContributions':total}

def font(size,bold=False):
    try: return ImageFont.truetype(BOLD_PATH if bold else FONT_PATH,size)
    except OSError: return ImageFont.load_default(size=size)

def load_sprites():
    return {n:Image.open(SPRITES/(n+'.png')).convert('RGBA') for n in ('idle','blink','walk-a','walk-b','wave')}

def day_center(col,row):
    return GRID_X+col*PITCH+CELL_SIZE//2, GRID_Y+row*PITCH+CELL_SIZE//2

def level(day):
    if day.get('contributionCount',0)==0: return 0
    return LEVELS.get(day.get('contributionLevel'),1)

def build_background(calendar,login,demo):
    weeks=calendar['weeks']
    if len(weeks)>54:
        raise RuntimeError('El calendario supera las 54 columnas esperadas.')
    im=Image.new('RGB',(W,H),BG);d=ImageDraw.Draw(im)
    d.rounded_rectangle((8,8,W-9,H-9),radius=15,outline='#344460',width=1)
    d.line((32,8,142,8),fill=TEAL,width=2)
    d.text((30,25),'Katsumi y mis contribuciones',font=font(23,True),fill=TEXT)
    d.text((31,56),'@'+login+'  •  Últimos 12 meses',font=font(13),fill=MUTED)
    status='VISTA PREVIA · DATOS DE EJEMPLO' if demo else 'ACTIVIDAD DE GITHUB'
    width=d.textlength(status,font=font(10,True))+28
    d.rounded_rectangle((W-31-width,32,W-31,55),radius=7,fill='#25354e',outline='#3c516f')
    d.text((W-45-width/2+14,43),status,font=font(10,True),fill=PINK if demo else TEAL,anchor='mm')
    last=None
    for col,week in enumerate(weeks):
        for day in week['contributionDays']:
            row=day['weekday'];x,y=day_center(col,row)
            if row not in range(7): raise RuntimeError('Día de semana inesperado.')
            d.rounded_rectangle((x-6,y-6,x+5,y+5),radius=2,fill=CELL[level(day)])
            date=dt.date.fromisoformat(day['date'])
            label=(date.year,date.month)
            if label!=last:
                if last is None or col>=2:
                    d.text((x-6,106),MONTHS[date.month-1],font=font(10),fill=MUTED)
                last=label
    for row,txt in [(1,'Lun'),(3,'Mié'),(5,'Vie')]:
        _,y=day_center(0,row)
        d.text((78,y),txt,font=font(10),fill=MUTED,anchor='rm')
    d.line((31,251,W-31,251),fill='#273850')
    foot=('Ejemplo ilustrativo · se sustituye al activar GitHub Actions' if demo
          else f"{calendar['totalContributions']:,}".replace(',','.')+' contribuciones visibles en GitHub')
    d.text((31,274),foot,font=font(12),fill=MUTED,anchor='lm')
    d.text((W-180,274),'Menos',font=font(10),fill=MUTED,anchor='rm')
    for i,c in enumerate(CELL):
        x=W-168+i*16
        d.rounded_rectangle((x,268,x+11,279),radius=2,fill=c)
    d.text((W-80,274),'Más',font=font(10),fill=MUTED,anchor='lm')
    return im

def route(calendar):
    # Visit one real day per week, preferring days with activity. Empty weeks are walked through.
    points=[]
    prev_row=3
    for col,week in enumerate(calendar['weeks']):
        days=week['contributionDays']
        if not days: continue
        day=max(days,key=lambda d:(d['contributionCount'],-abs(d['weekday']-prev_row)))
        row=day['weekday'];prev_row=row
        points.append((day_center(col,row),day['contributionCount']>0))
    return points

def render(calendar,login,demo,out):
    sprites=load_sprites()
    base=build_background(calendar,login,demo)
    points=route(calendar)
    if not points: raise RuntimeError('El calendario no contiene días.')
    frames=[];durations=[];visited=[]
    def add(pos,pose='idle',ms=100,lift=0,burst=False):
        frame=base.copy()
        d=ImageDraw.Draw(frame)
        for x,y in visited:
            d.rounded_rectangle((x-7,y-7,x+6,y+6),radius=3,outline='#e4a0b4',width=1)
        x,y=pos; x=round(x);y=round(y)
        # A small glowing marker stays at the target, while the mascot's feet touch the tile.
        d.ellipse((x-8,y+3,x+8,y+6),fill='#18263b')
        sprite=sprites[pose]
        frame.paste(sprite,(x-sprite.width//2,y+3-sprite.height-lift),sprite)
        if burst:
            for dx,dy in [(-19,-15),(21,-22),(19,-7)]:
                sx=x+dx;sy=y+dy-lift
                d.line((sx-3,sy,sx+3,sy),fill=PINK,width=1)
                d.line((sx,sy-3,sx,sy+3),fill=PINK,width=1)
                d.point((sx,sy),fill='#fff1f5')
        frames.append(frame);durations.append(ms)
    start,active=points[0]
    add(start,'wave',450)
    add(start,'idle',350)
    add(start,'blink',130)
    if active: visited.append(start)
    add(start,'idle',100,burst=active)
    prev=start
    for i,(pos,active) in enumerate(points[1:],start=1):
        # Interpolation and alternating genuine walk frames, with gentle jumps between rows.
        steps=4 if abs(pos[1]-prev[1])>40 else 3
        for j in range(1,steps+1):
            t=j/steps
            loc=(prev[0]+(pos[0]-prev[0])*t,prev[1]+(pos[1]-prev[1])*t)
            is_end=j==steps
            if is_end and active:visited.append(pos)
            lift=round(8*math.sin(t*math.pi)) if abs(pos[1]-prev[1])>20 else (2 if j%2 else 0)
            add(loc,'idle' if is_end and active else ('walk-a' if (i+j)%2==0 else 'walk-b'),
                95 if not is_end else 125,lift=lift,burst=is_end and active)
        prev=pos
    add(prev,'wave',440,lift=7,burst=True)
    add(prev,'wave',650)
    add(prev,'idle',450)
    add(prev,'blink',150)
    add(prev,'wave',700)
    # Shared color table avoids fluctuations and keeps the GIF small.
    samples=Image.new('RGB',(W,H*4))
    for i,index in enumerate([0,len(frames)//3,2*len(frames)//3,len(frames)-1]):
        samples.paste(frames[index],(0,i*H))
    palette=samples.quantize(colors=256,method=Image.Quantize.MEDIANCUT)
    pframes=[fr.quantize(palette=palette,dither=Image.Dither.NONE) for fr in frames]
    out.parent.mkdir(parents=True,exist_ok=True)
    temp=out.with_name(out.stem+'.tmp.gif')
    pframes[0].save(temp,save_all=True,append_images=pframes[1:],duration=durations,
                    loop=0,optimize=True,disposal=1)
    # Validate that the written animation is complete before replacing the old one.
    with Image.open(temp) as check:
        assert check.n_frames>1 and check.size==(W,H)
    temp.replace(out)
    print(f'{out}: {len(frames)} frames, {sum(durations)/1000:.1f} s, {out.stat().st_size:,} bytes.')

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--demo',action='store_true',help='Render clearly labeled example data')
    parser.add_argument('--user',default=os.environ.get('GITHUB_REPOSITORY_OWNER','Yaisein'))
    parser.add_argument('--output',type=Path,default=OUTPUT)
    args=parser.parse_args()
    data=demo_calendar() if args.demo else get_calendar(args.user,os.environ.get('GITHUB_TOKEN'))
    render(data,args.user,args.demo,args.output)

if __name__=='__main__':
    try: main()
    except Exception as exc:
        print('Error:',exc,file=sys.stderr)
        sys.exit(1)
