"""
Valuación de swaps TIIE 28d (legacy) que inician en spot, sobre la curva de bootstrap_curva.py.

Uso:
    python valuacion.py --plazo 65 --nocional 100000000 --tasa 0.09 --posicion paga
"""
import argparse

import pandas as pd

import bootstrap_curva as bc


def construir_curva(fixing="2022-11-03", tasas=bc.BASE / "tasas.csv", feriados=bc.BASE / "feriados.csv"):
    nodos = bc.cargar_tasas(tasas)
    cal = bc.construir_calendario(fixing, bc.cargar_feriados(feriados))
    return bc.metricas(bc.bootstrap(bc.interpolar_par(cal, nodos)))


def tasa_par(cal, n):
    """Tasa fija que hace VPN = 0 para un swap spot de n periodos."""
    sub = cal.iloc[:n]
    return (1.0 - sub["factor_descuento"].iloc[-1]) / (sub["dcf"] * sub["factor_descuento"]).sum()


def valuar(cal, n, nocional, tasa_fija=None, posicion="paga"):
    """posicion: 'paga' o 'recibe' la tasa fija. Si tasa_fija es None, se usa la par."""
    if not 1 <= n <= len(cal):
        raise ValueError(f"El plazo debe estar entre 1 y {len(cal)} periodos")
    if posicion not in ("paga", "recibe"):
        raise ValueError("posicion debe ser 'paga' o 'recibe'")
    par = tasa_par(cal, n)
    k = par if tasa_fija is None else tasa_fija
    signo = 1 if posicion == "paga" else -1  # +1: recibe flotante y paga fija

    f = cal.iloc[:n][["periodo", "inicio", "fin", "dcf", "factor_descuento", "forward_28d"]].copy()
    f["flujo_fijo"] = nocional * k * f["dcf"]
    f["flujo_flotante"] = nocional * f["forward_28d"] * f["dcf"]
    f["flujo_neto"] = signo * (f["flujo_flotante"] - f["flujo_fijo"])
    f["vp_neto"] = f["flujo_neto"] * f["factor_descuento"]

    anualidad = (f["dcf"] * f["factor_descuento"]).sum()
    resumen = {
        "tasa_fija": k,
        "tasa_par": par,
        "vp_fija": nocional * k * anualidad,
        "vp_flotante": (f["flujo_flotante"] * f["factor_descuento"]).sum(),
        "vpn": f["vp_neto"].sum(),
        "pv01_fija": nocional * anualidad * 1e-4,  # valor de 1 pb en la pata fija (no es DV01)
    }
    return resumen, f


def carry_rolldown(cal, n, nocional, tasa_fija=None, posicion="paga"):
    """Horizonte de 1 periodo, suponiendo que la curva por plazo no cambia.

    carry: primer cupón neto. roll_down: VPN del swap remanente (n-1 periodos).
    """
    resumen, flujos = valuar(cal, n, nocional, tasa_fija, posicion)
    carry = flujos["flujo_neto"].iloc[0]
    roll = 0.0
    if n > 1:
        roll = valuar(cal, n - 1, nocional, resumen["tasa_fija"], posicion)[0]["vpn"] - resumen["vpn"]
    return {"carry": carry, "roll_down": roll, "total": carry + roll}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--plazo", type=int, default=65, help="periodos de 28 días")
    ap.add_argument("--nocional", type=float, default=100_000_000)
    ap.add_argument("--tasa", type=float, help="tasa fija en decimal; por defecto, la par")
    ap.add_argument("--posicion", choices=["paga", "recibe"], default="paga")
    a = ap.parse_args()

    cal = construir_curva()
    resumen, flujos = valuar(cal, a.plazo, a.nocional, a.tasa, a.posicion)
    for nombre, v in {**resumen, **carry_rolldown(cal, a.plazo, a.nocional, a.tasa, a.posicion)}.items():
        print(f"{nombre:12s} {v:,.6f}" if nombre.startswith("tasa") else f"{nombre:12s} {v:,.2f}")
    flujos.to_csv(bc.BASE / "flujos.csv", index=False)


if __name__ == "__main__":
    main()