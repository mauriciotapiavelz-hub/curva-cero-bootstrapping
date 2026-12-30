"""
VaR, Expected Shortfall, backtesting de Kupiec y estrés para swaps TIIE 28d.

Datos: Si existe historial.csv (fecha,1,3,6,...,130; tasas en decimal, orden cronológico,
terminando antes o en la fecha de valuación) se usa. Si no, se usan cambios SIMULADOS:
los resultados son ilustrativos y NO miden el riesgo real del mercado.

Método: simulación histórica, revaluación completa, horizonte 1 día, cambios absolutos.
El backtest es hipotético: cartera y curva base constantes (sin paso del tiempo).

Uso:
    python riesgo.py --plazo 45 --nocional 100000000 --posicion paga
"""
import argparse
import math

import numpy as np
import pandas as pd

import bootstrap_curva as bc
import sensibilidades as s
import valuacion as v

VENTANA = 500
DIAS_BACKTEST = 250


def simular_cambios(plazos, dias=VENTANA + DIAS_BACKTEST, semilla=42):
    """Proxy sintético: factores de nivel, pendiente y curvatura con colas gruesas (t de 5 g.l.)."""
    rng = np.random.default_rng(semilla)
    t = lambda forma: rng.standard_t(5, forma) * math.sqrt(3 / 5)  # varianza 1
    x = np.array(plazos) / max(plazos)
    cargas = np.vstack([np.ones_like(x), x - 0.5, np.exp(-((x - 0.3) / 0.2) ** 2)])
    vol_pb = np.array([6.0, 4.0, 2.0])  # supuestos, no calibrados
    cambios = (t((dias, 3)) * vol_pb) @ cargas + t((dias, len(plazos)))
    return pd.DataFrame(cambios * 1e-4, columns=plazos)


def cargar_cambios(plazos):
    ruta = bc.BASE / "historial.csv"
    if not ruta.exists():
        return simular_cambios(plazos), "SIMULADOS (ilustrativos)"
    h = pd.read_csv(ruta, parse_dates=["fecha"]).set_index("fecha").sort_index()
    h.columns = h.columns.astype(int)
    cambios = h[plazos].dropna().diff().dropna()
    if len(cambios) <= VENTANA:
        raise ValueError(f"Se necesitan más de {VENTANA} cambios diarios")
    return cambios.tail(VENTANA + DIAS_BACKTEST), "historial.csv"


def pnl_escenario(base, nodos, cartera, choque):
    nuevos = {n: tasa + choque[n] for n, tasa in nodos.items()}
    return s.vpn(s.curva_desde_nodos(base, nuevos), cartera) - s.vpn(base, cartera)


def var_es(pnl, nivel):
    """VaR y ES como pérdidas positivas."""
    perdidas = np.sort(-np.asarray(pnl))[::-1]
    k = max(1, math.ceil(len(perdidas) * (1 - nivel) - 1e-9))  # peores k escenarios
    return perdidas[k - 1], perdidas[:k].mean()


def kupiec(excepciones, dias, p=0.01):
    def logv(q):
        a = (dias - excepciones) * math.log(1 - q) if excepciones < dias else 0.0
        b = excepciones * math.log(q) if excepciones else 0.0
        return a + b
    lr = max(0.0, -2 * (logv(p) - logv(excepciones / dias)))
    return lr, math.erfc(math.sqrt(lr / 2))  # p-value, chi-cuadrada con 1 g.l.


def backtest(pnl):
    exc = sum(-pnl[t] > var_es(pnl[t - VENTANA:t], 0.99)[0] for t in range(VENTANA, len(pnl)))
    return exc, len(pnl) - VENTANA


def escenarios_estres(plazos):
    x = (np.array(plazos) - 1) / (max(plazos) - 1)  # 0 = corto, 1 = largo
    pb = {
        "Paralelo +100": np.full(len(x), 100.0),
        "Paralelo -100": np.full(len(x), -100.0),
        "Empinamiento (-50 corto, +50 largo)": -50 + 100 * x,
        "Aplanamiento (+50 corto, -50 largo)": 50 - 100 * x,
    }
    return {nombre: dict(zip(plazos, c * 1e-4)) for nombre, c in pb.items()}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--plazo", type=int, default=45)
    ap.add_argument("--nocional", type=float, default=100_000_000)
    ap.add_argument("--posicion", choices=["paga", "recibe"], default="paga")
    a = ap.parse_args()

    base = v.construir_curva()
    nodos = bc.cargar_tasas(bc.BASE / "tasas.csv")
    cartera = [(a.plazo, a.nocional, v.tasa_par(base, a.plazo), a.posicion)]
    cambios, fuente = cargar_cambios(list(nodos))
    print(f"Datos: {fuente}. Calculando {len(cambios)} escenarios...")
    pnl = np.array([pnl_escenario(base, nodos, cartera, c) for c in cambios.to_dict("records")])

    actual = pnl[-VENTANA:]
    print(f"\nVaR 99% 1 día:  {var_es(actual, 0.99)[0]:14,.0f}")
    print(f"ES 97.5% 1 día: {var_es(actual, 0.975)[1]:14,.0f}")

    exc, dias = backtest(pnl)
    if dias:
        lr, p = kupiec(exc, dias)
        veredicto = "se rechaza" if p < 0.05 else "no se rechaza"
        print(f"\nBacktest: {exc} excepciones en {dias} días (esperadas {dias * 0.01:.1f})")
        print(f"Kupiec LR = {lr:.3f}, p = {p:.3f}: el modelo {veredicto} al 5%")

    print("\nEstrés (resultado en pesos):")
    for nombre, choque in escenarios_estres(list(nodos)).items():
        print(f"{nombre:38s} {pnl_escenario(base, nodos, cartera, choque):14,.0f}")


if __name__ == "__main__":
    main()