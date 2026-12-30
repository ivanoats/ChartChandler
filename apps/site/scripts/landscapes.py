"""Draw three original fictional landscapes for the public examples.

Run with Python, numpy, scipy and Pillow. The checked-in WebP layers are
built once, independently of the factory's test fixtures and private proofs.
The SVG lettering and routes in the site use the same 1200 by 820 grid.
"""
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw
from scipy.ndimage import map_coordinates, distance_transform_edt
from scipy.interpolate import splprep, splev

OUT = Path(__file__).resolve().parents[1] / "public/maps"
S = 2
W, H = 1200*S, 820*S
y, x = np.indices((H,W), dtype='f')/S
rng = np.random.default_rng(7810)


def ramp(a):
    return np.clip(a, 0, 1)


def noise(size):
    lattice = rng.normal(size=(int(820/size)+8, int(1200/size)+8)).astype('f')
    return map_coordinates(lattice, (y/size+3, x/size+3), order=3)


def hill(u, v, width, height, skew=0):
    return np.exp(-((X-u+(Y-v)*skew)/width)**2-((Y-v)/height)**2)


def tint(base, paint, weight):
    return base + (np.asarray(paint,dtype='f')-base)*ramp(weight)[...,None]


def publish(name, rgb):
    grain = rng.normal(0,2.6,(H,W)).astype('f')
    rgb = (rgb+grain[...,None]).clip(0,255).astype('uint8')
    Image.fromarray(rgb).save(OUT / (name+'.webp'), quality=82, method=5)


def spline(points, closed=False):
    fit,_ = splprep(np.array(points+points[:1] if closed else points).T, s=0, per=closed)
    a,b = splev(np.linspace(0,1,1500),fit)
    return list(zip(a*S,b*S))


def relief(z, z0):
    # Northwest illumination, with an additional diffuse component on steep slopes.
    dy, dx = np.gradient(z*S)
    norm = np.sqrt(1+dx**2+dy**2)
    light = (.72+.55*dx+.5*dy)/norm
    texture = noise(1.8)*2 + noise(12)*2.6
    woods = ramp((z0+noise(62)*44+noise(13)*17+noise(2)*11-630)/80)
    woods *= ramp((1330-z+noise(25)*32+noise(4)*19)/85)
    patch = ramp(noise(56)*.24+noise(9)*.13+noise(2)*.08+.51)
    ground = np.array([245,239,213],dtype='f')
    ground = tint(ground, (179,205,165), woods)
    ground = tint(ground, (117,163,134), woods*patch*.70)
    ground = tint(ground, (222,214,196), (z-1240)/140)
    ground = tint(ground, (251,248,233), (z-1500+noise(25)*14)/130)
    shaded = ground+((light-.23)*35+texture)[...,None]
    shaded += (ramp(z/400-2)*ramp(.05-light)*-12)[...,None]
    # Contour ink is measured in pixels so steeper slopes don't make heavier lines.
    for step,strength,thickness in ((25,.31,.62),(125,.45,1.02)):
        dist = np.abs((z+step/2)%step-step/2)/np.maximum(.01,norm)
        shaded = tint(shaded,(114,87,61),strength*ramp((thickness-dist)*2))
    return shaded


X = x+noise(92)*25+noise(30)*5+noise(12)*1.8
Y = y+noise(100)*26+noise(31)*4+noise(9)*1.4


def alpine():
    # The lake sits on a flat valley floor. Relief follows its shore at low elevations.
    shore = [(399,419),(418,401),(453,401),(495,370),(555,372),(576,388),
             (601,385),(649,361),(663,335),(685,326),(707,307),(725,298),
             (740,273),(797,239),(810,247),(797,271),(790,309),(773,333),
             (742,347),(728,378),(691,400),(671,428),(629,473),(605,475),
             (590,491),(556,505),(527,497),(497,518),(468,534),(452,527),
             (457,510),(498,472),(507,444),(482,430),(458,424),(425,430)]
    water = Image.new("L",(W,H))
    pen = ImageDraw.Draw(water)
    pen.polygon(spline(shore,True),fill=1)
    for u,v,w,h in [(620,402,7,11),(630,393,4,4),(704,342,4,8),(534,477,9,4)]:
        pen.ellipse(((u-w)*S,(v-h)*S,(u+w)*S,(v+h)*S),fill=0)
    lake = np.asarray(water)[(y*S+noise(6)*3.5+noise(1)*.7).clip(0,H-1).astype(int),
                             (x*S+noise(7)*3.2+noise(1)*.7).clip(0,W-1).astype(int)]>0
    d = distance_transform_edt(~lake).astype('f')/S
    floor = 715+np.minimum(d*1.24,157)
    z0 = floor + 870*hill(445,124,165,168,.6)+620*hill(928,113,148,138,.25)
    z0 += 760*hill(955,540,154,256,-.76)+685*hill(588,764,184,128,.86)
    z0 += 575*hill(140,598,169,202)+370*hill(1180,380,120,259,.75)
    z0 -= 150*hill(305,370,157,66,.6)+160*hill(430,631,91,140,-.2)
    ridges = sum(np.abs(noise(f))*a for f,a in [(96,119),(43,48),(18,15),(9,4.2),(4,1.6)])
    z = z0+110-ridges+noise(31)*8
    z = 715+(z-715)*(1-np.exp(-d/65))
    ground = relief(z,z0)
    depth = distance_transform_edt(lake).astype('f')/S
    sea = tint(np.array([185,219,217],dtype='f'),(98,168,192),1-np.exp(-depth/19))
    sea += (noise(14)*2+noise(3)*1.7)[...,None]
    ground = np.where(lake[...,None],sea,ground)
    ground = tint(ground, (47,112,137), ramp((1.35-depth-d)*1.3)*.95)
    publish("alpine",ground)


