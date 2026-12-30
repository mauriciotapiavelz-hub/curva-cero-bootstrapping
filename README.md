# Bootstrapping de curva cero (swaps TIIE 28d)

Construcción de una curva de factores de descuento a partir de tasas par swap de mercado.
Es la versión en Python de un proyecto que hice originalmente en Excel/VBA en 2022; aquí se
completa el bootstrapping y se agregan validaciones.

## Qué hace

1. **Calendario**: periodos de 28 días con días hábiles (feriados en `data/feriados.csv`), fracción de año Act/360.
2. **Interpolación**: lineal, en días calendario, de la tasa par swap entre los nodos de mercado (`data/tasas.csv`).
3. **Bootstrapping**: despeja cada factor de descuento con la condición de tasa par

   `S_n · Σ(F_i · DF_i) = 1 − DF_n`  →  `DF_n = (1 − S_n · A_{n-1}) / (1 + S_n · F_n)`

4. **Métricas**: tasa cero (simple Act/360 y continua) y forward a 28 días.
5. **Validación**: revalúa cada swap de mercado con la curva (VPN ≈ 0) y revisa que los factores decrezcan.

## Uso

```bash
pip install numpy pandas
python bootstrap_curva.py
python bootstrap_curva.py --fixing 2022-11-03 --salida data/curva.csv
```

Salida: `data/curva.csv` con 130 periodos (≈ 10 años).

## Supuestos

- Fixing 2022-11-03; la fecha spot es el siguiente día hábil.
- El nodo `TIIE` se toma como la tasa par del primer periodo de 28 días. El nodo `1D` no se usa.
- Los factores de descuento son respecto a la fecha spot.
- Interpolación lineal sobre la tasa par; no es la única opción (log-lineal sobre DF o splines dan otra curva).

## Cambios frente al Excel original

- Se agregó el cálculo de factores de descuento, que no estaba implementado.

## Límites

Una sola curva, sin separar curva de descuento y de proyección, sin convexidad ni ajustes por colateral. Es una base para extender, no un modelo de producción.
