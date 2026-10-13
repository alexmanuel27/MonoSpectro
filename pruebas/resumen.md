# Modelo de absorbancia con término cuadrático — resumen para el paper

*11 de octubre de 2026. Exploratorio, sin commitear.*

## Modelo

A_ref = (g0 + g1·t)·A_dev + h·A_dev²

- `t` es la longitud de onda escalada a [−1, 1] en el rango 420–780 nm.
- Se ajustan 3 coeficientes por mínimos cuadrados con las 9 muestras de calibración (colorantes alimentarios, abril de 2026): g0 = 2.320, g1 = −1.364, h = +1.943.
- Tratamiento: suavizado Savitzky-Golay de 25 nm sobre la señal del equipo (nunca sobre la referencia) y recorte simple max(0, x).
- Interpretación: h > 0 indica que la respuesta del equipo se comprime a absorbancia alta, por lo que el modelo expande más los valores altos que los bajos.

## Resultados en validación (colorantes de mayo de 2026, puntuados una vez)

| Colorante | RMSE cruda | RMSE calibrada | R² cruda | R² calibrada |
|---|---|---|---|---|
| Azul de metileno | 0.116 | 0.046 | 0.385 | 0.903 |
| Rojo Congo | 0.440 | 0.108 | −0.160 | 0.930 |
| Rodamina B | 0.389 | 0.061 | 0.278 | 0.982 |
| **R² agrupado (n = 1083)** | | | 0.167 | **0.959** |

Gráficas en esta carpeta: `1_Methylene_blue.png`, `2_Congo_red.png` y `3_Rhodamine_B.png`.

## Nota de método (declararla en el paper)

El término A² se añadió **después de ver la validación**, así que el texto tiene que decirlo.

- El leave-one-out dentro de las 9 de calibración no lo prefiere frente al modelo de 2 coeficientes (0.374 frente a 0.368).
- El leave-one-dye-out sobre los 13 colorantes mejora 9 de 13 colorantes individuales, con una media prácticamente igual (0.281 ± 0.229 frente a 0.277 ± 0.213).
- Con el modelo de 2 coeficientes, los mismos tres colorantes dan 0.083, 0.096 y 0.065 (R² agrupado 0.953).

## Reproducir

Desde la raíz del repo:

```bash
python3 pruebas/_archivo/graficas.py
```

Las demás pruebas exploratorias están en `_archivo/`.
