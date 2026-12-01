"""Detección de tablas en páginas escaneadas y armado de sus filas.

Se apoya en las líneas y bordes de la propia imagen: las verticales definen
las columnas y las horizontales de lado a lado separan bloques de filas.
Un "fragmento" es un diccionario con texto, x0, x1, y0, y1 (en píxeles).
"""

import statistics

import cv2
import numpy as np

CONTRASTE_BORDE = 25
CONTRASTE_FILA = 12  # las líneas entre registros suelen ser muy tenues
DUDOSOS = {".", ",", "_", "+"}  # así suele leer el OCR un guion
LARGO_VERTICAL = 45  # más alto que una letra
LARGO_HORIZONTAL = 60


def enderezar(imagen):
    """Gira la página para que sus líneas largas queden horizontales."""
    gris = cv2.cvtColor(imagen, cv2.COLOR_BGR2GRAY)
    bordes = cv2.Canny(cv2.GaussianBlur(gris, (3, 3), 0), 40, 120)
    rectas = cv2.HoughLinesP(bordes, 1, np.pi / 1800, 150, minLineLength=250, maxLineGap=4)
    if rectas is None:
        return imagen
    angulos = [np.degrees(np.arctan2(y1 - y0, x1 - x0)) for x0, y0, x1, y1 in rectas[:, 0]]
    angulos = [a for a in angulos if abs(a) < 5]
    if not angulos:
        return imagen
    angulo = float(np.median(angulos))
    girada = _girar(imagen, angulo)

    # Ajuste fino: el ángulo que mejor concentra las líneas en pocas filas.
    mascara = _mascara_lineas(cv2.cvtColor(girada, cv2.COLOR_BGR2GRAY), False)
    if not mascara.any():
        return girada

    def nitidez(extra):
        filas = _girar(mascara, extra).astype(float).sum(axis=1)
        return (filas**2).sum()

    extra = max(np.arange(-1.0, 1.001, 0.05), key=nitidez)
    return _girar(imagen, angulo + float(extra))


def _girar(imagen, grados):
    alto, ancho = imagen.shape[:2]
    giro = cv2.getRotationMatrix2D((ancho / 2, alto / 2), float(grados), 1.0)
    return cv2.warpAffine(imagen, giro, (ancho, alto), borderMode=cv2.BORDER_REPLICATE)


def _rect(ancho, alto):
    return cv2.getStructuringElement(cv2.MORPH_RECT, (ancho, alto))


def _mascara_lineas(gris, vertical, contraste=CONTRASTE_BORDE):
    suave = cv2.GaussianBlur(gris, (3, 3), 0)
    dx, dy = (1, 0) if vertical else (0, 1)
    borde = cv2.Sobel(suave, cv2.CV_16S, dx, dy, ksize=3)
    mascara = (np.abs(borde) > contraste).astype(np.uint8) * 255
    mascara = cv2.morphologyEx(mascara, cv2.MORPH_CLOSE, _rect(1, 3) if vertical else _rect(3, 1))
    mascara = cv2.dilate(mascara, _rect(3, 1) if vertical else _rect(1, 3))
    largo = _rect(1, LARGO_VERTICAL) if vertical else _rect(LARGO_HORIZONTAL, 1)
    return cv2.morphologyEx(mascara, cv2.MORPH_OPEN, largo)


def _agrupar(posiciones, distancia):
    """Junta posiciones consecutivas cercanas y devuelve el centro de cada grupo."""
    grupos = []
    for p in posiciones:
        if grupos and p - grupos[-1][-1] <= distancia:
            grupos[-1].append(p)
        else:
            grupos.append([p])
    return [int(statistics.mean(g)) for g in grupos]


