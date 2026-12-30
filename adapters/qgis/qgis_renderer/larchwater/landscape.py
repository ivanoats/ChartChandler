# SPDX-License-Identifier: GPL-3.0-only
"""A synthetic 16 × 10 km glacial basin. Design units are 10 m east and south."""
import math
import numpy as np
from scipy import ndimage as ndi
from scipy.interpolate import CubicSpline
from shapely.geometry import LineString, Point, Polygon, box
from shapely.ops import unary_union

W, H = 1600, 1000
FRAME = box(0, 0, W, H)


def curve(points, periodic=False, spacing=2):
    pts = np.asarray(points + ([points[0]] if periodic else []))
    length = np.r_[0, np.linalg.norm(np.diff(pts, axis=0), axis=1).cumsum()]
    f = CubicSpline(length, pts, axis=0, bc_type="periodic" if periodic else "natural")
    return f(np.linspace(0, length[-1], int(length[-1]/spacing)+2))


def bank(points, seed):
    rng = np.random.default_rng(seed)
    pts = curve(points, True, 1)
    for scale, amount in [(5, 2.6), (1.5, 1.35)]:
        offset = ndi.gaussian_filter1d(rng.normal(size=pts.shape), scale, axis=0, mode="wrap")
        pts += amount * offset / offset.std()
    shore = Polygon(pts).buffer(0).simplify(.45)
    return Polygon(max(getattr(shore,"geoms",[shore]),key=lambda p:p.area).exterior)


def water():
    lake = bank([(600,563),(618,550),(630,532),(660,520),(664,508),(693,478),
                 (724,464),(751,452),(760,430),(799,408),(818,390),(826,350),
                 (839,323),(863,312),(862,339),(878,361),(923,348),(948,350),
                 (979,332),(1011,343),(1053,328),(1100,303),(1138,293),(1175,260),
                 (1209,264),(1227,279),(1258,286),(1284,315),(1268,331),(1220,339),
                 (1200,370),(1185,387),(1161,391),(1148,423),(1135,431),(1103,422),
                 (1060,446),(1024,452),(1017,482),(1044,499),(1041,517),(986,529),
                 (949,508),(926,511),(895,498),(865,521),(836,526),(802,542),
                 (767,531),(730,558),(706,550),(672,561),(639,577),(610,578)],31)
    islands = [
        bank([(755,488),(780,473),(801,474),(789,486),(768,494)],42),
        bank([(1083,365),(1097,350),(1117,349),(1109,362),(1091,369)],43),
        Point(1126,343).buffer(4.3), Point(1071,372).buffer(3)]
    lake = lake.difference(unary_union(islands))
    return lake, islands


