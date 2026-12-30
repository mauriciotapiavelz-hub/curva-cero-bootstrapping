# Curva TIIE 28d: valuación y riesgo de mercado de swaps

Proyecto en Python que construye una curva cero a partir de tasas par de swaps TIIE 28d, valúa swaps y mide su riesgo de mercado. Parte de un proyecto que hice originalmente en Excel/VBA en 2022.

> La TIIE 28d es una referencia en transición hacia la TIIE de Fondeo. Este proyecto modela la convención **legacy**, con fecha de valuación 3 de noviembre de 2022.

## Qué hace

| Módulo | Contenido |
|---|---|
| `bootstrap_curva.py` | Calendario de 28 días con feriados (Act/360), interpolación lineal de la tasa par, bootstrapping y validación por revaluación |
| `valuacion.py` | VPN, tasa par, flujos, carry y roll-down de swaps que inician en spot |
| `sensibilidades.py` | DV01 paralelo y por nodo, y cobertura con swaps a la par |
| `riesgo.py` | VaR y Expected Shortfall por simulación histórica, backtesting de Kupiec y estrés |
| `graficas.py` | Gráficas de curva, DV01 y backtest |
| `descargar_banxico.py` | Descarga de datos del SIE de Banxico y construcción de `historial.csv` |

## Cómo ejecutarlo

```bash
pip install numpy pandas matplotlib
python bootstrap_curva.py
python valuacion.py --plazo 65 --tasa 0.09 --posicion paga
python sensibilidades.py --plazo 45
python descargar_banxico.py   # requiere un token gratuito del SIE
python riesgo.py --plazo 45
python graficas.py
```

Los plazos se expresan en periodos de 28 días. Sin `historial.csv`, `riesgo.py` usa datos simulados y lo indica en la salida.

## Resultados de ejemplo

Swap de 45 periodos (~3.5 años), nocional de 100 millones de pesos, paga fija a la par.

| Medida | Resultado (MXN) |
|---|---|
| DV01 paralelo | 29,709 |
| DV01 en nodo de 3 años / 4 años | 15,999 / 13,714 |
| VaR 99%, 1 día | 412,703 |
| Expected Shortfall 97.5%, 1 día | 457,338 |
| Backtest (250 días) | 3 excepciones vs. 2.5 esperadas |
| Kupiec | p = 0.758, no se rechaza al 5% |
| Paralelo +100 / -100 pb | +2,922,148 / -3,021,793 |
| Empinamiento / aplanamiento | -474,334 / +470,075 |

La cobertura consiste en recibir fija por 61.0 millones a 39 periodos y 40.8 millones a 52 periodos.

## Gráficas

![Curva par, cero y forward](img/curva.png)

![DV01 por nodo](img/dv01.png)

![Backtest del VaR](img/backtest.png)

## Datos

El VaR usa un **proxy**, no historia de swaps: TIIE 28d para el primer nodo y, para los demás, Cetes y Bonos M del vector de precios de Banxico, interpolados al plazo de cada nodo. Ventana de 500 días para el VaR y 250 para el backtest.

## Supuestos y limitaciones

- Una sola curva para proyectar y descontar.
- Solo swaps que inician en spot; no valúa posiciones ya empezadas.
- El proxy gubernamental no captura el riesgo de base entre swaps y bonos.
- Los cambios de bono de referencia pueden producir saltos artificiales.
- El backtest es hipotético: cartera y curva base constantes.
- La prueba de Kupiec no evalúa si las excepciones ocurren agrupadas.
- La interpolación lineal de la tasa par genera saltos en los forwards.
- El roll-down es una aproximación a un periodo con la curva sin cambios.

## Próximos pasos

- Curva OIS de TIIE de Fondeo.
- Comparar métodos de interpolación.
- Prueba de Christoffersen.