def detectar_tablas(imagen):
    """Devuelve las tablas de la página: columnas, filas separadoras y límites."""
    gris = cv2.cvtColor(imagen, cv2.COLOR_BGR2GRAY)
    verticales = _mascara_lineas(gris, True)
    horizontales = _mascara_lineas(gris, False)
    separadoras = cv2.dilate(_mascara_lineas(gris, False, CONTRASTE_FILA), _rect(1, 3))
    union = cv2.dilate(verticales | horizontales, _rect(7, 7))
    n, etiquetas, datos, _ = cv2.connectedComponentsWithStats(union)

    tablas = []
    for i in range(1, n):
        x, y, ancho, alto = datos[i, :4]
        if ancho < 200 or alto < 100:
            continue
        propia = etiquetas[y : y + alto, x : x + ancho] == i
        v = (verticales[y : y + alto, x : x + ancho] > 0) & propia
        h = separadoras[y : y + alto, x : x + ancho] > 0
        candidatas = _agrupar(np.flatnonzero(v.sum(axis=0) >= LARGO_VERTICAL), 8)
        # Una división de verdad recorre buena parte de la tabla; los trazos de
        # las letras, no.
        franjas = [v[:, max(0, c - 4) : c + 5].any(axis=1) for c in candidatas]
        columnas, ocupado = [], np.zeros(alto, bool)
        for c, franja in zip(candidatas, franjas):
            if franja.sum() >= max(LARGO_VERTICAL, 0.19 * alto):
                columnas.append(c)
                ocupado |= franja
        # Sin una división interior, o sin ninguna línea alta, no es una tabla.
        if len(columnas) < 3 or max(f.sum() for f in franjas) < 0.6 * alto:
            continue
        izq, der = columnas[0], columnas[-1]
        cubierto = h[:, izq : der + 1].sum(axis=1)
        # Una línea de fila cruza también la primera columna; así no se confunde
        # con los bordes que deja un párrafo largo.
        primera = h[:, izq : columnas[1] + 1].sum(axis=1)
        filas = _agrupar(
            np.flatnonzero(
                (cubierto >= 0.7 * (der - izq)) & (primera >= 0.6 * (columnas[1] - izq))
            ),
            8,
        )
        # Si las líneas de fila siguen más allá de la última columna hallada, el
        # borde exterior es demasiado tenue: la tabla llega hasta donde ellas.
        extremos = []
        for f in filas:
            xs = np.flatnonzero(h[max(0, f - 3) : f + 4].any(axis=0))
            if xs.size:
                extremos.append((xs[0], xs[-1]))
        cobertura = [franjas[candidatas.index(c)].sum() / alto for c in columnas]
        if extremos:
            inicio, fin = (int(np.median(e)) for e in zip(*extremos))
            if izq - inicio > 40:
                columnas, cobertura = [inicio] + columnas, [1.0] + cobertura
            if fin - der > 40:
                columnas, cobertura = columnas + [fin], cobertura + [1.0]
        tablas.append(
            {
                "columnas": [int(x + c) for c in columnas],
                "cobertura": cobertura,  # fracción de la altura que recorre cada columna
                "filas": [int(y + f) for f in filas],
                # hasta donde llegan las columnas: deja fuera títulos y fuentes
                "arriba": int(y + np.flatnonzero(ocupado)[0]),
                "abajo": int(y + np.flatnonzero(ocupado)[-1]),
                "verticales": verticales,
            }
        )
    return tablas


def en_tabla(f, tabla):
    xc, yc = (f["x0"] + f["x1"]) / 2, (f["y0"] + f["y1"]) / 2
    return (
        tabla["columnas"][0] < xc < tabla["columnas"][-1]
        and tabla["arriba"] <= yc <= tabla["abajo"]
    )


def descartar_falsas_columnas(tabla, fragmentos):
    """Quita divisiones cortas que atraviesan texto: son trazos de las letras."""
    columnas = tabla["columnas"]
    validas = [columnas[0]]
    for x, cobertura in zip(columnas[1:-1], tabla["cobertura"][1:-1]):
        cruzan = sum(f["x0"] + 8 < x < f["x1"] - 8 for f in fragmentos)
        if cobertura >= 0.5 or cruzan < 2:
            validas.append(x)
    tabla["columnas"] = validas + [columnas[-1]]


