"""Ensaio determinístico do leitor do Reel com física simulada, sem captura ou cliques."""
import argparse
import json
import time
from unittest.mock import patch

import numpy as np

import fisch
import fisica


def scene(center, fish, width, height, marker_width, palette, alpha, gradient):
    """O trilho e a barra podem ter a mesma altura. O marcador cruza ambos."""
    bg, rail, fill, line = palette
    frame = np.full((106, 806, 3), bg, dtype=np.uint8)
    rail_h = min(32, height)
    frame[53-rail_h//2:53+rail_h//2, 14:792] = rail
    left = center-width//2
    strip = frame[53-height//2:53+height//2, left:left+width]
    colors = np.clip(fill + np.linspace(-gradient, gradient, height)[:, None, None], 0, 255)
    strip[:] = alpha*colors+(1-alpha)*strip
    if width >= 100:
        for x in (left+19, left+width-21):
            frame[45:61, x:x+3] = bg
    frame[43-height//2:63+height//2, fish-marker_width//2:fish+marker_width//2] = line
    return frame


def rgb_scene(i, kind, rng):
    """RGB sólido, arco-íris, pouco contraste e fundo ondulado, a 90 Hz."""
    x = 403+round(44*np.sin(i*.034))
    width = 2*round(95+74*np.sin(i*.27))
    left = x-width//2
    fish = round(x+120*np.sin(.12*i))
    if i and i % 11 == 0:
        fish = left
    image = np.full((106, 806, 3), [80, 95, 104], float)
    image[37:69, 14:792] = 116
    phase = .28*i+np.arange(width)[:, None]*(6.28/width if kind else 0)+np.arange(3)*2.094
    image[37:69, left:left+width] = 116+(13 if kind == 2 else 98)*np.sin(phase)
    if kind == 3:
        image = .8*image+.2*(np.sin(np.arange(806)[:, None]*.08)*105+115)
    image[26:80, fish-5:fish+5] = [20, 44, 76]
    if kind >= 2:
        image += rng.integers(-5, 6, image.shape, dtype=np.int16)
    return image.astype(np.uint8), x-.5, width, fish-.5


def run_rgb(seed=51, frames=360, rod="general"):
    presets = {"custom:A": dict(rgb=[240]*3, tol=8, end=None, shapes=True)}
    results = {}
    with patch.object(fisch, "CFG", dict(fisch.DEFAULTS, rod=rod, presets=presets)):
        for kind, name in enumerate(("solid", "rainbow", "faint", "texture")):
            rng = np.random.default_rng(seed)
            read = fisch.reel_reader(fisch.PrecisionController())
            times, errors = [], []
            for i in range(frames):
                img, center, width, fish = rgb_scene(i, kind, rng)
                start = time.perf_counter_ns()
                d = read(img, i/90)
                times.append((time.perf_counter_ns()-start)/1e6)
                if d and d["fish_x"] is not None:
                    errors.append((abs(d["bar_c"]-center), abs(d["fish_x"]-fish),
                                   abs(d["bar_r"]-d["bar_l"]+1-width)))
            results[name] = dict(frames=frames, lost=frames-len(errors),
                                 wrong=sum(max(e[:2]) > 5 for e in errors),
                                 max_error=np.max(errors, axis=0).tolist() if errors else None,
                                 median_ms=round(float(np.median(times)), 3),
                                 p95_ms=round(float(np.percentile(times, 95)), 3))
    return results


def boss_scene(i, size=572, effect=True, marker=True, offset=0):
    """Trilho lilás, marcador em degradê e efeitos com posições conhecidas."""
    k = size/572
    h = round(76*k)
    y = h//2 + round(offset*k)
    x = size//2 + round(k*(40*np.sin(.094*i) + (56 if 32 <= i%120 < 65 else 0)))
    half = round(k*(56+29*np.cos(.13*i)))
    left, end = x-half, x+half
    if 75 <= i%120 < 91:
        left += round(.68*half)
    fish = size//2 + round(k*145*np.sin(.17*i))
    if i%29 == 8:
        fish = left
    image = np.full((h, size, 3), [30, 16, 39], np.uint8)
    rail = round(12*k)
    image[y-rail:y+rail, round(10*k):-round(10*k)] = (161, 166, 197)
    pad = round(k*17)
    color = (188, 201, 252)
    if effect:
        phase = i*.25 + np.linspace(0, 5, end-left)[:, None] + np.arange(3)*2.094
        color = 133+107*np.sin(phase)
    image[max(0, y-pad):y+pad, left:end] = color
    if 93 <= i%120 < 105:
        image[y-4:y+4, left:end] = (40, 27, 53)
    if marker:
        m = round(k*22)
        a, b = max(0, y-m), min(h, y+m)
        image[a:b, fish-round(3*k):fish+round(3*k)] = np.linspace(
            (65, 244, 255), (206, 134, 251), 2*m)[a-y+m:b-y+m, None]
    return image, (left+end-1)/2, end-left, fish-.5


def run_boss(rod="general", frames=240):
    presets = {"custom:A": dict(rgb=[240]*3, tol=8, end=None, shapes=True)}
    with patch.object(fisch, "CFG", dict(fisch.DEFAULTS, rod=rod, presets=presets)):
        results = {}
        for size, offset, effect in ((572, -17, False), (572, 0, True), (806, 17, True),
                                     (403, -14, True), (1076, 0, True)):
            read = fisch.reel_reader(fisch.PrecisionController())
            errors, times = [], []
            for i in range(frames):
                img, x, w, fish = boss_scene(i, size, effect, offset=offset)
                start = time.perf_counter_ns()
                d = read(img, i/90)
                times.append((time.perf_counter_ns()-start)/1e6)
                if d and d["fish_x"] is not None:
                    errors.append((abs(d["bar_c"]-x), abs(d["fish_x"]-fish),
                                   abs(d["bar_r"]-d["bar_l"]+1-w)))
            results[f"{size}/{offset}"] = dict(
                frames=frames, lost=frames-len(errors),
                wrong=sum(max(e[:2]) > 5 for e in errors),
                max_error=np.max(errors, axis=0).tolist() if errors else None,
                p95_ms=round(float(np.percentile(times, 95)), 3))
    return results


def run(seed=19, reels=32, frames=100, rod="general"):
    rng = np.random.default_rng(seed)
    model = fisch.DEFAULTS["physics"]
    cfg = dict(fisch.DEFAULTS, rod=rod, precision=True, predictive=True,
               presets={"custom:A":dict(rgb=[240]*3, tol=8, end=None, shapes=True)})
    timings, distance = [], []
    lost = wrong = outside = 0
    with patch.object(fisch, "CFG", cfg):
        for trial in range(reels):
            ctl = fisica.Predictive(model, 1920)
            read = fisch.reel_reader(ctl)
            center, velocity, held = 403., 0., False
            pending = []
            last_good = 0.
            for j in range(frames):
                if j % 10 == 0:
                    palette = rng.integers(0, 256, (4, 3))
                    width = int(rng.choice([36, 56, 92, 150, 230, 356]))
                    height = int(rng.choice([24, 32, 38, 44, 50]))
                    marker = int(rng.choice([4, 6, 8, 12]))
                    alpha = float(rng.choice([.55, .8, 1]))
                    gradient = int(rng.choice([0, 16, 45]))
                t = j/90
                while pending and pending[0][0] <= t:
                    held = pending.pop(0)[1]
                dx, velocity = fisica.advance(model, velocity, held, 1/90)
                center = np.clip(center+dx, 14+width/2, 792-width/2)
                fish = round(403+94*np.sin(4*t+trial)+22*np.sin(16*t))
                x = round(center)
                img = scene(x, fish, width, height, marker, palette, alpha, gradient)
                start = time.perf_counter_ns()
                d = read(img, t)
                timings.append((time.perf_counter_ns()-start)/1e6)
                distance.append(abs(center-fish))
                outside += abs(center-fish) > width/2
                if not d or d["fish_x"] is None:
                    lost += 1
                    if ctl.previous is not None and not ctl.pulsing and t-ctl.previous < .045:
                        cmd = ctl.choose(t, ctl.tracker.width)
                    elif t-last_good >= (.035 if ctl.pulsing else .085):
                        cmd = False
                        ctl.command(t, cmd)
                    else:
                        cmd = ctl.hold
                else:
                    last_good = t
                    err = max(abs(d["bar_c"]-x+.5), abs(d["fish_x"]-fish+.5))
                    wrong += err > 5
                    cmd = ctl.step(d["bar_c"], d["fish_x"], d["bar_r"]-d["bar_l"]+1, t,
                                   partial=d.get("source") == "partial")
                pending.append((t+model["delay"], cmd))
    return dict(frames=len(timings), lost=lost, wrong=wrong,
                centered_px=round(float(np.mean(distance)), 3),
                inside_pct=round(100*(1-outside/len(timings)), 2),
                median_ms=round(float(np.median(timings)), 3),
                p95_ms=round(float(np.percentile(timings, 95)), 3))



def extreme_scene(i, rng, kind=0):
    """Duas cores de brilho igual, pontas arredondadas, inclinação e cortes."""
    y = 56+int(6*np.sin(i*.04))
    x = 402+round(58*np.sin(i*.048))+(75 if 52 <= i%150 < 96 else 0)
    width = 2*round(88+72*np.cos(i*.13))
    left, right = x-width//2, x+width//2
    if 21 <= i%90 < 35:
        left += width//3
    fish = 403+round(186*np.sin(i*.148)+25*np.sin(i*.43))
    marker = 2*(2+(i//5)%13)
    half = 16+i//9%7
    base = np.array([36, 50, 61])
    image = np.full((112, 806, 3), base, np.int16)
    rail = np.array([98, 122, 114])
    image[y-16:y+16, 14:-14] = rail
    phase = i*.46+np.arange(3)*2*np.pi/3
    fill = 111+97*np.sin(phase+np.linspace(0, 3, right-left)[:, None])
    shade = 111+98*np.sin(phase+2)
    if kind == 1:
        fill = .34*fill+.66*rail
        shade = .48*shade+.52*base
    radius = 3+i%9
    for j in range(-half,half):
        cut = int(radius*(max(0, abs(j)-half+radius)/radius)**2)
        image[y+j,left+cut:right-cut] = fill[cut:right-left-cut]
    # Em alguns quadros só resta o símbolo acima da linha.
    length = half+7+i%6
    hidden = kind == 2 and 8 <= i%22 <= 9
    if not hidden:
        for j in range(-length,length):
            p = fish+round(j/length*(i%5-2))
            image[y+j,p-marker//2:p+marker//2] = shade
    if kind == 2:
        for j in range(10):
            r = 2+min(j,9-j)
            image[y-45+j,fish-r:fish+r] = [81, 213, 249]
    if kind == 3:
        image[y-4:y+4, left:right] = base
        image[y-9:y+10, 220:226] = [50, 170, 215]
    image += rng.integers(-3,4,image.shape,dtype=np.int16)
    return image.clip(0,255).astype(np.uint8), (left+right-1)/2, right-left, fish-.5


def run_extreme(seed=19, frames=300, rod="general"):
    presets = {"custom:A": dict(rgb=[240]*3, tol=8, end=None, shapes=True)}
    results = {}
    with patch.object(fisch, "CFG", dict(fisch.DEFAULTS, rod=rod, presets=presets)):
        for kind, name in enumerate(("rounded", "translucent", "icon", "cut")):
            rng = np.random.default_rng(seed)
            read = fisch.reel_reader(fisch.PrecisionController())
            times, errors = [], []
            t = 0.
            for i in range(frames):
                img, center, width, fish = extreme_scene(i, rng, kind)
                t += 1/(24 if i%25 < 3 else 90)
                start = time.perf_counter_ns()
                d = read(img, t)
                times.append((time.perf_counter_ns()-start)/1e6)
                if d and d["fish_x"] is not None:
                    errors.append((abs(d["bar_c"]-center), abs(d["fish_x"]-fish),
                                   abs(d["bar_r"]-d["bar_l"]+1-width)))
            results[name] = dict(frames=frames, lost=frames-len(errors),
                                 wrong=sum(max(e[:2]) > 5 for e in errors),
                                 p95_px=np.round(np.percentile(errors, 95, axis=0),2).tolist() if errors else None,
                                 median_ms=round(float(np.median(times)), 3),
                                 p95_ms=round(float(np.percentile(times, 95)), 3))
    return results



def interference_scene(i, effect, side):
    """Abertura central, viradas, cortes e traços concorrentes de curta duração."""
    t = max(0,i-14)
    center = 403+side*round(31*np.sin(.065*t))
    fish = 403+side*round(129*np.sin(.15*t))
    left, end = center-110, center+110
    a = np.full((106,806,3), [34,36,41], np.uint8)
    a[37:69,14:792] = [92,105,119]
    a[33:73,left:end] = [31,192,134]
    color = (72,57,188)
    if effect in ('classic','skin'):
        a[33:73,left:end] = 240
        color = (67,75,91)
    if effect == 'ruinous':
        a.fill(0)
        a[[37,69],14:792] = 60
        a[33:73,left:end] = (232,43,58)
        color = (66,74,90)
    active = i < 6 or 22 <= i%48 <= 34
    if effect == 'skin' and active:
        color = (250,104,23)
    a[21:85,fish-4:fish+4] = color
    if active:
        x = 403-side*189
        if effect == 'cut':
            a[13:93,x-5:x+5] = 5
        elif effect == 'inside':
            a[35:71,x-3:x+3] = 9
        elif effect in ('classic','skin','ruinous'):
            a[19:87,x-5:x+5] = (67,75,91)
        elif effect == 'duplicate':
            a[21:85,x-4:x+4] = color
        if effect == 'ruinous':
            a[49:57,180:630] = 0
    return a,center-.5,fish-.5


def run_interference(rod="general", frames=120):
    presets = {"custom:A": dict(rgb=[240]*3, tol=8, end=None, shapes=True)}
    results = {}
    with patch.object(fisch, "CFG", dict(fisch.DEFAULTS, rod=rod, presets=presets)):
        for kind in ("clean","cut","inside","duplicate","classic","skin","ruinous"):
            times, lost, wrong, bar = [], 0, 0, 0
            for side in (-1,1):
                read = fisch.reel_reader(fisch.PrecisionController())
                for i in range(frames):
                    img, center, fish = interference_scene(i,kind,side)
                    start = time.perf_counter_ns()
                    d = read(img,i/90)
                    times.append((time.perf_counter_ns()-start)/1e6)
                    if not d or d["fish_x"] is None:
                        lost += 1
                    else:
                        wrong += abs(d["fish_x"]-fish)>5
                        bar += abs(d["bar_c"]-center)>5
            results[kind] = dict(frames=len(times), lost=lost, wrong_fish=int(wrong), wrong_bar=int(bar),
                                 median_ms=round(float(np.median(times)),3),
                                 p95_ms=round(float(np.percentile(times,95)),3))
    return results


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seed", type=int, default=19)
    parser.add_argument("--rod", default="general", choices=["general", "normal", "merlin", "custom:A"])
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument("--boss", action="store_true", help="Testar recortes, empurrões e cortes de barra")
    modes.add_argument("--rgb", action="store_true", help="Trocar cor e largura em cada quadro")
    modes.add_argument("--extreme", action="store_true", help="Testar contornos, inclinação, símbolo, transparência e cortes")
    modes.add_argument("--interference", action="store_true", help="Testar riscos, cortes e marcadores concorrentes")
    args = parser.parse_args()
    if args.interference:
        result = run_interference(args.rod)
    elif args.boss:
        result = run_boss(args.rod)
    else:
        result = (run_extreme if args.extreme else run_rgb if args.rgb else run)(seed=args.seed, rod=args.rod)
    print(json.dumps(result, indent=2))
