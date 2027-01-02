# Neural Capital Research

Laboratorio público de modelos cuantitativos. Comprueba con estadística si una idea de
inversión tiene una ventaja real o es ruido, y publica también las que no funcionan.

- **Web:** https://tristansuarez.github.io/neural-capital-research
- **Canal:** https://t.me/neural_capital_research

Contenido educativo. **No es recomendación de inversión** y todas las operaciones son ficticias.

## Cómo está organizado

| Qué | Archivos |
|---|---|
| Orquestador | `run_lab.py` ejecuta todos los experimentos y escribe `resultados.json`; `graficos.py` escribe las velas y figuras del visor en `graficos/`, en cuatro plazos |
| Estadística común | `estadistica.py`: bootstrap de bloque, prueba de señales por tramos de calendario, Sharpe sobre el tipo sin riesgo, FDR |
| Datos | `data.py` (Yahoo y, si falla, la última copia buena de `data_cache/`), `config.py` |
| Estrategias | `volobjetivo*.py`, `momentum_tsm.py`, `hipotesis2.py`, `macro_rotacion.py`, `combinaciones.py`, `cartera.py`, `primas.py`, `mineras.py`, `ml_forward.py` |
| Señales | `hipotesis.py`, `sentimiento.py`, `figuras.py`, `pauta_techo.py`, `pares_sectores.py`, `horizonte.py`, `models/` + `validation.py` |
| Volatilidad | `garch_forward.py`, `implied_vol.py` |
| Registros en vivo | `forward_carteras.py`, `forward_mineras.py`, `koncorde_forward.py`, valorados con `registro.py` |
| Registros diarios | `escaner.py` (compras KONCORDE), `koncorde_ventas.py`, `par_plata_registro.py` |
| Movimientos de la semana | `radar.py`: la lista de la semana, lo único que escribe en el canal; `avisos.py` en común |
| Archivo | `archivo/`: mensajes antiguos del canal y registros que ya no se usan |
| Web | `index.html` (entrada), `resumen.html` (movimientos de la semana y resultados significativos), `lab.html`, `visor.html`, `rentabilidades.html`, `analista.html`, `metodologia.html`; todo lo común en `app.js` y `styles.css` |

## Automatización (GitHub Actions)

| Flujo | Cuándo | Qué hace |
|---|---|---|
| Laboratorio de modelos | de lunes a sábado, y al cambiar código | recalcula todo, registra las carteras del mes y publica |
| Registro diario de señales | de lunes a viernes, tras el cierre | compras y salidas de KONCORDE y par oro-plata, sin avisar |
| Movimientos de la semana | los sábados por la mañana | repasa el S&P 500, las mineras y ocho materias primas, actualiza el resumen y los gráficos y, si algo destaca, escribe en el canal |
| Pruebas | en cada cambio | pruebas automáticas y laboratorio completo con datos sintéticos |

GitHub puede retrasar varias horas las tareas programadas. Si algo falla, la ejecución sale en
rojo y GitHub avisa por correo (`salud.py`). El registro diario y la lista de la semana admiten
un **ensayo** manual que calcula e imprime sin enviar ni guardar nada.

Secretos necesarios: `TELEGRAM_TOKEN` y `TELEGRAM_CHANNEL`.

## Registros en vivo

`forward_carteras.csv`, `forward_mineras.csv`, `senales_log.csv`, `ventas_log.csv` y `radar_log.csv` se escriben
antes de conocer el resultado. **Lo registrado no se retoca**: si se corrige un error, se
corrige la valoración o lo que se registre a partir de entonces, y se dice.

## Ejecutar en local

```bash
pip install -r requirements.txt
python run_lab.py --sintetico    # todo el laboratorio sin red, con datos inventados
python run_lab.py                # datos reales
python -m http.server            # y abrir http://localhost:8000

pip install pytest && python -m pytest pruebas
```

## Añadir una hipótesis

1. Escribir la razón económica y la predicción **antes** de mirar los datos.
2. Medirla con `estadistica.py`: `comparar` para una estrategia, `EstudioEventos` para una señal.
3. Cerrar el lote con `cerrar_lote` y añadirlo a `tareas()` en `run_lab.py`.
4. Aceptar el veredicto. No se buscan parámetros hasta que algo brille.
