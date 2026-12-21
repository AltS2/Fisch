"""Detecção das skins pela geometria, independente da paleta RGB."""
import numpy as np


def _contrast(diff):
    red, green, blue = np.abs(diff).transpose(2, 0, 1)
    return np.maximum(np.maximum(red, green), blue)


def _segments(mask, gap=0):
    xs = np.flatnonzero(mask)
    if not len(xs):
        return []
    return [(int(group[0]), int(group[-1])+1)
            for group in np.split(xs, np.flatnonzero(np.diff(xs) > gap+1)+1)]


def _ruinous(img, predicted=None):
    """Trilho escuro com duas linhas finas. Golpes podem cortar barra e peixe."""
    h, w = img.shape[:2]
    # Localize os dois filetes pela mudança vertical nas áreas descobertas.
    red = img[:, ::5, 0]
    lines = ((red[1:-1] > 24) & (red[1:-1] < 110)
             & (red[:-2] < 23) & (red[2:] < 23))
    ys = np.flatnonzero(lines.sum(1) > w*.092)+1
    if len(ys) != 2 or not .022*w <= ys[1]-ys[0] <= .065*w:
        return None
    y = int(ys.sum()//2)
    size = int(ys[1]-ys[0])
    if y-size < 0 or y+size > h:
        return None
    r, g, b = img[y-size:y+size].transpose(2, 0, 1)
    # Os fragmentos azul-acinzentados acima e abaixo da faixa continuam
    # visíveis mesmo quando o golpe atravessa o centro da linha.
    # Só refine colunas que possam atingir o mínimo de quatro pixels.
    xs = np.flatnonzero((g > r).sum(0, dtype=np.int32) >= 4)
    if not len(xs):
        return None
    rr, gg, bb = r[:, xs], g[:, xs], b[:, xs]
    blue = ((bb > 65) & (bb < 135) & (gg > rr) & (gg < 129)
            & (bb > gg+6) & (bb > rr+12))
    counts = np.zeros(w, dtype=np.int32)
    counts[xs] = blue.sum(0, dtype=np.int32)
    peak = counts.max()
    if peak < size*.28:
        return None
    groups = _segments(counts >= max(4, peak*.22), size//3)
    markers = [(l, rgt) for l, rgt in groups if size*.12 <= rgt-l <= size*.62]
    if not markers:
        return None
    if len(markers) > 1:
        # Cortes no meio ainda deixam duas pontas. Descarte traços que
        # aparecem só acima ou abaixo e use a trajetória para desempatar.
        def both_ends(a, z):
            lo, hi = xs.searchsorted((a, z))
            return blue[:size//2,lo:hi].any() and blue[-(size//2):,lo:hi].any()

        markers = [(a,z) for a,z in markers if both_ends(a,z)]
        if not markers:
            return None
        target = w*.5 if predicted is None else predicted
        markers.sort(key=lambda pair: abs(sum(pair)*.5-target))
    a, z = markers[0]
    inside = slice(size//2, size+size//2)
    # O preenchimento pode mudar de branco para vermelho ou marrom.
    fill = (r[inside] > 38) & ((r[inside] > g[inside]) | (r[inside] > 145))
    runs = _segments(fill.sum(0, dtype=np.int32) >= size*.45, round(size*.8))
    wide = [(l, end) for l, end in runs if size < end-l < w*.85]
    if len(wide) != 1:
        return None
    left, right = wide[0]
    return _styled(left, right, (a+z-1)/2, "ruinous")


def _styled(left, right, fish, style):
    return dict(bar_l=left, bar_r=right-1, bar_c=(left+right-1)/2,
                fish_x=fish, style=style, source="detector")


def _spoon(img):
    h, w = img.shape[:2]
    r, g, b = img.transpose(2, 0, 1)
    ice = ((r >= 187) & (r <= 210) & (g >= 209) & (g <= 231) & (b >= 235))
    counts = ice.sum(0)
    if counts.max() < w*.042:
        return None
    tips = _segments(counts > counts.max()*.8)
    if len(tips) != 1:
        return None
    a, z = tips[0]
    if not 3 <= z-a <= .025*w:
        return None
    fish = (a+z-1)/2
    ys = np.flatnonzero(ice[:, int(fish)])
    if not len(ys):
        return None
    # O cabo fino e a inscrição escura separam as partes claras. Una as
    # partes pela faixa central e procure a ponta afilada junto ao eixo.
    y = int(ys[-1]-round(w*.0385))
    pad = round(w*.019)
    if y < pad or y+pad >= h:
        return None
    strip = img[y-pad:y+pad]
    light = (strip[:, :, 0] > 176) & (strip[:, :, 1] > 176) & (strip[:, :, 2] > 176)
    # O texto branco se mistura com a ponta. Ache o trecho contínuo
    # que interrompe o roxo do trilho, inclusive no interior da inscrição.
    purple = (strip[:, :, 2].astype(np.int16)-strip[:, :, 1] > 42) & (strip[:, :, 1] < 145)
    if np.count_nonzero(purple.sum(0) >= pad//2) < w*.08:
        return None
    runs = _segments(purple.sum(0) < pad//2, 4)
    left, right = max(runs, key=lambda pair: pair[1]-pair[0], default=(0, 0))
    if not .12*w < right-left < .9*w or light[:, left:right].mean() < .4:
        return None
    # O bojo arredondado e o bico triangular avançam além da seção
    # central. Compense a projeção de cada forma pela altura da faixa.
    left = max(0, left-pad//4)
    right = min(w, right+pad)
    return _styled(left, right, fish, "spoon")


def _nearest_tip(tips, predicted, width, rival):
    if not tips or len(tips) > 3:
        return None
    if len(tips) == 1:
        return tips[0]
    anchor = width*.5 if predicted is None else predicted
    if rival is not None:
        moving = [pair for pair in tips if abs((pair[0]+pair[1]-1)*.5-rival) > width*.012]
        if moving:
            tips = moving
    return min(tips, key=lambda pair: abs((pair[0]+pair[1]-1)*.5-anchor))


def _pastel_rail(img, predicted=None, rival=None):
    """Localize o trilho primeiro. O centro do recorte pode estar fora dele."""
    h, w = img.shape[:2]
    r, g, b = img[:, ::7].transpose(2, 0, 1)
    rail = ((b >= 132) & (r > 88) & (g > 94) & (r < 213)
            & (b.astype(np.int16)-r >= 7) & (g < 221))
    rows = rail.sum(1)
    peak = rows.max()
    if peak < w*.045:
        return None
    spans = _segments(rows >= max(w*.043, peak*.56), 1)
    for top, end in spans:
        if not .024*w <= end-top <= .068*w:
            continue
        y = (top+end)//2
        pad = max(3, round((end-top)*.36))
        if y-pad < 0 or y+pad >= h:
            continue
        # O vermelho cresce e o verde decresce ao longo do marcador.
        # Verifique dentro do trilho, mesmo se uma ponta estiver cortada.
        upper, lower = img[[y-pad, y+pad]].astype(np.int16)
        r1, g1, b1 = upper.T
        r2, g2, b2 = lower.T
        line = ((b1 >= 162) & (b2 >= 162) & (g1-r1 >= 16)
                & (r2-r1 >= 19) & (g1-g2 >= 12) & (b2-g2 >= 21)
                & (b1-r1 >= 41))
        tips = [(a, z) for a, z in _segments(line, 1) if 2 <= z-a <= w*.025]
        best = _nearest_tip(tips, predicted, w, rival)
        if best is None:
            continue
        a, z = best
        fish = (a+z-1)/2
        # A barra é mais alta que o trilho. Compare as cores de cada
        # coluna logo dentro e fora das duas bordas horizontais.
        over = max(1, round((end-top)*.10))
        cuts = []
        for pos, inside in ((top-over, upper), (end-1+over, lower)):
            if 0 <= pos < h:
                cuts.append(np.abs(img[pos]-inside).max(1))
        if not cuts:
            continue
        contrast = np.minimum.reduce(cuts)
        # Use o quartil superior para não tratar uma barra larga como fundo.
        index = w*3//4
        baseline = int(np.partition(contrast, index)[index])
        if baseline < 28:
            continue
        control = (contrast < max(18, baseline*.52)) & (np.maximum(upper, lower).max(1) >= 88)
        # Exclua o fundo além do trilho.
        border = max(1, round(w*.009))
        control[:border] = control[-border:] = False
        margin = max(1, round(.004*w))
        control[max(0, a-margin):z+margin] = False
        runs = [(l, u) for l, u in _segments(control, z-a+2*margin+1)
                if .023*w <= u-l < .89*w]
        if len(runs) == 1:
            l, u = runs[0]
            # As quinas arredondadas encurtam apenas as linhas externas.
            # Refine as pontas pela cor interna se o miolo for azul-claro.
            blue = img[y, :, 2]
            bright = blue > int(b1[int(fish)])*.91
            if bright[l:u].mean() > .8 and bright.mean() < .65:
                radius = max(3, round(.012*w))
                while l > max(0, runs[0][0]-radius) and bright[l-1] and not a <= l-1 < z:
                    l -= 1
                while u < min(w, runs[0][1]+radius) and bright[u] and not a <= u < z:
                    u += 1
            # No cruzamento de uma ponta, a posição só é conhecida dentro
            # da largura do traço. Use o centro desse intervalo.
            if z <= l <= z+margin:
                l = round(fish+.5)
            if a-margin <= u <= a:
                u = round(fish+.5)
            result = _styled(l, u, fish, "pastel")
            if len(tips) == 2:
                extra = next(pair for pair in tips if pair != best)
                result.update(competing=True, rival=(sum(extra)-1)*.5)
            return result
    return None


def _pastel_tips(img, predicted=None, rival=None):
    """Fundo e trilho semelhantes. Exija as duas pontas coloridas e o miolo claro."""
    h, w = img.shape[:2]
    r, g, b = img[::2].transpose(2, 0, 1)
    cyan = (r < 129) & (g > 210) & (b > 226)
    violet = (r > 174) & (g < 166) & (b > 224)
    tips = _segments((cyan.sum(0) >= 3) & (violet.sum(0) >= 3), 2)
    best = _nearest_tip(tips, predicted, w, rival)
    if best is None:
        return None
    a, z = best
    if not 3 <= z-a <= w*.025:
        return None
    fish = (a+z-1)/2
    x = int(fish)
    top, bottom = np.flatnonzero(cyan[:, x]), np.flatnonzero(violet[:, x])
    if not len(top) or not len(bottom) or not w*.02 <= bottom[-1]-top[0] <= w*.06:
        return None
    y = int(top[0]+bottom[-1])
    pad = round(w*.014)
    if y < pad or y+pad >= h:
        return None
    band = img[y-pad:y+pad, :, 2]
    bright = (band > 227).sum(0) > pad*1.5
    bright[max(0, a-4):z+4] = False
    bars = [(l, end) for l, end in _segments(bright, z-a+9)
            if .03*w < end-l < .9*w]
    if len(bars) != 1 or (band[pad] > 180).sum() < w*.55:
        return None
    return _styled(*bars[0], fish, "pastel")


def _pastel(img, predicted=None, rival=None):
    return _pastel_rail(img, predicted, rival) or _pastel_tips(img, predicted, rival)


def styled(img, style=None, predicted=None, rival=None):
    """Só prossiga com a assinatura visual completa de cada efeito."""
    h, w = img.shape[:2]
    if h < 32 or w < 120:
        return None
    if style == "ruinous":
        return _ruinous(img, predicted)
    if style == "pastel":
        return _pastel(img, predicted, rival)
    if style == "spoon":
        return _spoon(img)
    sample = img[h//2, ::5]
    if np.count_nonzero(sample[:, 0] < 22) > w*.07:
        result = _ruinous(img)
        if result:
            return result
    if np.count_nonzero(img[::6, ::13, 2] >= 132) >= w*.048:
        result = _pastel(img)
        if result:
            return result
    if np.count_nonzero(sample[:, 1] > 180) > w*.018:
        return _spoon(img)
    return None


def _rails(strong):
    """Segmentos horizontais. Tolera a lacuna de uma linha ou de uma espada."""
    width = strong.shape[1]
    gap = min(56, max(16, width // 18))
    # Descarte cedo as linhas sem nenhum segmento de cinco pixels.
    pairs = strong[:, 1:] & strong[:, :-1]
    runs = pairs[:, :-3] & pairs[:, 2:-1] & strong[:, 4:]
    rows = np.flatnonzero(runs.any(1) & (strong.sum(1) >= max(16, width // 45)))
    lines = []
    for y in rows:
        row = strong[y]
        cuts = np.flatnonzero(row[1:] != row[:-1]) + 1
        if row[0]:
            cuts = np.insert(cuts, 0, 0)
        if row[-1]:
            cuts = np.append(cuts, width)
        left = right = 0
        for a, b in zip(cuts[::2].tolist(), cuts[1::2].tolist()):
            if b - a < 5:
                continue
            if right and (a - right <= 3 or (a - right <= gap and min(b-a, right-left) >= 12)):
                right = b
            else:
                if right - left >= 14:
                    lines.append((int(y)+1, left, right))
                left, right = a, b
        if right - left >= 14:
            lines.append((int(y)+1, left, right))
        if len(lines) > 240:  # Não combinar milhares de bordas de um cenário ruidoso.
            return []
    return lines


def _boxes(strong):
    """Pareia topo e base e separa a barra móvel do trilho mais longo."""
    h, w = strong.shape
    lines = _rails(strong)
    if not lines:
        return []
    y, x1, x2 = np.array(lines).T
    height = y[None, :] - y[:, None]
    i, j = np.nonzero((height >= 15) & (height <= min(90, h-2))
                      & (abs(x1[:, None]-x1) <= 10) & (abs(x2[:, None]-x2) <= 10))
    if not len(i) or len(i) > 900:
        return []
    top, bottom = y[i], y[j]
    left, right = (x1[i]+x1[j])//2, (x2[i]+x2[j])//2
    center = (top+bottom)*.5
    size = bottom-top
    # O trilho pode estar interrompido pela barra, por desenhos ou pelo brilho.
    near = abs(center[:, None]-center) < np.maximum(4, size*.13)[:, None]
    start = np.where(near, left, w).min(1)
    end = np.where(near, right, 0).max(1)
    distance = abs(center[:, None]-y)
    aligned = ((distance >= size[:, None]*.20) & (distance <= size[:, None]*.95)
               & (x2-x1 > max(38, w*.065)))
    start = np.minimum(start, np.where(aligned, x1, w).min(1))
    end = np.maximum(end, np.where(aligned, x2, 0).max(1))
    # Se a barra encostar na ponta do trilho, resta apenas um segmento
    # vizinho. A barra se projeta acima e abaixo desse segmento mais fino.
    shorter = near & (size[None, :] <= size[:, None] - 3)
    at_left = (shorter & (abs(left[None, :]-right[:, None]) <= 8)).any(1)
    at_right = (shorter & (abs(right[None, :]-left[:, None]) <= 8)).any(1)
    valid = ((end-start >= .4*w) & (right-left < .93*(end-start))
             & (right-left >= np.maximum(max(18, w*.025), size*.55))
             & ((left >= start+6) | at_left) & ((right <= end-6) | at_right)
             & (left >= 6) & (right <= w-6))
    return np.stack((left, top, right, bottom, start, end), axis=1)[valid].tolist()


def _marker(edges, box):
    """Procura contornos verticais que atravessam e ultrapassam a barra."""
    left, top, right, bottom, start, end = box
    height = bottom-top
    pad = max(4, height//6)
    strip = edges[max(0, top-pad):bottom+pad]
    inside = edges[top:bottom].sum(0)
    total = strip.sum(0)
    strength = total / len(strip)
    outside = (total-inside) / max(1, len(strip)-height)
    xs = np.flatnonzero((strength > .57) & (inside > height*.56) & (outside > .33)) + 1
    # A linha pode ocultar uma extremidade do trilho.
    xs = xs[(xs > start-18) & (xs < end+18)]
    markers = []
    gaps = np.flatnonzero(np.diff(xs) > max(9, round(height*.31))) + 1
    for group in np.split(xs, gaps):
        if len(group) < 2 or not 4 <= group[-1]-group[0] <= 1.3*height:
            continue
        center = (int(group[0])+int(group[-1])+1)/2
        # Nas pontas, exija duas bordas distintas para descartar a moldura.
        if min(abs(center-x) for x in (left, right, start, end)) < 10 and np.diff(group).max() < 3:
            continue
        markers.append(((strength[group-1]+outside[group-1]).mean(), center))
    return max(markers)[1] if markers else None


def _metallic(rgb, dy):
    """Faixa com reflexo horizontal e base que se funde com o trilho."""
    # Uma crista larga em luminosidade, clara também antes do pico.
    g = rgb[:, ::3, 1]
    peak = g[6:-10]
    ridge = ((peak > g[:-16]+5) & (peak > g[16:]+12)
             & (g[3:-13] > g[16:]+8) & (g[:-16] > 50) & (peak > 65))
    i = int(ridge.sum(1).argmax())
    xs = np.flatnonzero(ridge[i])*3
    if len(xs) < 22:
        return None
    y = i+6
    edges = None
    for group in np.split(xs, np.flatnonzero(np.diff(xs) > 21)+1):
        if len(group) < 22 or len(group)*3 < .78*(group[-1]-group[0]):
            continue
        left, right = int(group[0]), int(group[-1])+1
        if left < 10 or right > rgb.shape[1]-10 or y < 13:
            continue
        # Localize o topo pela transição mais forte. O reflexo fica
        # aproximadamente a 42% da altura, mesmo em outra escala.
        start = max(0, y-35)
        rows = (dy[start:y-9, left:right:3] > 36).mean(1)
        if rows.max() < .75:
            continue
        top = start+int(rows.argmax())+1
        bottom = top+round((y-top)*2.4)
        if bottom+3 >= len(rgb):
            continue
        if edges is None:
            edges = _contrast(rgb[:, 2:] - rgb[:, :-2]) > 18
        sides = edges[top+3:bottom-3].mean(0)
        if min(sides[x-10:x+9].max() for x in (left, right)) < .48:
            continue
        fish = _marker(edges, (left, top, right, bottom, 0, rgb.shape[1]))
        if fish is not None:
            return dict(bar_l=left, bar_r=right-1, bar_c=(left+right-1)/2, fish_x=fish)
    return None


def _strokes(xs, indices, top, bottom, span, w, step, predicted, rival):
    """Separe riscos estreitos das pontas reais antes de medir a largura."""
    l, r = indices[0], indices[-1]
    if (xs[r]-xs[l] < .55*w or abs(top[l]-top[r]) > 1
            or abs(bottom[l]-bottom[r]) > 1):
        return None
    strokes = []
    for i,j in zip(indices[1:-2], indices[2:-1]):
        if (2 <= xs[j]-xs[i] <= min(.035*w, span[i]*step*.44)
                and abs(top[i]-top[j]) <= 1 and abs(bottom[i]-bottom[j]) <= 1
                and abs(top[i]+bottom[i]-top[l]-bottom[l]) <= 2):
            strokes.append((i,j))
    # Só retire um traço extra se outras duas pontas delimitarem a barra.
    if not 2 <= len(strokes) <= 5:
        return None
    # O vão entre dois riscos próximos também tem duas bordas. As
    # bordas internas não formam um terceiro marcador.
    if len(strokes) > 2:
        starts = {i for i,j in strokes}
        ends = {j for i,j in strokes}
        strokes = [(i,j) for i,j in strokes if not (i in ends and j in starts)]
    tall = [(i,j) for i,j in strokes if span[i] >= span[l]*1.36]
    if not tall:
        return None
    target = (xs[l]+xs[r])*.5 if predicted is None else predicted
    def distance(pair):
        x = (xs[pair[0]]+xs[pair[1]]-1)*.5
        # No cruzamento, também projete o efeito já visto. O peso é
        # limitado para que um efeito novo não impeça uma virada real.
        penalty = 0 if rival is None else max(0., w*.025-abs(x-rival))*.85
        return abs(x-target)+penalty

    pair = min(tall, key=distance)
    ignore = []
    for i,j in strokes:
        if (i,j) == pair or i in pair or j in pair:
            continue
        if (i,j) in tall or (span[i] > span[l] and xs[j]-xs[i] < max(4,w*.014)):
            ignore.extend([i,j])
    if not ignore or len(set(indices)-set(ignore)-set(pair)) < 3:
        return None
    # Se ambos têm as mesmas dimensões, a cor conhecida pode ser
    # decisiva numa virada que deixe um rastro na posição anterior.
    twin = any((i,j) != pair and span[i] == span[pair[0]]
               and xs[j]-xs[i] == xs[pair[1]]-xs[pair[0]] for i,j in tall)
    other = next(((int(xs[i])+int(xs[j])-1)*.5 for i,j in tall
                  if i in ignore and j in ignore), None)
    return pair, ignore, twin, other


def _strip_geometry(img, expected, predicted=None, rival=None):
    """Localize trilho, linha e faixa pela variação média entre colunas."""
    h, w = img.shape[:2]
    # A média vertical reduz o ruído sem borrar pontas finas na horizontal.
    # Só examine a altura inteira nas colunas com transição significativa.
    mid = h//2
    radius = min(12, h//9)
    strip = img[mid-radius:mid+radius].sum(0, dtype=np.int32)
    diff = np.abs(strip[1:]-strip[:-1])
    contrast = np.maximum(np.maximum(diff[:, 0], diff[:, 1]), diff[:, 2])
    n = 2*radius
    noise = int(np.partition(contrast[::5], w//10)[w//10])
    limit = max(5*n, 5*noise)
    xs = np.flatnonzero(contrast >= limit)+1
    if len(xs) > 16:
        # Elimine o passo regular do degradê sem exigir que as duas
        # pontas tenham a mesma cor ou transições em sentidos opostos.
        local = np.maximum(contrast[np.maximum(0, xs-2)], contrast[np.minimum(xs, w-2)])
        xs = xs[(contrast[xs-1] >= local+limit//2) | (contrast[xs-1] >= 32*n)]
    if not 5 <= len(xs) <= 48:
        return None
    # Localize primeiro os traços altos. A cor pode mudar até dentro da faixa.
    step = max(1, h//48)
    samples = img[::step]
    delta = _contrast(samples[:, xs].astype(np.int16)-samples[:, xs-1])
    strong = delta >= max(5, min(18, (noise*10)//n+2))
    top = strong.argmax(0)
    bottom = len(samples)-1-strong[::-1].argmax(0)
    span = bottom-top+1
    valid = (span*step < .92*h) & (span*step >= 16) & (strong.sum(0) >= .78*span)
    indices = np.flatnonzero(valid)
    if len(indices) < 4:
        return None
    a, b = sorted(sorted(indices, key=span.__getitem__, reverse=True)[:2])
    competing = None
    if 7 <= len(indices) <= 12:
        competing = _strokes(xs, indices, top, bottom, span, w, step, predicted, rival)
        if competing:
            (a,b), ignored, twin, other = competing
    lo, hi = int(xs[a]), int(xs[b])
    if not (3 <= hi-lo <= min(w*.045, span[a]*step*.48)
            and abs(top[a]-top[b]) <= 1 and abs(bottom[a]-bottom[b]) <= 1):
        return None
    rails = [i for i in indices if top[i] > top[a] and bottom[i] < bottom[a]
             and abs(top[i]+bottom[i]-top[a]-bottom[a]) <= 2 and span[i] >= span[a]*.37]
    if len(rails) < 2:
        return None
    l, r = rails[0], rails[-1]
    start, end = int(xs[l]), int(xs[r])
    if (end-start < w*.55 or not start < lo < hi < end
            or abs(top[l]-top[r]) > 1 or abs(bottom[l]-bottom[r]) > 1
            or (max(abs(strip[start+1]-strip[end-2])) > 36*n
                and np.dot(strip[start]-strip[start-1], strip[end]-strip[end-1]) >= 0)):
        return None
    # Em um arco-íris, os gradientes internos são repetidos. As primeiras
    # descontinuidades após as extremidades do trilho delimitam o controle.
    edges = xs[(xs > start) & (xs < end) & ((xs < lo) | (xs > hi))]
    if competing:
        for i in ignored:
            edges = edges[edges != xs[i]]
    if not len(edges):
        return None
    left, right = int(edges[0]), int(edges[-1])
    partial = False
    if expected is not None:
        # Se uma ponta sumiu, o primeiro gradiente interno não é uma borda.
        for visible in (left, right):
            hidden = round(2*expected+1-visible)
            if (lo-2 <= hidden <= hi+2 and abs(hidden-visible) >= 14
                    and (left == right or abs((left+right-1)/2-expected) > 3)):
                left, right = sorted((min(hi, max(lo, hidden)), visible))
                partial = True
                break
    # Uma segunda linha de contorno do próprio trilho não é a barra.
    if not max(14, w*.017) <= right-left <= .92*(end-start):
        return None
    # Confirme que as pontas atravessam a altura do trilho. Uma seta,
    # decoração curta ou textura isolada não deve arrastar o centro.
    for x in (left, right):
        if lo <= x <= hi:
            continue
        i = xs.searchsorted(x)
        if not valid[i] or top[i] > top[l]+1 or bottom[i] < bottom[l]-1:
            if contrast[x-1] > 40*n:
                return None
            # Contraste fraco: exija a mesma transição nas duas metades.
            y = (int(top[l])+int(bottom[l])+1)*step//2
            size = int(span[l])*step//2
            sides = img[y-size:y+size, x-1:x+1].astype(np.int16)
            if len(sides) != 2*size:
                return None
            outer = max(2, size//2)
            jumps = sides[:, 1]-sides[:, 0]
            jump = (jumps[:outer].mean(0), jumps[-outer:].mean(0))
            if np.dot(*jump) < 36:
                return None
    return dict(bar_l=left, bar_r=right-1, bar_c=(left+right-1)/2,
                fish_x=(lo+hi-1)/2, geometry=True, source="partial" if partial else "geometry",
                competing=bool(competing), twin=bool(competing and twin), rival=other if competing else None,
                rail_top=int(top[l])*step, rail_height=int(span[l])*step, line_width=hi-lo)


def geometry(img, expected=None, half=None, vision=None, stamp=0.):
    """Leia seis bordas verticais coerentes, mesmo sem diferença de altura no trilho."""
    h, w = img.shape[:2]
    if h < 32 or w < 80:
        return None
    fast = _strip_geometry(img, expected, vision.fish.predict(stamp) if vision else None,
                           vision.rival.predict(stamp) if vision and vision.rival.stamp is not None else None)
    if fast:
        return fast
    adaptive = (vision or Silhouette()).read(img, stamp, expected)
    if adaptive:
        return adaptive
    # Compare canais separadamente. Duas cores podem ter o mesmo brilho.
    step = max(2, h//25)
    rgb = img[::step].astype(np.int16)
    contrast = _contrast(rgb[:, 1:] - rgb[:, :-1])
    # Fundo liso permite detectar até contrastes fracos sem seguir texturas.
    threshold = 4 if np.count_nonzero(contrast >= 4) < w else 12
    if threshold == 12 and np.count_nonzero(contrast >= 12) > contrast.size//10:
        # Estime o ruído entre colunas sem deixar os contornos mais fortes
        # dominarem a amostra. Em texturas complexas, use o detector completo.
        sample = contrast[:, ::7].ravel()
        index = int(len(sample)*.98)
        threshold = max(12, int(np.partition(sample, index)[index])*5//4+1)
        if threshold > 80:
            return None
    edges = contrast >= threshold
    support = edges.sum(0)
    xs = np.flatnonzero(support >= max(5, 17//step))
    if not 5 <= len(xs) <= 36:
        return None
    ys = edges[:, xs]
    top = ys.argmax(0)
    bottom = len(rgb)-1-ys[::-1].argmax(0)
    spans = bottom-top+1
    # Recuse cenas com ruído, molduras de tela e vários marcadores concorrentes.
    valid = (support[xs] >= .8*spans) & (spans*step < h*.92)
    if valid.sum() < 5:
        return None
    points = [(int(xs[i])+1, int(top[i]), int(bottom[i])) for i in np.flatnonzero(valid)]
    points.sort(key=lambda p:p[1]-p[2])
    a, b = sorted(points[:2])
    if not (3 <= b[0]-a[0] <= min(w*.045, (a[2]-a[1])*step*.48)
            and abs(a[1]-b[1]) <= 1 and abs(a[2]-b[2]) <= 1):
        return None
    fish = (a[0]+b[0]-1)/2
    height = a[2]-a[1]+1
    # O marcador atravessa a barra e se projeta nos dois lados.
    aligned = sorted((x,t,u) for x,t,u in points[2:]
                     if t > a[1] and u < a[2] and abs(t+u-a[1]-a[2]) <= 2
                     and u-t+1 >= max(5, height*.37))
    if len(aligned) not in (3, 4):
        return None
    start, end = aligned[0][0], aligned[-1][0]
    if end-start < w*.55 or not start < fish < end:
        return None
    if len(aligned) == 4:
        (_, t0, u0), (left, t, u), (right, v, z), (_, t1, u1) = aligned
        if (abs(t-v) > 1 or abs(u-z) > 1 or abs(t0-t1) > 1 or abs(u0-u1) > 1
                or t > t0+1 or u < u0-1 or right-left < max(14, w*.017)):
            return None
        # Uma borda dupla do trilho pode imitar a ponta do controle
        # quando há outros traços tão altos quanto o suposto marcador.
        if (min(left-start, end-right) <= 2
                and any(u-t+1 >= height-1 and not a[0]-4 <= x <= b[0]+4
                        for x, t, u in points[2:])):
            return None
        # As duas partes visíveis do trilho precisam ter aparência compatível.
        row = (a[1]+a[2])//2*step
        if np.max(np.abs(img[row, start+2].astype(int)-img[row, end-3])) > 36:
            return None
    else:
        # Peixe sobre uma ponta. Só complete com a largura recente e a
        # previsão de centro, nunca a partir de uma única linha isolada.
        if expected is None:
            return None
        edge = aligned[1][0]
        width = round(half*2)+1
        left = edge if edge < expected else edge-width
        right = left+width
        if abs((left+right-1)/2-expected) > 5 or min(abs(fish-left),abs(fish-right)) > 16:
            # A largura também pode mudar durante o cruzamento. Exija
            # simetria com a ponta visível dentro da área coberta pela linha.
            hidden = round(2*expected+1-edge)
            if not a[0]-2 <= hidden <= b[0]+2 or abs(hidden-edge) < 14:
                return None
            left, right = sorted((edge, hidden))
        if left < start or right > end:
            return None
    return dict(bar_l=left, bar_r=right-1, bar_c=(left+right-1)/2, fish_x=fish,
                geometry=True, source="partial" if len(aligned)==3 else "geometry")


def detect(img):
    if img.shape[0] < 20 or img.shape[1] < 50:
        return None
    # Uma captura totalmente uniforme não contém marcador nem barra.
    if not np.any(img[::4, 1:] != img[::4, :-1]):
        return None
    simple = geometry(img)
    if simple:
        return simple
    rgb = img.astype(np.int16)
    dy = _contrast(rgb[2:] - rgb[:-2])
    metallic = _metallic(rgb, dy)
    if metallic is not None:
        return metallic
    edges = None
    # O segundo contraste separa decorações que se fundem com a barra.
    for threshold in (22, 50):
        strong = dy > threshold
        boxes = _boxes(strong)
        if not boxes:
            continue
        if edges is None:
            edges = _contrast(rgb[:, 2:] - rgb[:, :-2]) > 18
        candidates = []
        for box in boxes:
            left, top, right, bottom = box[:4]
            support = min(edges[top+2:bottom-2, x-6:x+5].mean(0).max() for x in (left, right))
            if support < .55:
                continue
            strength = min(strong[y-1, left:right].mean() for y in (top, bottom))
            if strength < .56:
                continue
            score = 10*strength + 4*support + min(1, (right-left)/200) + min(2, (bottom-top)/18)
            candidates.append((score, box))
        for _, box in sorted(candidates, reverse=True)[:8]:
            fish = _marker(edges, box)
            if fish is not None:
                left, _, right = box[:3]
                return dict(bar_l=left, bar_r=right-1, bar_c=(left+right-1)/2, fish_x=fish)
    return None


def recolored(band, left, right, expected, tolerance, half, partial):
    """Procure duas bordas verticais mesmo com outra cor e sem trilho visível."""
    h, w = band.shape[:2]
    mid = band[h//4:h-h//4:3].astype(np.int16)
    # Uma mudança em qualquer canal conta, inclusive com brilho constante.
    edges = np.flatnonzero((_contrast(np.diff(mid, axis=1)) >= 18).mean(0) >= .75) + 1
    edges = edges[(edges < left) | (edges > right+1)]
    if not len(edges):
        return None
    fish = (left+right)/2
    span = min(tolerance+4, 32)

    def nearest(target):
        x = int(edges[np.argmin(abs(edges-target))])
        return x if abs(x-target) <= span else None

    l, end = nearest(expected-half), nearest(expected+half+1)
    source = "edges"
    # Se a largura mudou de uma vez, busque um novo par em torno do
    # centro previsto. Num degradê, as duas pontas podem ter cores
    # independentes. Confira também o fundo imediatamente externo.
    if (l is None or end is None or abs(end-l-(2*half+1)) > max(6, half*.35)
            or abs((l+end-1)/2-expected) > tolerance):
        if 2 <= len(edges) <= 32:
            delta = mid[:, edges].mean(0) - mid[:, edges-1].mean(0)
            outer_l = mid[:, edges-1].mean(0)
            outer_r = mid[:, edges].mean(0)
            same_background = np.abs(outer_l[:, None]-outer_r).max(2) <= 15
            widths = edges[None, :] - edges[:, None]
            error = abs(edges[:, None] + (widths-1)/2 - expected)
            pairs = ((widths >= 10) & (widths <= w*.92)
                     & (error <= np.minimum(min(tolerance, 12), widths*.25))
                     & (((delta @ delta.T) < 0) | same_background))
            if pairs.any():
                cost = error + .01*abs(widths-(2*half+1))
                i, j = np.unravel_index(np.where(pairs, cost, np.inf).argmin(), pairs.shape)
                l, end = int(edges[i]), int(edges[j])
                source = "resize"
    # Em uma troca de tamanho, o marcador pode ocultar a nova ponta.
    # Só infira essa ponta se uma única borda refletida cair no marcador.
    if partial and (l is None or end is None) and len(edges) <= 32:
        mirrors = np.rint(2*expected+1-edges).astype(int)
        candidates = np.flatnonzero((mirrors >= left-4) & (mirrors <= right+5)
                                    & (abs(edges-mirrors) <= w*.92))
        if len(candidates) == 1:
            k = candidates[0]
            l, end = sorted((int(edges[k]), int(mirrors[k])))
            source = "partial"
    if l is None or end is None:
        # O peixe pode cobrir exatamente uma ponta.
        if not partial or (l is None and end is None):
            return None
        width = round(2*half+1)
        missing = end-width if l is None else l+width
        if not left-5 <= missing <= right+6:
            return None
        l, end = (missing, end) if l is None else (l, missing)
        source = "partial"
    center = (l+end-1)/2
    if (not 0 <= l < end <= w or end-l < 10 or abs(center-expected) > tolerance
            or (source == "edges" and abs(end-l-(2*half+1)) > max(6, half*.35))):
        return None
    # O cenário precisa mudar acima e abaixo da faixa, fora do marcador.
    xs = np.arange(l, end)
    xs = xs[(xs < left) | (xs > right)]
    if len(xs) < 5:
        return None
    fill = mid[:, xs].mean(0)
    for rim in (band[:3], band[-3:]):
        if (np.abs(rim[:, xs].mean(0)-fill).max(1) >= 15).mean() < .65:
            return None
    return dict(bar_l=l, bar_r=end-1, bar_c=center, fish_x=fish, source=source)


class Tracker:
    """Memória de três recortes verticais, limitada ao reel atual."""
    def __init__(self, model=None, screen=1920, shapes=True):
        self.shapes = shapes
        self.vision = Silhouette()
        self.use_silhouette = False
        self.color_lock = False
        self.geometric = False
        self.candidate = None
        self.style = None
        self.marker = None
        self.alert_until = -1.
        self.last = None
        self.speed = 0.
        self.model = model
        self.scale = screen / model["screen"] if model else 1.

    @staticmethod
    def _features(image):
        # Amostrar linhas reduz o custo da busca após encolhimento.
        r, g, b = image[::4].transpose(2, 1, 0)
        # A mesma luminância pode esconder uma transição de matiz.
        red = r.astype(np.int16)
        return np.concatenate(((red+g+b)//3, (red-g)//2, (red-b)//2), axis=1)

    @staticmethod
    def _match(frame, patch, low, high, expected):
        radius = len(patch)//2
        low = max(radius, int(low))
        high = min(len(frame)-radius, int(high)+1)
        if low >= high:
            return None
        # Uma região uniforme não identifica um objeto, mesmo com erro zero.
        contrast = np.abs(patch - patch.mean(axis=0)).mean()
        if contrast < 2:
            return None
        loss = np.zeros(high-low, dtype=float)
        for j, column in enumerate(patch, -radius):
            loss += np.abs(frame[low+j:high+j] - column).sum(axis=1)
        loss /= patch.size
        i = int(np.argmin(loss + .015 * np.abs(np.arange(low, high)-expected)))
        return low+i if loss[i] < .75*contrast else None

    def _locate(self, frame, now, expected, tolerance, fish):
        # Correspondência local de blocos entre quadros. Após um salto ou
        # mudança de largura, procure novamente em toda a metade do trilho.
        def locate(edge, patch, lo, hi, default):
            x = edge.predict(now)
            if x is not None and edge.speed:
                radius = max(9, tolerance)
                local = self._match(frame, patch, max(lo,x-radius), min(hi,x+radius), x)
                if local is not None:
                    return local
            return self._match(frame, patch, lo, hi, default)
        left = locate(self.vision.left, self.left, 0, expected-5, expected-self.half)
        right = locate(self.vision.right, self.right, expected+5, len(frame), expected+self.half)
        # Um marcador largo pode cobrir o preenchimento inteiro e deixar
        # apenas o contorno externo da barra visível.
        for offset, outer_l, outer_r in self.outlines:
            if left is None:
                outer = self._match(frame, outer_l, 0, expected-offset-5, expected-self.half-offset)
                if outer is not None and outer < fish-8:
                    left = outer+offset
            if right is None:
                outer = self._match(frame, outer_r, expected+offset+5, len(frame), expected+self.half+offset)
                if outer is not None and outer > fish+8:
                    right = outer-offset
        if (left is not None and right is not None and right-left >= 9
                and abs((left+right)/2-expected) <= tolerance):
            return dict(bar_l=left, bar_r=right, bar_c=(left+right)/2, fish_x=fish,
                        source="edges")
        # Uma seta pode ocultar uma borda. Só recupere com a outra visível
        # e o marcador próximo à posição prevista da borda ausente.
        # Se o ícone cobre quase a barra inteira, a passagem pode demorar
        # mais. Ainda exija uma ponta e o marcador em cada captura.
        if not self.geometric and now - self.confirmed <= (.85 if self.half < 20 else .46):
            for edge, side in ((left, 1), (right, -1)):
                if edge is None:
                    continue
                center = edge + side*self.half
                if (abs(center-expected) <= tolerance and abs(fish-center-side*self.half) <= 24
                        and (now-self.confirmed <= .30 or self.half < 20 or abs(fish-center) <= self.half+4)):
                    return dict(bar_l=int(center-self.half), bar_r=int(center+self.half),
                                bar_c=center, fish_x=fish, source="partial")
                # Quando a largura muda de uma vez, a borda visível limita
                # a largura nova apenas se o outro lado coincide com o peixe.
                half = (expected-edge)*side
                if now-self.confirmed <= .060 and 8 <= half and abs(half-self.half) > 6 and abs(fish-expected-side*half) < 25:
                    return dict(bar_l=round(expected-half), bar_r=round(expected+half),
                                bar_c=expected, fish_x=fish, source="partial")
        return None

    def read(self, image, now, detect, recover=None, primary=None):
        if image is None:
            return None
        if self.last is not None and self.shape != image.shape:
            self.vision = Silhouette()
            self.marker = self.candidate = None
        dt = now-self.last if self.last is not None else 0.
        active = 0 < dt < .12 and self.shape == image.shape
        frame = d = marker = None
        if active:
            expected = self.center + self.speed*dt
            accel = max(self.model["left"], self.model["right"])*self.scale if self.model else 5000
            tolerance = 6 + 350*dt + .5*accel*dt*dt
        direct = False
        # Não deixe o modelo antigo esconder um empurrão real. Uma segunda
        # leitura independente confirma a nova posição em vez de esperar 120 ms.
        candidate, self.candidate = self.candidate, None
        if active and candidate is not None:
            stamp, center, width = candidate
            fresh = detect(image)
            if (now-stamp <= .060 and fresh and fresh["fish_x"] is not None
                    and abs(fresh["bar_c"]-center) <= tolerance
                    and abs(fresh["bar_r"]-fresh["bar_l"]-width) <= max(12, width*.28)):
                d = fresh
                active = False
        if active and self.style:
            d = styled(image, self.style, self.vision.fish.predict(now), self.vision.rival.predict(now))
        if active and self.geometric and d is None:
            prior = expected if now-self.confirmed <= .15 else None
            if self.use_silhouette:
                d = self.vision.read(image, now, prior)
            if d is None:
                d = geometry(image, prior, self.half, self.vision, now)
        if self.shapes and (d is None or not active):
            frame = self._features(image)
            if active:
                reach = 22 + 2400*dt
                if primary and self.color_lock:
                    d = primary(image)
                    direct = bool(d and abs(d["bar_c"]-expected)<=tolerance)
                    if not direct:
                        d = None
            if active and not direct and self.marker is not None:
                prior = self.vision.fish.predict(now)
                target = self.fish if prior is None else prior
                marker = self._match(frame, self.marker, self.fish-reach, self.fish+reach, target)
                if marker is not None:
                    d = self._locate(frame, now, expected, tolerance, marker)
        if d is None:
            d = detect(image)
            if primary and d and not d.get("style") and d["fish_x"] is not None:
                colored = primary(image)
                direct = bool(colored and abs(colored["bar_c"]-d["bar_c"]) <= 4
                              and abs(colored["fish_x"]-d["fish_x"]) <= 4)
                if direct:
                    d = colored
        # Uma cor conhecida também pode pertencer ao efeito. Só substitua
        # a leitura quando houver dois traços e um trilho confirmado.
        if (not self.geometric and d and d["fish_x"] is not None and not d.get("style")
                and not d.get("geometry") and (self.shapes or recover)
                and image.shape[0] >= 32 and image.shape[1] >= 140):
            target = self.vision.fish.predict(now) if active else None
            origin = target if target is not None else image.shape[1]*.5
            if abs(d["fish_x"]-origin) > image.shape[1]*(.032 if active else .015):
                alt = _strip_geometry(image, expected if active else None, target)
                if (alt and alt["competing"] and abs(alt["fish_x"]-origin)+5 < abs(d["fish_x"]-origin)
                        and abs(alt["bar_c"]-d["bar_c"]) < 10):
                    y = alt["rail_top"]+alt["rail_height"]//2
                    known = image[y,round(d["fish_x"])].astype(np.int16)
                    competing = image[y,round(alt["fish_x"])]
                    if not (active and alt["twin"] and max(abs(known-competing)) > 4):
                        d, direct = alt, False
        if d and d.get("style"):
            direct = True
        elif active and recover and not (d and (d.get("geometry") or d.get("alert") or d.get("wishkeeper"))):
            # A memória pode confundir a borda com o marcador ao cruzá-lo.
            if (d is None or d["fish_x"] is None or d.get("source") == "partial"
                    or abs(d["bar_c"]-expected) > tolerance
                    or min(abs(d["fish_x"]-d[k]) for k in ("bar_l", "bar_r")) < 20):
                d = recover(image, expected, tolerance, self.half, now-self.confirmed <= .120) or d
        if d is None or d["fish_x"] is None:
            return d
        # Encontre um segundo candidato quando a memória e a geometria
        # discordam. Exija confirmação independente antes de trocar de alvo.
        if active and d.get("source") == "edges" and self.shapes:
            prior = self.vision.fish.predict(now)
            if (prior is not None and abs(d["fish_x"]-prior) > 18+dt*840
                    or abs(d["bar_r"]-d["bar_l"]-2*self.half) > max(10,self.half*.25)):
                fresh = self.vision.read(image, now, expected)
                if (fresh and fresh["confidence"] >= .8
                        and (abs(fresh["fish_x"]-d["fish_x"]) <= 6
                             or abs(fresh["bar_r"]-fresh["bar_l"]-2*self.half) < max(10,self.half*.3))):
                    d = fresh
        if active and (d.get("wishkeeper") or d.get("style") == "spoon") and now-self.confirmed <= .085:
            # A linha e seu halo podem alargar ou encobrir uma ponta.
            # Exija uma ponta oposta estável antes de descontar o halo.
            side = 1 if d["fish_x"] > expected else -1
            near, far = (d["bar_r"], d["bar_l"]) if side > 0 else (d["bar_l"], d["bar_r"])
            center = far + side*self.half
            if (abs(near-d["fish_x"]) <= 26 and 3 < abs(abs(near-far)-2*self.half) <= 26
                    and abs(center-expected) < 4 and abs(center-expected) < abs(d["bar_c"]-expected)):
                d = dict(d, bar_c=center, bar_l=int(center-self.half),
                         bar_r=int(center+self.half), source="partial")
        if active and abs(d["bar_c"]-expected) > tolerance:
            if ((d.get("icon_only") or (d.get("confidence", 0) >= .78 and d.get("source") != "partial"))
                    and abs(d["bar_c"]-expected) <= .13*image.shape[1]):
                active = False
            elif (self.style and self.style == d.get("style")
                    and (abs(d["bar_c"]-self.center) <= .15*image.shape[1]
                         or (abs(d["fish_x"]-d["bar_c"]) <= 3
                             and abs(d["bar_c"]-image.shape[1]/2) <= .02*image.shape[1]
                             and d["bar_r"]-d["bar_l"] > self.half*3))
                    and d.get("source") != "partial"):
                # O marcador e o trilho desta skin foram medidos de novo.
                # A perda de um pedaço altera o centro sem acelerar a barra.
                active = False
            else:
                if d.get("source") != "partial":
                    self.candidate = (now, d["bar_c"], d["bar_r"]-d["bar_l"])
                return None
        self.use_silhouette = "marker_width" in d
        self.style = d.get("style")
        self.geometric = bool(d.get("geometry"))
        if self.geometric:
            if self.shapes and d["source"] != "partial" and (not active or self.marker is None):
                # Aprenda também as bordas, para cruzamentos ou contornos incompletos.
                if frame is None:
                    frame = self._features(image)
                d.pop("source")
            self.color_lock = False
            direct = True
        # O contorno do peixe pode imitar uma ponta. Preserve a largura
        # somente se a ponta oposta confirmar o centro previsto.
        if active and self.shapes and not direct and d.get("source") != "partial":
            side = 1 if d["fish_x"] > expected else -1
            near, far = (d["bar_r"], d["bar_l"]) if side > 0 else (d["bar_l"], d["bar_r"])
            center = far + side*self.half
            change = abs(abs(near-far)-2*self.half)
            if (0 < change <= 16 and abs(near-d["fish_x"]) <= 17
                    and ((abs(near-far) > 2*self.half and abs(near-d["fish_x"]) <= 7)
                         or ("source" not in d and change >= 8))
                    and abs(center-expected) <= 4 and now-self.confirmed <= .46):
                d = dict(d, bar_c=center, bar_l=int(center-self.half),
                         bar_r=int(center+self.half), source="partial")
        if "source" not in d:
            # Redetectar a barra não deve trocar um marcador ainda visível
            # por uma decoração distante. Sem correspondência, aceite a virada.
            if (not direct and active and self.shapes and self.marker is not None
                    and marker is None and abs(d["fish_x"]-self.fish) > reach):
                # O preenchimento ao redor da linha também pode ter mudado.
                marker = self._match(frame, self.marker[2:-2], self.fish-reach, self.fish+reach, self.fish)
            if not direct and marker is not None and abs(d["fish_x"]-marker) > reach:
                d = dict(d, fish_x=marker)
            # Não reaprenda uma borda enquanto o marcador a encobre.
            l, r, f = d["bar_l"], d["bar_r"], round(d["fish_x"])
            if self.shapes and (not active or min(abs(l-f), abs(r-f)) > 25):
                if min(l, f, len(frame)-1-r, len(frame)-1-f) < 7:
                    return d
                self.left = frame[l-4:l+5].copy()
                self.right = frame[r-4:r+5].copy()
                self.outlines = [(k, frame[l-k-1:l-k+2].copy(), frame[r+k-1:r+k+2].copy())
                                 for k in (9, 6) if l > k and r+k+1 < len(frame)]
                thickness = d.get("marker_width", d.get("line_width", 8))
                radius = min(24, max(4, round(thickness/2)+3),
                             f, len(frame)-1-f)
                self.marker = frame[f-radius:f+radius+1].copy()
            self.color_lock = direct and not self.geometric
            d = dict(d, source="geometry" if self.geometric else "detector")
        if not active:
            self.alert_until = -1.
        if d.get("alert"):
            self.alert_until = now + .60
        # Ao cruzar a ponta na troca de cor, o contorno do peixe pode ser
        # confundido com a borda. Preserve a largura só com a outra ponta
        # estável e se a reconstrução melhorar a previsão de movimento.
        if active and now <= self.alert_until and now-self.confirmed <= .085:
            side = 1 if d["fish_x"] > expected else -1
            near, far = (d["bar_r"], d["bar_l"]) if side > 0 else (d["bar_l"], d["bar_r"])
            center = far + side*self.half
            width_delta = abs((d["bar_r"]-d["bar_l"])-2*self.half)
            if (abs(near-d["fish_x"]) <= 12 and 2 <= width_delta <= 16
                    and abs(center-expected)+1 < abs(d["bar_c"]-expected)):
                d = dict(d, bar_c=center, bar_l=int(center-self.half),
                         bar_r=int(center+self.half), source="partial")
        if "rail_top" in d and d["source"] != "partial":
            self.vision._symbol(image, d["rail_top"], d["rail_height"], now, d["fish_x"])
        self.vision.learn(d, now)
        if d["source"] != "partial":
            self.confirmed = now
        if active:
            instant = (d["bar_c"]-self.center)/dt
            # Um corte de um só lado muda o centro, não a velocidade física.
            delta_width = abs(d["bar_r"]-d["bar_l"]-2*self.half)
            if abs(delta_width-2*abs(d["bar_c"]-self.center)) > 3 or delta_width < 8:
                self.speed += dt/(dt+.035)*(instant-self.speed)
        else:
            self.speed = 0.
        self.center, self.fish = d["bar_c"], d["fish_x"]
        self.half = (d["bar_r"]-d["bar_l"])/2
        self.last, self.shape = now, image.shape
        return d


class Landmark:
    """Posição e velocidade horizontais de uma ponta ou do marcador."""
    def __init__(self):
        self.stamp = None
        self.speed = self.quality = 0.

    def predict(self, now):
        if self.stamp is None or not 0 < now-self.stamp < .12:
            return None
        return self.x + self.speed * min(.035, now-self.stamp)

    def update(self, x, now, confidence, limit):
        expected = self.predict(now)
        if expected is None or abs(x-expected) > limit:
            self.speed = 0.
        else:
            dt = now-self.stamp
            v = (x-self.x)/max(.004, dt)
            gain = .85 if v*self.speed < 0 else .52
            self.speed += gain*confidence*(v-self.speed)
        self.x, self.stamp, self.quality = x, now, confidence


class Silhouette:
    """Contornos do trilho e objetos que o cruzam. Não depende de uma paleta."""
    def __init__(self):
        self.left, self.right, self.fish = Landmark(), Landmark(), Landmark()
        self.rival = Landmark()
        self.icon = None
        self.last_line = None
        self.shape = self.buffer = None

    def _symbol(self, image, top, height, now, fish):
        # Aprenda a posição relativa do ícone somente junto de uma linha real.
        # Sem linha, a referência expira sem renovar a própria validade.
        if fish is None and (self.icon is None or now-self.last_line > .09):
            return None
        h, w = image.shape[:2]
        row = top-round(.76*height)
        if row < 3 or row+3 > h:
            return None
        anchor = fish if fish is not None else self.fish.predict(now)
        if anchor is None:
            return None
        radius = round(height*.75) if fish is not None else round(w*.16)
        a, b = max(0, round(anchor)-radius), min(w, round(anchor)+radius)
        band = image[row-2:row+3, a:b].astype(np.int16)
        if band.shape[1] < 10:
            return None
        # Um símbolo isolado deve contrastar com o fundo nos dois lados.
        if fish is not None and np.max(abs(band[2]-band[2,0])) < 16:
            return None
        profile = band.mean(0)
        if np.max(abs(profile[0]-profile[-1])) > 32:
            return None
        runs = _segments(np.max(abs(profile-profile[0]), axis=1) > 24, 1)
        if len(runs) != 1:
            return None
        lo, hi = runs[0]
        center = a+(lo+hi-1)*.5
        if not 3 <= hi-lo <= height or lo < 2 or hi > len(profile)-2:
            return None
        if fish is not None:
            if abs(center-fish) < .45*height:
                self.icon = center-fish, hi-lo
                self.last_line = now
        elif abs(hi-lo-self.icon[1]) < max(3, self.icon[1]*.35):
            return center-self.icon[0]
        return None

    def read(self, image, now, expected=None):
        h, w = image.shape[:2]
        if h < 40 or w < 140:
            return None
        if image.shape != self.shape:
            if self.shape is not None:
                self.__init__()
            self.shape = image.shape
            self.buffer = np.empty((4,w,3), dtype=np.int16)
        # As duas laterais do trilho mudam de cor na mesma altura.
        k = max(3, w//11)
        flanks = image[:, [k, w-k-1]].astype(np.int16)
        changes = _contrast(np.diff(flanks, axis=0))
        boundaries = np.flatnonzero((changes[:,0] > 12) & (changes[:,1] > 12))+1
        if not 2 <= len(boundaries) <= 8:
            return None
        top, bottom = max(((int(a),int(b)) for a in boundaries for b in boundaries
                           if .018*w <= b-a <= min(.08*w, .64*h)),
                          key=lambda pair: min(changes[pair[0]-1].min(), changes[pair[1]-1].min()),
                          default=(0,0))
        size = bottom-top
        if size < 12 or top < 3 or bottom+3 > h:
            return None
        mid = (top+bottom)//2
        rail = flanks[mid]
        if np.max(abs(rail[0]-rail[1])) > 20:
            return None
        # Compare o traço acima e abaixo. Uma linha inclinada desloca as
        # duas metades em direções opostas, sem deslocar seu centro.
        pred = self.fish.predict(now)
        best = None
        for frac in (.20, .30, .10, .04):
            pad = max(1, round(size*frac))
            if top-pad < 0 or bottom+pad > h:
                continue
            pair = image[[top-pad, bottom+pad-1]].astype(np.int16)
            delta = _contrast(pair-pair[:, k:k+1])
            runs = [_segments(row > 12, 1) for row in delta]
            if any(len(group) > 4 for group in runs):
                continue
            for a,b in runs[0]:
                if not 2 <= b-a <= 1.05*size:
                    continue
                for c,d in runs[1]:
                    if abs(d-c-b+a) > max(3,(b-a)*.3) or abs(a-c) > .4*size:
                        continue
                    x = (a+b+c+d-2)/4
                    if min(x, w-x) < .035*w:
                        continue
                    distance = abs(x-pred) if pred is not None else abs(x-w*.5) if len(runs[0]) > 1 else 0
                    # Concordância entre as projeções e o movimento recente.
                    score = 1-abs(d-c-b+a)/size-.18*min(1,distance/(size*2))
                    if best is None or score > best[0]:
                        best = score, x, (b-a+d-c)/2, (c-a+d-b)/2/(size+2*pad-1)
            if best is not None and best[0] >= .78:
                break
        rescue = None
        if best is None or (pred is not None and abs(best[1]-pred) > size*2):
            rescue = self._symbol(image, top, size, now, None)
        if rescue is not None and best is not None and abs(rescue-best[1]) < 4:
            rescue = None
        if best is None or rescue is not None:
            fish = rescue
            if fish is None:
                return None
            confidence, thickness, slope = .55, 0, 0
        else:
            confidence, fish, thickness, slope = best
        # Quatro fatias atravessam as pontas, evitando um corte central.
        # Luminosidade, saturação e diferenças de canais preservam contrastes
        # cromáticos mesmo quando a média RGB é igual à do trilho.
        p, q = max(2,round(size*.17)), max(3,round(size*.27))
        ys = (mid-q, mid-p, mid+p-1, mid+q-1)
        band = self.buffer
        for j,row in enumerate(ys):
            band[j] = image[row]
        diff = band - ((rail[0]+rail[1])//2)
        r,g,b = diff.transpose(2,0,1)
        chroma = np.maximum(abs(r-g),abs(g-b))
        bright = abs(r+2*g+b)
        mask = (chroma > 14) | (bright > 34)
        if thickness:
            for j,row in enumerate(ys):
                point = fish+slope*(row-mid+.5)
                mask[j, max(0,round(point-thickness/2)):round(point+thickness/2)+1] = False
        solid = mask.sum(0) >= 3
        # Recorte os limites externos do trilho. Recuse fundo complexo.
        allowed = max(3, round(w*.04))
        solid[:allowed] = solid[-allowed:] = False
        segments = _segments(solid, 2)
        if not 1 <= len(segments) <= 6:
            return None
        regions = []
        for a,b in segments:
            if regions and thickness and abs((regions[-1][1]+a-1)*.5-fish) < 4 and a-regions[-1][1] <= thickness+6:
                regions[-1][1] = b
            else:
                regions.append([a,b])
        candidates = []
        for left, end in regions:
            if end-left < max(10,w*.013) or left <= allowed or end >= w-allowed:
                continue
            # Suporte simultâneo nas duas metades rejeita adereços curtos.
            span = end-left
            support = solid[left:end].sum()/max(1, span-(thickness if left<fish<end else 0))
            if support < .65:
                continue
            cost = 0.
            for edge, point in ((self.left,left),(self.right,end-1)):
                prior = edge.predict(now)
                if prior is not None:
                    cost += min(1, abs(prior-point)/size)*edge.quality
            candidates.append((min(1,support)+min(1,span/size)-.21*cost, left,end))
        if not candidates:
            return None
        _, left, end = max(candidates)
        # No cenário ornamentado, a cor varia também fora do controle.
        # Nesse caso prefira o detector de caixas e contornos completos.
        if sum(b-a for a,b in regions if (a,b) != (left,end)) > size*.55:
            return None
        if thickness:
            # O traço tem de atravessar o trilho. Riscos decorativos fora
            # dele não podem se passar por um peixe só por estarem alinhados.
            hits = 0
            for j,row in enumerate(ys):
                center = fish+slope*(row-mid+.5)
                for x in (round(center-thickness/2),round(center+thickness/2)):
                    if 2 <= x < w-2:
                        hits += int(np.max(abs(band[j,x-2]-band[j,x+2])) >= 9)
            if hits < 3:
                return None
        partial = not thickness
        if thickness and min(abs(fish-left),abs(fish-end)) <= thickness/2+2:
            if expected is None:
                return None
            far = end if fish < expected else left
            hidden = round(2*expected+1-far)
            if abs(hidden-fish) <= thickness/2+6:
                left, end = sorted((far,hidden))
                partial = True
        if end-left < 10 or left < 0 or end > w:
            return None
        if thickness:
            self._symbol(image, top, size, now, fish)
        return dict(bar_l=left, bar_r=end-1, bar_c=(left+end-1)*.5, fish_x=fish,
                    geometry=True, source="partial" if partial else "silhouette",
                    marker_width=thickness, icon_only=not thickness, confidence=float(confidence))

    def learn(self, reading, now):
        if reading.get("rival") is not None:
            self.rival.update(reading["rival"], now, 1., 35)
        elif self.rival.stamp is not None and now-self.rival.stamp > .045:
            self.rival.stamp = None
        if reading.get("source") != "partial":
            for edge,key in ((self.left,"bar_l"),(self.right,"bar_r")):
                edge.update(reading[key], now, reading.get("confidence",1.), 32)
        # Uma ponta coberta não apaga o movimento da linha ainda visível.
        # Se os traços se fundiram por um instante, não aprenda a
        # velocidade do efeito como uma frenagem do peixe.
        if (self.rival.stamp is not None and not reading.get("competing")
                and now-self.rival.stamp < .035
                and abs(reading["fish_x"]-self.rival.x) < 6):
            return
        if reading.get("source") != "partial" or reading.get("line_width"):
            self.fish.update(reading["fish_x"], now, reading.get("confidence",1.), 80)
