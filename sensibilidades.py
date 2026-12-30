"""
DV01 total y por nodo, y cobertura, para swaps TIIE 28d que inician en spot.

DV01 = cambio en VPN (pesos) cuando las tasas de mercado suben 1 pb.

Uso:
    python sensibilidades.py --plazo 45 --nocional 100000000 --posicion paga fija
"""
import argparse

import pandas as pd

import bootstrap_curva as bc
import valuacion as v

PB = 1e-4


def curva_desde_nodos(base, nodos):
    """Reconstruye la curva con otras tasas de mercado, mismo calendario."""
    cal = base[["periodo", "inicio", "fin", "dcf", "dias_desde_spot"]].copy()
    return bc.metricas(bc.bootstrap(bc.interpolar_par(cal, nodos)))


def vpn(cal, cartera):
    """cartera: lista de (plazo, nocional, tasa_fija, posicion)."""
    return sum(v.valuar(cal, *swap)[0]["vpn"] for swap in cartera)


def dv01(base, nodos, cartera):
    """Devuelve (DV01 por nodo, DV01 paralelo)."""
    v0 = vpn(base, cartera)
    por_nodo = {
        n: vpn(curva_desde_nodos(base, {**nodos, n: nodos[n] + PB}), cartera) - v0
        for n in nodos
    }
    total = vpn(curva_desde_nodos(base, {k: s + PB for k, s in nodos.items()}), cartera) - v0
    return pd.Series(por_nodo), total


def cobertura(base, nodos, cartera):
    """Swap a la par en cada nodo que neutraliza el DV01 de ese nodo."""
    riesgo, _ = dv01(base, nodos, cartera)
    swaps, filas = [], []
    for n, s in nodos.items():
        unitario = dv01(base, nodos, [(n, 1.0, s, "paga")])[0][n]
        nocional = -riesgo[n] / unitario
        if abs(nocional) < 1.0:  # menos de 1 peso: ruido numérico
            continue
        posicion = "paga" if nocional > 0 else "recibe"
        swaps.append((n, abs(nocional), s, posicion))
        filas.append((n, posicion, abs(nocional), s))
    return swaps, pd.DataFrame(filas, columns=["plazo", "posicion", "nocional", "tasa_fija"])


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--plazo", type=int, default=45, help="periodos de 28 días")
    ap.add_argument("--nocional", type=float, default=100_000_000)
    ap.add_argument("--tasa", type=float, help="tasa fija en decimal; por defecto, la par")
    ap.add_argument("--posicion", choices=["paga", "recibe"], default="paga")
    a = ap.parse_args()

    base = v.construir_curva()
    nodos = bc.cargar_tasas(bc.BASE / "tasas.csv")
    tasa = v.tasa_par(base, a.plazo) if a.tasa is None else a.tasa
    cartera = [(a.plazo, a.nocional, tasa, a.posicion)]

    por_nodo, total = dv01(base, nodos, cartera)
    print("DV01 por nodo (pesos por +1 pb):")
    print(por_nodo.to_string(float_format=lambda x: f"{x:,.2f}"))
    print(f"Suma de nodos: {por_nodo.sum():,.2f}")
    print(f"DV01 paralelo: {total:,.2f}")

    swaps, tabla = cobertura(base, nodos, cartera)
    print("\nCobertura (swaps a la par):")
    print(tabla.to_string(index=False, formatters={"nocional": "{:,.0f}".format, "tasa_fija": "{:.4%}".format}))

    print("\nResultado ante un choque paralelo (pesos):")
    for pb in (-100, -10, 10, 100):
        cal = curva_desde_nodos(base, {k: s + pb * PB for k, s in nodos.items()})
        sin = vpn(cal, cartera) - vpn(base, cartera)
        con = vpn(cal, cartera + swaps) - vpn(base, cartera + swaps)
        print(f"{pb:+5d} pb  sin cobertura: {sin:14,.0f}  con cobertura: {con:12,.0f}")


if __name__ == "__main__":
    main()