def marine():
    v = x+noise(95)*20+noise(22)*5+noise(7)*1.5+noise(2)*.6
    z = (v-265+(y-410)*.47)/8 + noise(44)*3.7 + noise(142)*9
    z -= hill(375,149,180,210,.55)*37+hill(495,611,122,237,.63)*49
    z -= 103*hill(928,433,104,263,.29)+90*hill(790,163,87,143,.52)+52*hill(726,774,125,194,.8)
    z -= 60*hill(615,364,37,84,.4)+26*hill(497,65,60,84)
    sea = tint(np.array([251,247,228],dtype='f'),(232,241,237),ramp(z/45))
    for level,ink in [(30,(182,221,227)),(14,(130,199,217)),(5,(86,172,192)),(1,(150,192,157)),(0,(245,230,185))]:
        sea=tint(sea,ink,ramp((level-z)*6+.5))
        sea=tint(sea,(47,108,134) if level else (48,71,54),ramp((.32-abs(z-level))*4)*.72)
    sea=tint(sea,(212,192,145),ramp(-z/20)*.4)
    sea=tint(sea,(128,118,80),.38*ramp((.20-abs((z+2)%4-2))*6)*ramp(-z))
    publish("sound",sea)
    # Depth figures follow the same seafloor as the depth tints.
    marks=[]
    for v0 in range(14,810,42):
        for u0 in range(12,1200,53):
            u,v=u0+int(rng.uniform(-12,12)),v0+int(rng.uniform(-10,10))
            depth=z[v*S,u*S]
            if depth>1.2:
                marks.append(f'{u},{v},{round(float(depth))}')
    (OUT.parent.parent/'app/depths.ts').write_text('export const depths = "'+' '.join(marks)+'";\n')


def city():
    img=Image.new('RGB',(W,H),'#f0e7d7')
    draw=ImageDraw.Draw(img)
    def path(coords,ink,width):
        draw.line([(a*S,b*S) for a,b in coords], fill=ink, width=int(S*width), joint='curve')
    for start,end,angle in [(-300,800,-.35),(573,1560,.26)]:
        def xy(a,b):
            return (a+(b-410)*angle,b-(a-600)*angle)
        for i in range(start,end,50):
            for j in range(-400,1200,34):
                def block(a,b,w,h,c):
                    corners=[xy(a,b),xy(a+w,b),xy(a+w,b+h),xy(a,b+h)]
                    draw.polygon([(u*S,v*S) for u,v in corners],fill=c)
                park=rng.random()<.1
                block(i+3,j+3,45,29,'#bed2a8' if park else '#d7cec3')
                if park:continue
                for k in range(7):
                    for m in (0,1):
                        block(i+4+k*6,j+4+m*14,5,rng.uniform(5,13),'#bdaea0')
        for stroke,w in [('#ad9884',10),('#fff9ec',8)]:
            for i in range(start,end,200):
                path([xy(i,-400),xy(i,1100)],stroke,w)
            for j in range(-400,1200,136):
                path([xy(start,j),xy(end,j)],stroke,w)
    river=spline([(735,-40),(671,91),(641,195),(571,279),(487,399),(509,479),(652,585),(669,676),(572,893)])
    for color,width in [('#ecdfca',121),('#9bbb94',101),('#74a797',82),('#8ec3cf',78)]:
        radius=width*S//2
        for u,v in river:
            draw.ellipse((u-radius,v-radius,u+radius,v+radius),fill=color)
    for a,b in [((444,305),(686,389)),((407,476),(589,433)),((542,562),(772,595)),((552,164),(778,230))]:
        path([a,b],'#84745c',12)
        path([a,b],'#fff7dd',9)
    publish("town",np.asarray(img,dtype='f'))


if __name__ == '__main__':
    alpine()
    marine()
    city()