def cortes(f, tabla):
    """Líneas verticales que atraviesan un fragmento (dos celdas leídas juntas)."""
    y0, y1 = int(f["y0"]), int(f["y1"]) + 1
    resultado = []
    for x in tabla["columnas"][1:-1]:
        if f["x0"] + 8 < x < f["x1"] - 8:
            zona = tabla["verticales"][y0:y1, max(0, x - 3) : x + 4]
            if zona.size and (zona.max(axis=1) > 0).mean() > 0.8:
                resultado.append(x)
    return resultado


def es_guion(imagen, x0, x1, y0, y1):
    """¿Hay en la celda un trazo horizontal corto y nada más?"""
    celda = imagen[int(y0) : int(y1), int(x0) + 6 : int(x1) - 6]
    if celda.size == 0:
        return False
    gris = cv2.cvtColor(celda, cv2.COLOR_BGR2GRAY)
    gris = cv2.medianBlur(gris, 3)
    diferencia = np.abs(gris.astype(int) - int(np.median(gris)))
    # Dos umbrales: el alto ignora el ruido del papel; el bajo ve trazos tenues.
    for umbral in (35, 25, 18):
        n, _, datos, _ = cv2.connectedComponentsWithStats((diferencia > umbral).astype(np.uint8))
        # lo que toca el borde o cruza casi toda la celda son líneas de la tabla
        trazos = [
            d for d in datos[1:n]
            if d[4] >= 8 and d[1] > 0 and d[1] + d[3] < celda.shape[0]
            and d[2] < 0.6 * celda.shape[1]
        ]
        if len(trazos) == 1:
            ancho, alto = trazos[0][2], trazos[0][3]
            if 4 <= ancho <= 22 and alto <= 7 and ancho >= 1.3 * alto:
                return True
    return False


def _es_anio(texto):
    return len(texto) == 4 and texto.isdigit() and texto.startswith("20")


def alto_de_letra(fragmentos):
    """Altura típica del texto horizontal (el vertical de los gráficos no cuenta)."""
    horizontales = [f for f in fragmentos if f["x1"] - f["x0"] >= f["y1"] - f["y0"]]
    return statistics.median(f["y1"] - f["y0"] for f in horizontales or fragmentos)


def _renglones(fragmentos, alto_tipico):
    renglones = []
    for f in sorted(fragmentos, key=lambda f: f["y0"] + f["y1"]):
        centro = (f["y0"] + f["y1"]) / 2
        if renglones:
            anterior = statistics.mean((g["y0"] + g["y1"]) / 2 for g in renglones[-1])
            if centro - anterior < 0.5 * alto_tipico:
                renglones[-1].append(f)
                continue
        renglones.append([f])
    return renglones


def _unir(textos):
    """Une renglones de una misma celda, respetando las palabras cortadas con guion."""
    resultado = ""
    for t in textos:
        if not resultado:
            resultado = t
        elif len(resultado) > 1 and resultado.endswith("-") and resultado[-2].isalpha():
            resultado += t
        else:
            resultado += " " + t
    return resultado


def _es_cifra(texto):
    return texto == "-" or (texto[0].isdigit() and not _es_anio(texto))


def _recuperar_guiones(imagen, columnas, renglon, alto_tipico):
    """Repone los guiones que el OCR no vio o leyó como otro signo."""
    n = len(columnas) - 1
    datos = [f for f in renglon if f["col"] > 0 and (_es_cifra(f["texto"]) or f["texto"] in DUDOSOS)]
    if not datos:  # no es una fila de datos
        return
    yc = statistics.median((f["y0"] + f["y1"]) / 2 for f in datos)
    y0, y1 = yc - 0.6 * alto_tipico, yc + 0.6 * alto_tipico
    for col in range(n):
        actuales = [f for f in renglon if f["col"] == col]
        # también se revisan los "1" sueltos: a veces son un guion mal leído
        if actuales and not (len(actuales) == 1 and actuales[0]["texto"] in DUDOSOS | {"1"}):
            continue
        if es_guion(imagen, columnas[col], columnas[col + 1], y0, y1):
            if actuales:
                actuales[0]["texto"] = "-"
            else:
                renglon.append(_guion(columnas, col, y0, y1))


def _guion(columnas, col, y0, y1):
    return {"texto": "-", "col": col, "x0": columnas[col], "x1": columnas[col + 1], "y0": y0, "y1": y1}


