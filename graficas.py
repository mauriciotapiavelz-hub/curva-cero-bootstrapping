"""
Generación de las gráficas del README en la carpeta img/.

Uso:
    python graficas.py  
"""
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from matplotlib.ticker import FuncFormatter, PercentFormatter

import bootstrap_curva as bc
import riesgo as r
import sensibilidades as s
import valuacion as v

PLAZO, NOCIONAL = 45, 100_000_000
IMG = bc.BASE / "img"
MILES = FuncFormatter(lambda x, _: f"{x / 1000:,.0f}")


def guardar(fig, nombre):
    fig.tight_layout()
    fig.savefig(IMG / nombre, dpi=150)
    plt.close(fig)


def grafica_curva(cal):
    anios = cal["dias_desde_spot"] / 360
    cero = -np.log(cal["factor_descuento"]) / anios
    fig, ax = plt.subplots(figsize=(9, 4.5))
    ax.plot(anios, cal["tasa_par"], label="Par swap")
    ax.plot(anios, cero, label="Cero (continua)")
    ax.step(anios, cal["forward_28d"], label="Forward 28d", linewidth=1)
    ax.yaxis.set_major_formatter(PercentFormatter(1.0))
    ax.set(title="Curva TIIE 28d al 3 de noviembre de 2022", xlabel="Años", ylabel="Tasa")
    ax.grid(alpha=0.3)
    ax.legend()
    guardar(fig, "curva.png")


def grafica_dv01(base, nodos, cartera):
    por_nodo, _ = s.dv01(base, nodos, cartera)
    fig, ax = plt.subplots(figsize=(9, 4))
    ax.bar([str(n) for n in por_nodo.index], por_nodo.values)
    ax.yaxis.set_major_formatter(MILES)
    ax.set(title=f"DV01 por nodo: paga fija a {PLAZO} periodos, 100 millones",
           xlabel="Nodo (periodos de 28 días)", ylabel="Miles de pesos por pb")
    ax.grid(axis="y", alpha=0.3)
    guardar(fig, "dv01.png")


def grafica_var(base, nodos, cartera):
    cambios, fuente = r.cargar_cambios(list(nodos))
    pnl = np.array([r.pnl_escenario(base, nodos, cartera, c) for c in cambios.to_dict("records")])
    dias = range(r.VENTANA, len(pnl))
    var = np.array([r.var_es(pnl[t - r.VENTANA:t], 0.99)[0] for t in dias])
    real = pnl[r.VENTANA:]
    con_fechas = fuente == "historial.csv"
    x = cambios.index[r.VENTANA:] if con_fechas else np.arange(len(real))
    exc = real < -var

    fig, ax = plt.subplots(figsize=(9, 4.5))
    ax.plot(x, real, linewidth=0.9, label="P&L hipotético diario")
    ax.plot(x, -var, color="black", label="VaR 99% (ventana de 500 días)")
    ax.scatter(x[exc], real[exc], color="red", zorder=3, label=f"Excepciones ({exc.sum()})")
    ax.yaxis.set_major_formatter(MILES)
    origen = "proxy Banxico" if con_fechas else "DATOS SIMULADOS"
    ax.set(title=f"Backtest del VaR ({origen})", ylabel="Miles de pesos")
    ax.grid(alpha=0.3)
    ax.legend(fontsize=8)
    fig.autofmt_xdate()
    guardar(fig, "backtest.png")


def main():
    IMG.mkdir(exist_ok=True)
    base = v.construir_curva()
    nodos = bc.cargar_tasas(bc.BASE / "tasas.csv")
    cartera = [(PLAZO, NOCIONAL, v.tasa_par(base, PLAZO), "paga")]
    grafica_curva(base)
    grafica_dv01(base, nodos, cartera)
    grafica_var(base, nodos, cartera)
    print(f"Gráficas guardadas en {IMG}")


if __name__ == "__main__":
    main()