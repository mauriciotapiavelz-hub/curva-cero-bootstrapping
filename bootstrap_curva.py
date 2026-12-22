"""
Bootstrapping de curva cero (swaps TIIE 28d) a partir de tasas par swap.

Replica y completa un proyecto previo en Excel/VBA (2022):
  1. Calendario de periodos de 28 días con días hábiles (WORKDAY + feriados)
  2. Interpolación lineal de la tasa par swap entre nodos de mercado
  3. Bootstrapping de factores de descuento

Convenciones (las mismas del Excel original):
  - Fixing date -> Start = siguiente día hábil
  - Fin del periodo n = día hábil siguiente a (Start + 28*n - 1)
  - Fracción de año: Act/360
  - Interpolación lineal en días calendario sobre la tasa par swap
  - Los factores de descuento son respecto a la fecha Start (spot)

Uso:
    python bootstrap_curva.py
    python bootstrap_curva.py --fixing 2022-11-03 --salida data/curva.csv
"""
import argparse
import re
from pathlib import Path

import numpy as np
import pandas as pd

DIAS_PERIODO = 28
N_PERIODOS = 130  # 130 x 28d ~ 10 años
BASE = Path(__file__).resolve().parent  # carpeta del script, sin importar desde dónde se ejecute


def cargar_tasas(ruta):
    """Lee tasas.csv y devuelve {n_periodos: tasa}. 'TIIE' es el nodo de 1 periodo.

    El nodo '1D' (overnight) no es parte de la curva de swaps de 28d; se ignora.
    """
    df = pd.read_csv(ruta)
    nodos = {}
    for plazo, tasa in zip(df["plazo"], df["tasa"]):
        plazo = str(plazo).strip().upper()
        if plazo == "TIIE":
            nodos[1] = float(tasa)
        elif re.fullmatch(r"\d+X1", plazo):
            nodos[int(plazo.split("X")[0])] = float(tasa)
    return dict(sorted(nodos.items()))


def cargar_feriados(ruta):
    return np.array(pd.read_csv(ruta)["fecha"].tolist(), dtype="datetime64[D]")


def siguiente_habil(fecha, feriados):
    """Equivalente a WORKDAY(fecha, 1, feriados) de Excel."""
    return np.busday_offset(fecha, 1, roll="backward", holidays=feriados)


def construir_calendario(fixing, feriados, n=N_PERIODOS):
    fixing = np.datetime64(fixing, "D")
    inicio_spot = siguiente_habil(fixing, feriados)
    filas = []
    inicio = inicio_spot
    for i in range(1, n + 1):
        fin = siguiente_habil(inicio_spot + np.timedelta64(DIAS_PERIODO * i - 1, "D"), feriados)
        dcf = int((fin - inicio) / np.timedelta64(1, "D")) / 360.0
        dias = int((fin - inicio_spot) / np.timedelta64(1, "D"))
        filas.append((i, pd.Timestamp(inicio), pd.Timestamp(fin), dcf, dias))
        inicio = fin
    return pd.DataFrame(filas, columns=["periodo", "inicio", "fin", "dcf", "dias_desde_spot"])


def interpolar_par(cal, nodos):
    """Interpolación lineal de la tasa par swap en días calendario."""
    x = cal.loc[cal["periodo"].isin(nodos), "dias_desde_spot"].to_numpy()
    y = np.array([nodos[p] for p in sorted(nodos)])
    if len(x) != len(nodos):
        raise ValueError("Algún nodo cae fuera del calendario")
    cal["tasa_par"] = np.interp(cal["dias_desde_spot"], x, y)
    return cal


def bootstrap(cal):
    """Despeja DF_n de: S_n * sum_{i<=n}(F_i * DF_i) = 1 - DF_n"""
    df, anualidad = [], 0.0
    for s, f in zip(cal["tasa_par"], cal["dcf"]):
        d = (1.0 - s * anualidad) / (1.0 + s * f)
        df.append(d)
        anualidad += f * d
    cal["factor_descuento"] = df
    return cal


def metricas(cal):
    t = cal["dias_desde_spot"] / 360.0
    cal["zero_simple_act360"] = (1.0 / cal["factor_descuento"] - 1.0) / t
    cal["zero_continua"] = -np.log(cal["factor_descuento"]) / t
    df_prev = cal["factor_descuento"].shift(1).fillna(1.0)
    cal["forward_28d"] = (df_prev / cal["factor_descuento"] - 1.0) / cal["dcf"]
    return cal


def validar(cal, nodos):
    """Revalúa cada swap de mercado con la curva: debe tener VPN = 0."""
    errores = {}
    for n, s in nodos.items():
        sub = cal[cal["periodo"] <= n]
        pata_fija = s * (sub["dcf"] * sub["factor_descuento"]).sum()
        pata_flotante = 1.0 - sub["factor_descuento"].iloc[-1]
        errores[n] = abs(pata_fija - pata_flotante)
    peor = max(errores.values())
    assert peor < 1e-12, f"Error de repricing demasiado grande: {peor}"
    assert (cal["factor_descuento"].diff().dropna() < 0).all(), "DF no decrece"
    return peor


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--fixing", default="2022-11-03")
    ap.add_argument("--tasas", default=str(BASE / "tasas.csv"))
    ap.add_argument("--feriados", default=str(BASE / "feriados.csv"))
    ap.add_argument("--salida", default=str(BASE / "curva.csv"))
    a = ap.parse_args()

    nodos = cargar_tasas(a.tasas)
    feriados = cargar_feriados(a.feriados)
    cal = construir_calendario(a.fixing, feriados)
    cal = bootstrap(interpolar_par(cal, nodos))
    cal = metricas(cal)
    peor = validar(cal, nodos)
    cal.to_csv(a.salida, index=False)

    print(f"Curva construida ({len(cal)} periodos). Error máx. de repricing: {peor:.2e}")
    cols = ["periodo", "fin", "tasa_par", "factor_descuento", "zero_simple_act360", "forward_28d"]
    print(cal.loc[cal["periodo"].isin(nodos), cols].to_string(index=False, float_format=lambda v: f"{v:.6f}"))
    print(f"Guardado en {a.salida}")


if __name__ == "__main__":
    main()