def network(lake):
    # Each profile runs downstream. A branch snaps to its receiving channel.
    streams = []
    def add(name, path, top, bottom=None, join=None, width=1.7):
        if join is not None:
            parent, a, b, _ = streams[join]
            distance = parent.project(Point(path[-1]))
            path[-1] = parent.interpolate(distance).coords[0]
            bottom = a + (b-a)*distance/parent.length
        geom = LineString(curve(path))
        if join is not None:
            top = min(top, bottom + geom.length * (1.05 if width < 1.5 else 1.32))
        if join is not None:
            # Short side valleys cannot jump above nearby lower water.
            spring = Point(geom.coords[0])
            top = min(top, 384+lake.distance(spring)*1.75)
            if top <= bottom + 8:
                top = bottom + 8
        streams.append((geom, top, bottom, width))
        return name
    names = [
        add('Larchwater River',[(622,563),(598,569),(574,559),(536,567),(506,553),
            (486,555),(474,572),(446,589),(420,584),(395,564),(370,565),(353,581),
            (323,594),(303,593),(291,603),(294,622),(270,627),(245,656),(257,681),
            (245,695),(212,701),(192,727),(180,749),(145,750),(131,730),(112,723),
            (77,754),(55,757),(32,772),(42,794),(15,819),(-15,835)],384,316,width=10),
        add('North Fork',[(1620,112),(1575,107),(1558,127),(1510,137),(1481,174),
            (1460,164),(1437,179),(1420,205),(1394,212),(1389,232),(1359,233),
            (1337,257),(1308,264),(1290,302),(1254,308)],523,384,width=6),
        add('Sable Creek',[(315,-10),(322,46),(297,88),(307,125),(328,141),(330,185),
            (348,210),(341,254),(367,295),(365,338),(391,361),(395,404),(427,450),
            (420,475),(440,503),(433,534),(461,582)],875,join=0,width=3.7),
        add('Tern Beck',[(638,1010),(650,967),(618,931),(610,899),(583,865),(543,855),
            (504,823),(481,784),(464,776),(426,723),(406,711),(389,674),(398,642),
            (422,626),(424,584)],946,join=0,width=3.5),
        add('Mica Brook',[(952,1010),(935,934),(941,895),(923,864),(922,813),(942,767),
            (989,712),(994,687),(1024,651),(1030,592),(997,563),(1000,510)],994,384,width=3),
        add('Fern Burn',[(902,-12),(894,61),(863,91),(854,141),(873,183),(842,245),
            (849,338)],786,384,width=2.5),
        add('Split Creek',[(1608,718),(1560,692),(1498,689),(1473,662),(1427,646),
            (1408,603),(1367,582),(1333,522),(1318,471),(1272,449),(1250,389),
            (1217,375),(1195,347)],811,384,width=3.2),
        add('Wren Creek',[(22,185),(62,208),(84,246),(121,257),(151,320),(198,338),
            (250,413),(260,468),(303,521),(327,590)],1060,join=0,width=2.3),
    ]
    branches = [
        (2,[(579,35),(537,93),(482,119),(466,163),(431,180),(396,222),(348,236)]),
        (2,[(167,75),(221,105),(237,154),(276,167),(349,217)]),
        (2,[(699,170),(663,191),(615,255),(551,261),(508,306),(450,331),(390,390)]),
        (2,[(588,410),(531,424),(510,483),(437,503)]),
        (3,[(334,960),(326,918),(342,857),(366,830),(399,747),(408,707)]),
        (3,[(750,822),(709,805),(683,776),(587,761),(520,741),(423,722)]),
        (4,[(1144,918),(1132,842),(1076,798),(1041,731),(991,700)]),
        (4,[(797,959),(822,880),(841,839),(923,796)]),
        (5,[(721,36),(756,108),(788,131),(816,209),(849,248)]),
        (6,[(1267,947),(1307,892),(1306,837),(1367,746),(1400,729),(1438,652)]),
        (6,[(1560,473),(1496,478),(1458,512),(1398,508),(1323,478)]),
        (1,[(1369,10),(1384,83),(1367,121),(1398,151),(1414,207)]),
        (0,[(50,441),(82,483),(81,550),(111,578),(111,653),(145,752)]),
        (0,[(33,1012),(75,957),(143,909),(172,846),(216,780),(181,744)]),
    ]
    for i,(parent,path) in enumerate(branches):
        names.append(add('',path,790+(i*97)%320,join=parent,width=1.6))
    # Minor headwater rills use a stable seed and avoid crossing any other drainage.
    rng = np.random.default_rng(86)
    for i in range(1, len(names)):
        river, a, b, _ = streams[i]
        for f in (.16,.31,.47,.64):
            tip = np.array(river.interpolate(f, normalized=True).coords[0])
            delta = tip - river.interpolate(f+.05, normalized=True).coords[0]
            u = delta/np.linalg.norm(delta)
            v = rng.choice([-1,1])*np.array([-u[1],u[0]])
            d = rng.uniform(60,145)
            branch = [tuple(tip + d*(u*(j/6)*.68+v*(j/6+rng.uniform(-.06,.06)))) for j in range(6,0,-1)]
            branch.append(tuple(tip))
            candidate = LineString(curve(branch))
            if (lake.intersects(candidate) or any(candidate.distance(line)<5 for k,(line,*_) in enumerate(streams) if k!=i)):
                continue
            names.append(add('',branch,a+(b-a)*f+d*1.8,join=i,width=1.05))
    # The shoreline terminates each named lake channel, including the outlet.
    for i, (geom, a, b, width) in enumerate(streams):
        outside = geom.difference(lake)
        if outside.length < geom.length:
            segment = max(getattr(outside, "geoms", [outside]), key=lambda g:g.length)
            streams[i] = segment, a, b, width
    return list(zip(names, streams))


def noise(rng, shape, stride):
    h,w = shape
    sample = rng.standard_normal((math.ceil(h/stride)+2,math.ceil(w/stride)+2)).astype("f")
    field = ndi.zoom(sample, (h/sample.shape[0],w/sample.shape[1]), order=3)
    return field/field.std()


