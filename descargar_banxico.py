"""
Crea historial.csv para riesgo.py con datos de la API del SIE de Banxico.

ES UN PROXY: nodo 1 = TIIE 28d; los demás salen de la curva gubernamental
(Cetes y Bonos M del vector on the run), interpolada al plazo de cada nodo.
No son tasas de swaps.

Uso:
    python descargar_banxico.py          (pide el token; o usa la variable BANXICO_TOKEN)

    Si estás leyendo estos comentarios te sugiero usar tu propio Token
"""
import getpass
import json
import os
import re
import unicodedata
import urllib.error
import urllib.request

import numpy as np
import pandas as pd

import bootstrap_curva as bc

API = "https://www.banxico.org.mx/SieAPIRest/service/v1/series/"
INICIO, FIN = "2019-01-01", "2022-11-03"
TIIE28 = "SF60648"
BLOQUE = 5  # series por consulta
CETES = ["28", "91", "182", "364"]
BONOS = ["0 a 3", "3 a 5", "5 a 7", "7 a 10", "10 a 20"]


def pedir(ruta, token):
    req = urllib.request.Request(API + ruta, headers={"Bmx-Token": token, "Accept": "application/json"})
    with urllib.request.urlopen(req, timeout=60) as r:
        return json.load(r)["bmx"]["series"]


def normalizar(texto):
    t = unicodedata.normalize("NFKD", texto).encode("ascii", "ignore").decode().lower()
    return " ".join(t.split())


def clasificar(titulo):
    """Devuelve (instrumento, tramo, campo) o None."""
    t = normalizar(titulo)
    if re.search(r"\bcetes\b", t) and "rendimiento" in t:
        for p in CETES:
            if re.search(rf"\b{p} dias", t):
                return "cetes", p, "tasa"
    if re.search(r"\bbonos\b", t) and not re.search(r"\bms\b", t):
        campo = next((c for c in ("precio sucio", "precio limpio", "cupon", "plazo") if c in t), None)
        for tramo in BONOS:
            if re.search(rf"\b{tramo} anos", t) and campo in ("precio sucio", "cupon", "plazo"):
                return "bono", tramo, campo
    return None


def descubrir(token, desde=45300, hasta=45900):
    claves, errores, recibidas = {}, {}, 0
    for i in range(desde, hasta, BLOQUE):
        ids = ",".join(f"SF{n}" for n in range(i, i + BLOQUE))
        try:
            series = pedir(ids, token)
        except urllib.error.HTTPError as e:
            if e.code in (401, 403, 429):
                raise SystemExit(f"Banxico rechazó la consulta ({e.code}): revisa el token o espera 5 minutos")
            errores[e.code] = errores.get(e.code, 0) + 1
            continue
        recibidas += len(series)
        for s in series:
            k = clasificar(s.get("titulo", ""))
            if k and k not in claves:
                claves[k] = s["idSerie"]
                print(f"  {s['idSerie']}: {s['titulo']}")
    print(f"Series revisadas: {recibidas}. Bloques con error HTTP: {errores or 'ninguno'}")
    return claves


def descargar(ids, token):
    datos = {}
    for i in range(0, len(ids), BLOQUE):
        for s in pedir(f"{','.join(ids[i:i + BLOQUE])}/datos/{INICIO}/{FIN}", token):
            valores = {d["fecha"]: d["dato"] for d in s.get("datos", [])}
            serie = pd.to_numeric(pd.Series(valores, dtype=object).astype(str).str.replace(",", ""), errors="coerce")
            serie.index = pd.to_datetime(serie.index, format="%d/%m/%Y")
            datos[s["idSerie"]] = serie
    return pd.DataFrame(datos).sort_index()


def rendimiento_bono(precio_sucio, plazo, cupon):
    """Rendimiento anual (decimal) de un Bono M: cupones cada 182 días, Act/360."""
    k = int(np.ceil(plazo / 182))
    dias = plazo - 182 * np.arange(k - 1, -1, -1)
    flujos = np.full(k, 100 * cupon / 100 * 182 / 360)
    flujos[-1] += 100
    bajo, alto = -0.05, 1.0
    for _ in range(60):
        y = (bajo + alto) / 2
        precio = (flujos / (1 + y * 182 / 360) ** (dias / 182)).sum()
        bajo, alto = (y, alto) if precio > precio_sucio else (bajo, y)
    return y


def construir(df, claves, nodos):
    filas = {}
    for fecha, f in df.iterrows():
        def dato(*k):
            return f.get(claves.get(k), np.nan)

        puntos = [(int(p), dato("cetes", p, "tasa") / 100) for p in CETES]
        for tramo in BONOS:
            sucio, plazo, cupon = (dato("bono", tramo, c) for c in ("precio sucio", "plazo", "cupon"))
            if sucio > 0 and plazo > 0 and cupon > 0:
                puntos.append((plazo, rendimiento_bono(sucio, plazo, cupon)))
        puntos = sorted((d, y) for d, y in puntos if np.isfinite(y) and y > 0)
        tiie = f.get(TIIE28, np.nan)
        # sin TIIE, con pocos puntos o sin tramo largo: se descarta el día
        if not np.isfinite(tiie) or len(puntos) < 6 or puntos[-1][0] < 3000:
            continue
        x, y = zip(*puntos)
        filas[fecha] = {n: tiie / 100 if n == 1 else np.interp(28 * n, x, y) for n in nodos}
    h = pd.DataFrame.from_dict(filas, orient="index")
    h.index.name = "fecha"
    return h


def main():
    token = os.environ.get("BANXICO_TOKEN") or getpass.getpass("Token de Banxico (no se muestra): ").strip()
    print("Buscando series...")
    claves = descubrir(token)
    faltan = [p for p in CETES if ("cetes", p, "tasa") not in claves]
    largos = [t for t in BONOS if all(("bono", t, c) in claves for c in ("precio sucio", "plazo", "cupon"))]
    if faltan or "7 a 10" not in largos:
        raise SystemExit(f"No se encontraron series. Cetes faltantes: {faltan}; bonos completos: {largos}")

    nodos = list(bc.cargar_tasas(bc.BASE / "tasas.csv"))
    h = construir(descargar([TIIE28, *claves.values()], token), claves, nodos)
    if len(h) < 751:
        print(f"AVISO: solo {len(h)} días completos (se buscan 751 o más)")
    h.to_csv(bc.BASE / "historial.csv", float_format="%.8f")
    print(f"historial.csv: {len(h)} días, del {h.index[0]:%Y-%m-%d} al {h.index[-1]:%Y-%m-%d}")
    print("Mayor cambio diario por nodo (pb), revisa que sea razonable:")
    print((h.diff().abs().max() * 1e4).round(1).to_string())


if __name__ == "__main__":
    main()