def _fila_solo_guiones(imagen, columnas, arriba, abajo, alto_tipico):
    """Una franja entre dos líneas donde el OCR no vio nada: ¿es una fila de guiones?"""
    if not 0.8 * alto_tipico <= abajo - arriba <= 2 * alto_tipico:
        return []
    n = len(columnas) - 1
    y0, y1 = arriba + 3, abajo - 3
    halladas = [
        _guion(columnas, col, y0, y1)
        for col in range(n)
        if es_guion(imagen, columnas[col], columnas[col + 1], y0, y1)
    ]
    return halladas if len(halladas) >= max(3, n // 2) else []


def _separar_filas(renglones, alto_tipico):
    """Decide qué renglones de una franja forman cada fila de la tabla."""
    con_cifras = [r for r in renglones if any(f["col"] > 0 and _es_cifra(f["texto"]) for f in r)]
    rotulos = [r for r in renglones if all(f["col"] == 0 for f in r)]
    # Cifras centradas junto a un nombre de dos renglones: cada nombre suelto se
    # une a la fila de cifras más cercana.
    if con_cifras and rotulos and len(con_cifras) + len(rotulos) == len(renglones):
        altura = lambda r: statistics.mean((f["y0"] + f["y1"]) / 2 for f in r)
        grupos = [list(r) for r in con_cifras]
        for rotulo in rotulos:
            i = min(range(len(con_cifras)), key=lambda i: abs(altura(con_cifras[i]) - altura(rotulo)))
            grupos[i] += rotulo
        return grupos
    # Si la primera columna tiene dato en casi todos los renglones, cada renglón
    # es una fila. Si no, la franja es una fila con celdas de varios renglones.
    con_primera = sum(any(f["col"] == 0 for f in r) for r in renglones)
    if con_primera >= 0.8 * len(renglones):
        return renglones
    return [[f for r in renglones for f in r]]


def filas_de_tabla(imagen, tabla, fragmentos):
    """Convierte los fragmentos de una tabla en líneas "celda | celda | ...".

    Devuelve una lista de (altura, línea).
    """
    columnas = tabla["columnas"]
    n = len(columnas) - 1
    alto_tipico = alto_de_letra(fragmentos)
    for f in fragmentos:
        xc = (f["x0"] + f["x1"]) / 2
        f["col"] = sum(xc > x for x in columnas[1:-1])

    limites = [-1] + tabla["filas"] + [10**9]
    salida = []
    for arriba, abajo in zip(limites, limites[1:]):
        bloque = [f for f in fragmentos if arriba <= (f["y0"] + f["y1"]) / 2 < abajo]
        if all(f["col"] == 0 for f in bloque):  # nada leído fuera de la primera columna
            guiones = _fila_solo_guiones(imagen, columnas, arriba, abajo, alto_tipico)
            # en una fila con nombre, la primera columna ya está leída
            bloque = bloque + [g for g in guiones if not (bloque and g["col"] == 0)]
        if not bloque:
            continue
        renglones = _renglones(bloque, alto_tipico)
        for renglon in renglones:
            _recuperar_guiones(imagen, columnas, renglon, alto_tipico)

        for grupo in _separar_filas(renglones, alto_tipico):
            celdas = []
            for col in range(n):
                propios = [f for f in grupo if f["col"] == col]
                propias_filas = _renglones(propios, alto_tipico) if propios else []
                partes = []
                for r in propias_filas:
                    r.sort(key=lambda f: f["x0"])
                    parte = r[0]["texto"]
                    for previo, f in zip(r, r[1:]):
                        # En una celda de un renglón, un hueco ancho indica columnas
                        # sin línea que las divida. En un párrafo es texto justificado.
                        separa = len(propias_filas) == 1 and f["x0"] - previo["x1"] > alto_tipico
                        parte += (" | " if separa else " ") + f["texto"]
                    partes.append(parte)
                celdas.append(_unir(partes))
            altura = min((f["y0"] + f["y1"]) / 2 for f in grupo)
            salida.append((altura, " | ".join(celdas).strip()))
    return salida
