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


def _ruinous(img):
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
    blue = (b > 65) & (b < 135) & (g > r) & (g < 129) & (b > g+6) & (b > r+12)
    counts = blue.sum(0)
    peak = counts.max()
    if peak < size*.28:
        return None
    groups = _segments(counts >= max(4, peak*.22), size//3)
    markers = [(l, rgt) for l, rgt in groups if size*.12 <= rgt-l <= size*.62]
    if len(markers) != 1:
        return None
    a, z = markers[0]
    inside = slice(size//2, size+size//2)
    # O preenchimento pode mudar de branco para vermelho ou marrom.
    fill = (r[inside] > 38) & ((r[inside] > g[inside]) | (r[inside] > 145)) & ~blue[inside]
    runs = _segments(fill.sum(0) >= size*.45, round(size*.8))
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


def _pastel_rail(img):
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
        if len(tips) != 1:
            continue
        a, z = tips[0]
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
            return _styled(l, u, fish, "pastel")
    return None


def _pastel_tips(img):
    """Fundo e trilho semelhantes. Exija as duas pontas coloridas e o miolo claro."""
    h, w = img.shape[:2]
    r, g, b = img[::2].transpose(2, 0, 1)
    cyan = (r < 129) & (g > 210) & (b > 226)
    violet = (r > 174) & (g < 166) & (b > 224)
    tips = _segments((cyan.sum(0) >= 3) & (violet.sum(0) >= 3), 2)
    if len(tips) != 1:
        return None
    a, z = tips[0]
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


def _pastel(img):
    return _pastel_rail(img) or _pastel_tips(img)


def styled(img, style=None):
    """Só prossiga com a assinatura visual completa de cada efeito."""
    h, w = img.shape[:2]
    if h < 32 or w < 120:
        return None
    if style:
        return {"ruinous": _ruinous, "spoon": _spoon, "pastel": _pastel}[style](img)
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


def _strip_geometry(img, expected):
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
                fish_x=(lo+hi-1)/2, geometry=True, source="partial" if partial else "geometry")


def geometry(img, expected=None, half=None):
    """Leia seis bordas verticais coerentes, mesmo sem diferença de altura no trilho."""
    h, w = img.shape[:2]
    if h < 32 or w < 80:
        return None
    fast = _strip_geometry(img, expected)
    if fast:
        return fast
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
        # Intensidade independente da ordem dos canais. Amostrar linhas
        # reduz o custo de procurar as duas bordas mesmo após encolhimento.
        r, g, b = image[::4].transpose(2, 1, 0)
        return (r.astype(np.int16) + g + b) // 3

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
        left = self._match(frame, self.left, 0, expected-5, expected-self.half)
        right = self._match(frame, self.right, expected+5, len(frame), expected+self.half)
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
        if now - self.confirmed <= (.85 if self.half < 20 else .46):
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
        dt = now-self.last if self.last is not None else 0.
        active = 0 < dt < .12 and self.shape == image.shape
        d = marker = None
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
            d = styled(image, self.style)
        if active and self.geometric:
            d = geometry(image, expected if now-self.confirmed <= .15 else None, self.half)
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
                marker = self._match(frame, self.marker, self.fish-reach, self.fish+reach, self.fish)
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
            if (self.style and self.style == d.get("style")
                    and abs(d["bar_c"]-self.center) <= .15*image.shape[1]
                    and d.get("source") != "partial"):
                # O marcador e o trilho desta skin foram medidos de novo.
                # A perda de um pedaço altera o centro sem acelerar a barra.
                active = False
            else:
                if d.get("source") != "partial":
                    self.candidate = (now, d["bar_c"], d["bar_r"]-d["bar_l"])
                return None
        self.style = d.get("style")
        self.geometric = bool(d.get("geometry"))
        if self.geometric:
            if self.shapes and d["source"] != "partial" and (not active or self.marker is None):
                # Aprenda também as bordas, para cruzamentos ou contornos incompletos.
                if active:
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
                self.marker = frame[f-7:f+8].copy()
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
        if d["source"] != "partial":
            self.confirmed = now
        if active:
            instant = (d["bar_c"]-self.center)/dt
            self.speed += dt/(dt+.035)*(instant-self.speed)
        else:
            self.speed = 0.
        self.center, self.fish = d["bar_c"], d["fish_x"]
        self.half = (d["bar_r"]-d["bar_l"])/2
        self.last, self.shape = now, image.shape
        return d