def relief(lake, streams):
    from shapely import contains_xy
    rng = np.random.default_rng(441)
    y,x = np.mgrid[:H,:W].astype('f')+.5
    wet = contains_xy(lake, x, y)
    level = np.full(x.shape, np.inf, 'f')
    level[wet] = 384
    for _, (line, a, b, _) in streams:
        pts = np.array(line.coords)
        t = np.r_[0, np.linalg.norm(np.diff(pts, axis=0),axis=1).cumsum()]
        ts = np.linspace(0,t[-1],int(t[-1]*3)+1)
        cx,cy = [np.interp(ts,t,axis).astype(int) for axis in pts.T]
        good = (cx>=0)&(cx<W)&(cy>=0)&(cy<H)
        np.minimum.at(level,(cy[good],cx[good]),(a+(b-a)*ts/t[-1])[good])
    # Low-frequency uplift plus successive ridged octaves form folded spurs.
    mass = np.zeros_like(x)
    for px,py,sx,sy,z in [(116,95,180,160,530),(166,469,170,134,360),(537,92,159,182,620),
            (679,318,121,100,315),(1122,91,185,145,610),(1314,69,160,117,210),
            (1498,366,210,130,408),(1538,895,185,140,640),(1178,803,151,196,620),
            (767,941,200,198,744),(499,967,138,105,370),(280,891,127,146,385)]:
        mass += z*np.exp(-.5*(((x-px)/sx)**2+((y-py)/sy)**2))
    n = lambda stride: noise(rng, x.shape,stride)
    folds = sum(amp*(.7-np.abs(n(s)*.75+.2)) for s,amp in [(91,134),(43,55),(19,25),(8,11),(4,4),(2,1.7)])
    uneven = folds + 62*n(61)+22*n(23)+9*n(10)
    # Downsample the drainage seeds and sweep a set of gently sloping
    # distance envelopes from the valley floors to the surrounding divides.
    seeds = level.reshape(H//2,2,W//2,2).min(axis=(1,3))
    valley = np.full(seeds.shape, 2000, 'f')
    for lo in np.arange(300,1300,12):
        channel = (seeds>=lo)&(seeds<lo+12)
        if not channel.any():
            continue
        radius = ndi.distance_transform_edt(~channel)*2
        slope = 4.25 - 1.4*np.exp(-((lo-370)/45)**2)
        valley = np.minimum(valley, lo+6+slope*(radius-22*np.tanh(radius/22)))
    valley = ndi.zoom(ndi.gaussian_filter(valley, 2.75), 2, order=1)
    distance = ndi.distance_transform_edt(np.isinf(level))
    # Stream-adjacent rock is constrained by the bed. Away from the
    # drainage, displacement gives the spurs irregular, branching crests.
    warp = np.clip(distance/85,0,1)**1.3
    def offset():
        return (12*n(77)+6*n(22)+1.85*n(7))*warp
    coords = np.array([y-.5+offset(),x-.5+offset()])
    valley = ndi.map_coordinates(valley, coords, mode="nearest", order=1)
    base = np.minimum(572+mass, valley)
    z = base + (uneven + 35)*np.clip(distance/100,0,1)**1.2
    z += (n(23)*9+n(7)*3+n(3)*1.4)*np.clip(distance/25,0,1)
    # The channel is fixed at the supplied continuous longitudinal grade.
    bed = ndi.gaussian_filter(np.where(np.isfinite(level),level,0),5)
    counts = ndi.gaussian_filter(np.isfinite(level).astype("f"),5)
    local = bed / np.maximum(counts,1e-8)
    w = np.maximum(1 - distance/22, 0)**2 * np.exp(-np.maximum(local - z - 10,0)/25)
    z = z*(1-w) + (local + distance*.45)*w
    z = ndi.gaussian_filter(z,.85)
    z = np.maximum(z, np.minimum(384, 312+x*.12))
    z[wet] = 384
    forest = (z<1030+42*n(75)+15*n(15)) & (z>435+28*n(70)+14*n(17)+7*n(4))
    return z.astype("f"), wet, forest


def condition(z, wet, streams):
    """Keep descending stream paths and blend minor corrections into their banks.

    The candidate rills include valleys on opposite sides of a divide. A blind
    burn would cut canyons through spurs, so omit those rills. Process downstream
    channels first to give each tributary a fixed confluence height.
    """
    kept = []
    beds = np.full_like(z, np.inf)
    for name,(line,top,bottom,width) in streams:
        path = line.intersection(FRAME)
        xy = np.array(path.coords)
        x,y = xy.T
        x = np.clip(x.astype(int),0,W-1)
        y = np.clip(y.astype(int),0,H-1)
        samples = z[y,x].copy()
        if not name and np.max(samples - np.minimum.accumulate(samples))>18:
            continue
        if not name and min(g.distance(Point(xy[-1])) for _,(g,*_) in kept)>.01:
            continue
        if name=="Larchwater River":
            samples[0]=384
        # Prevent a lower neighbour at a bend from creating an adverse reach.
        vals = np.minimum.accumulate(samples)
        if np.isfinite(beds[y[-1],x[-1]]):
            vals=np.maximum(vals,beds[y[-1],x[-1]])
            vals[-1]=beds[y[-1],x[-1]]
        np.minimum.at(beds,(y,x),vals)
        kept.append((name,(line,top,bottom,width)))
    distance, index = ndi.distance_transform_edt(~np.isfinite(beds),return_indices=True)
    adjustment = np.where(np.isfinite(beds),beds-z,0)
    new = z + adjustment[tuple(index)] * np.exp(-distance**2/110)
    new[wet]=384
    return new.astype('f'),kept

VILLAGES = [('Alderford',354,645),('Mica Landing',982,570),('Forks End',1375,305)]
PEAKS = [('Kestrel Tor',1083,69),('Mount Lumen',105,135),('Fox Crag',147,397),
         ('Crowstep',1125,713),('The Anvil',715,912),('Mount Sedge',1490,864)]
TRAIL = [(354,645),(338,627),(342,611),(356,587),(349,562),(358,545),(387,526),
         (405,531),(417,520),(431,518),(440,506),(453,509),(471,494),(492,495),
         (510,481),(527,484),(524,498),(543,503),(541,514),(564,523),(575,536),
         (591,531),(598,515),(619,510),(648,474),(677,466),(696,449),(714,446),
         (727,425),(737,429),(760,410),(774,406),(794,380),(804,356),(794,332),
         (810,319),(808,299),(820,287),(836,283),(870,295),(883,312),(897,308),
         (908,292),(922,291),(939,270),(955,272),(977,245),(1000,247),(1013,224),
         (995,217),(1020,204),(1006,195),(1035,189),(1025,176),(1059,162),
         (1073,141),(1067,121),(1090,105),(1083,69)]


def settlement(lake,streams):
    from shapely.affinity import rotate
    rng = np.random.default_rng(713)
    def road(points):
        return LineString(curve(points)).intersection(FRAME)
    # The trunk uses the south shore and climbs the narrow North Fork.
    routes = [
        ('Valley Road', road([(-15,884),(44,859),(86,807),(137,793),(201,785),
            (224,758),(277,734),(306,705),(354,645),(392,628),(451,618),
            (495,590),(543,606),(584,601),(626,623),(676,592),(756,580),(779,563),
            (839,560),(907,539),(948,567),(982,570),(1022,566),(1059,534),
            (1089,467),(1126,458),(1164,469),(1198,411),(1231,391),(1259,348),
            (1322,329),(1375,305),(1421,258),(1456,211),(1502,202),(1541,161),(1610,148)])),
        ('Sable Road', road([(354,645),(338,627),(342,611),(356,587),(349,562),
            (336,548),(307,531),(293,509),(286,488),(253,457),(231,404),(199,389),
            (165,346),(122,320),(94,321),(66,295),(28,285),(-10,256)])),
        ('Mill Lane',road([(137,793),(119,763),(116,727),(95,685),(101,646),(78,616),(41,592),(-5,603)])),
        ('Tern Road',road([(392,628),(443,667),(448,700),(464,715),(468,747),
            (507,788),(543,822),(579,840),(609,865),(637,867),(660,911),(696,944),(706,1010)])),
        ('Landing Road',road([(982,570),(995,614),(979,663),(981,695),(949,721),(925,770),
            (890,811),(882,857),(907,921),(895,960),(915,1010)])),
        ('Split Road',road([(1231,391),(1291,426),(1329,430),(1364,474),(1393,482),
            (1451,475),(1488,455),(1543,471),(1612,446)])),
        ('Quay',road([(982,570),(970,546),(949,511)])),
        ('West Bank',road([(338,627),(311,636),(291,672),(268,677),(262,709),(208,736),(183,780),(201,785)])),
        ('Ford Track',road([(1375,305),(1353,281),(1337,257),(1324,207),(1293,189),(1290,148)])),
    ]
    trail = LineString(curve(TRAIL,spacing=.8))
    if not lake.disjoint(trail):
        raise ValueError("Trail on water")
    residential, buildings = [], []
    channels = unary_union([line.buffer(width/2+2) for _,(line,_,_,width) in streams])
    for (_,x,y),angle,breadth in zip(VILLAGES,[-29,12,-32],[4,3,2]):
        for i in range(-breadth,breadth+1):
            length = 9*(breadth-abs(i)*.5)+rng.uniform(6,20)
            for axis in range(2):
                line = rotate(LineString([(x-length,y+12*i),(x+length,y+12*i)]),
                              angle+90*axis, origin=(x,y)).difference(lake.buffer(3))
                for seg in getattr(line,'geoms',[line]):
                    if seg.length>6: residential.append(seg)
    blocked = unary_union([lake, channels, trail.buffer(2)] + [r.buffer(1.6) for _,r in routes] +
                          [r.buffer(.7) for r in residential])
    for line in residential:
        for d in np.arange(3,line.length-3,6):
            x,y=line.interpolate(d).coords[0]
            vx,vy=line.interpolate(d+1).coords[0]
            angle=math.degrees(math.atan2(vy-y,vx-x))
            for k in (-1,1):
                if rng.random()<.19: continue
                h,w=rng.uniform(1.1,2.4),rng.uniform(.9,2)
                b=rotate(box(x-h,y+3.7*k-w,x+h,y+3.7*k+w),angle,origin=(x,y))
                if blocked.disjoint(b) and all(b.disjoint(o) for o in buildings):
                    buildings.append(b)
    fields=[]
    # Parcels are set back from channels and intersected with the floodplain.
    for x,y,angle,wide,high in [(138,858,-24,7,4),(242,668,-34,7,6),(337,661,-33,6,4),
                             (462,593,-14,6,3),(1017,579,9,5,3),(1360,290,-29,5,3)]:
        for i in range(wide):
            for j in range(high):
                if rng.random()<.22:continue
                a,b=x+(i-wide/2)*27,y+(j-high/2)*20
                poly=rotate(box(a,b,a+25.5,b+18.5),angle,origin=(x,y))
                for old in fields:
                    if poly.intersects(old): break
                else:
                    if poly.disjoint(lake.buffer(2)) and poly.disjoint(channels):
                        fields.append(poly)
    return routes,trail,residential,buildings,fields


def scenery(z,wet,forest,kind):
    """Compute tints in terrain space, with an oblique light from the northwest."""
    rng = np.random.default_rng(77)
    def shade(h,azimuth):
        y,x = np.gradient(h/10)
        t=math.radians(azimuth)
        return (np.sin(t)*y+np.cos(t)*x+.8)/np.sqrt(1.64*(x*x+y*y+1))-.625
    light = .56*shade(z,43)+.27*shade(ndi.gaussian_filter(z,7),64)+.17*shade(ndi.gaussian_filter(z,14),22)
    if kind=="survey":
        tint=np.where(forest[...,None], [196,219,185],[248,244,221]).astype("f")
        tint[z>1100] = [237,229,211]
        rgb = tint+light[...,None]*[41,44,41]
    elif kind=="atlas":
        stops = [300,410,550,715,920,1100,1300,1500]
        ramp = [[186,207,162],[206,223,167],[167,199,140],[157,178,118],
                [214,191,129],[212,157,103],[227,211,178],[255,254,245]]
        tint=np.dstack([np.interp(z,stops,ch) for ch in zip(*ramp)])
        rgb = tint+light[...,None]*[136,119,85]
        rgb += (z-ndi.gaussian_filter(z,32))[...,None]*.14
    else:
        tint = np.dstack([np.interp(z,[300,664,1100,1450],ch)
                           for ch in [(19,23,45,77),(39,54,78,101),(53,72,90,112)]])
        rgb=tint+light[...,None]*[42,48,52]
    if kind=="night":
        edge, base = [42,141,169],[19,93,125]
    elif kind=="atlas":
        edge, base = [76,182,185],[14,105,132]
    else:
        edge, base = [156,210,228],[149,201,223]
    gradient=np.exp(-ndi.distance_transform_edt(wet)/21)[...,None]
    rgb[wet]=(np.array(base)+(np.array(edge)-base)*gradient)[wet]
    return np.ascontiguousarray(np.clip(rgb+rng.normal(size=z.shape)[...,None]*1.25,0,255),dtype=np.uint8)
