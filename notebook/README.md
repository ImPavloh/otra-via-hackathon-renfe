# Notebook de Otra vía

La parte de datos de Otra vía (modalidad M2 del Hackathon Renfe Digital 2026, reto 01). El proyecto completo y el prototipo están en el [README principal](../README.md).

Prototipo no oficial. Datos abiertos de Renfe Operadora (Data Renfe, CC BY 4.0).

## Qué hace

Renfe publica en tiempo real los avisos, los retrasos, las cancelaciones y la posición de sus trenes de Cercanías, pero por línea o por estación. Este notebook lo cruza con un trayecto concreto y genera el aviso que recibiría esa persona. Le dice qué le pasa a su tren, qué alternativa tiene y si hay un ascensor con avería comunicada en su camino.

El motor está en `src/` y es el mismo para cualquier núcleo, porque todos salen del mismo feed. Hay dos casos.

- [OtraVia_Madrid.ipynb](OtraVia_Madrid.ipynb), de Parla a Nuevos Ministerios en la C-4. También en [HTML](OtraVia_Madrid.html), para verlo sin instalar nada.
- [OtraVia_Valencia.ipynb](OtraVia_Valencia.ipynb), de Algemesí a Xàtiva en la C-2. También en [HTML](OtraVia_Valencia.html).

```mermaid
flowchart LR
    A["Feeds de Renfe<br/>GTFS y GTFS-RT"] --> B["capture_data.py<br/>descarga y filtra el día"]
    B --> C["data/<br/>captura del 14/12"]
    C --> D["renfe_data.py<br/>limpia y resume"]
    D --> E["journey_engine.py<br/>trayecto y alternativas"]
    D --> F["accessibility_parser.py<br/>ascensores por vía"]
    E --> G["visuals.py<br/>gráficos y aviso"]
    F --> G
    G --> H["Notebooks<br/>Madrid y Valencia"]
    classDef base fill:#F2F3F5,stroke:#6B6F76,color:#1A1A1A
    classDef dato fill:#FFF3DC,stroke:#B45309,color:#B45309
    classDef motor fill:#E6F4EA,stroke:#1C6832,color:#1C6832
    classDef fin fill:#E1261C,stroke:#E1261C,color:#fff
    class A,C dato
    class B,D,G base
    class E,F motor
    class H fin
```

## Lo que salió el 14 de diciembre

Esto es lo que salió con los datos descargados a las 13:54.

- En toda la red había 68 avisos distintos, 105 trenes con 5 minutos o más de retraso y 21 cancelados, sobre 468 trenes que aparecían en ese momento en el tiempo real (de 5.036 programados en el día).
- En Madrid había 8 avisos, 7 de ellos de ascensores o accesibilidad, 29 trenes con retraso y 5 cancelados.
- **Madrid.** En la captura, 10 minutos antes de su salida, el tren 20273 de las 14:04 desde Parla ya aparecía cancelado. El motor propuso el 20477 de las 14:13, que llegaba a Nuevos Ministerios 9 minutos más tarde. También avisó de la avería comunicada del ascensor de la vía 6 (`INFO_529714`). El 20477 también llega por la vía 6, así que resuelve la cancelación pero no el ascensor. Para eso hay que cambiar en Atocha.
- **Valencia.** No había cancelaciones, así que el motor cogió el mayor retraso del trayecto, el del tren 24043, con 5 minutos. Llegaba a Xàtiva hacia las 14:35 y el siguiente tren, 27 minutos después, así que el aviso recomienda esperar. También avisó de la avería comunicada del ascensor de la vía 1 de Xàtiva (`AVISO_529624`).

![Aviso para Parla a Nuevos Ministerios](graficos/madrid_05_aviso_personalizado.png)

![Aviso para Algemesí a Xàtiva](graficos/valencia_05_aviso_personalizado.png)

## Datos

Todo sale de los datos abiertos de Renfe. La captura del 14 de diciembre está en `data/`, así que el notebook da siempre el mismo resultado.

| Qué | De dónde | Archivo |
|---|---|---|
| Horario GTFS de Cercanías | `ssl.renfe.com/ftransit/Fichero_CER_FOMENTO/fomento_transit.zip` | `data/gtfs_2026-12-14.zip` |
| Retrasos y cancelaciones | `gtfsrt.renfe.com/trip_updates.json` | `data/trip_updates_2026-12-14.json` |
| Posición de los trenes | `gtfsrt.renfe.com/vehicle_positions.json` | `data/vehicle_positions_2026-12-14.json` |
| Avisos | `gtfsrt.renfe.com/alerts.json` | `data/alerts_2026-12-14.json` |

El GTFS original ocupa 15,8 MB comprimido. El de `data/` se ha filtrado al lunes 14 y pesa 480 KB, con todas las líneas, paradas y viajes de ese día. Cómo se filtra está en `src/capture_data.py`.

## Cómo ejecutarlo

Con [uv](https://docs.astral.sh/uv/).

```bash
cd notebook
uv sync
uv run jupyter notebook OtraVia_Madrid.ipynb
```

Con pip.

```bash
cd notebook
python -m venv .venv
source .venv/bin/activate   # en Windows: .venv\Scripts\Activate.ps1
pip install -r requirements.txt
jupyter notebook OtraVia_Madrid.ipynb
```

En Google Colab, sube la carpeta `notebook/` a `/content/` y ejecuta todo.

Para usar datos del momento en vez de la captura, pon `USAR_CAPTURA_REPRODUCIBLE = False` en la segunda celda. Para guardar una captura nueva, usa este comando. Guárdala en otra carpeta para no borrar la del 14 de diciembre. Ten en cuenta que el tiempo real siempre es el del momento en que lo ejecutas.

```bash
uv run python src/capture_data.py --output-dir captura_nueva --date AAAA-MM-DD
```

## Límites

- El tiempo real es una foto del momento. A las 13:54 aparecían 468 de los 5.036 viajes del día.
- La vía de cada tren no está en el horario. Solo aparece en `vehicle_positions.json` (`PLATF.(n)`) cuando el tren está parado o llegando. Y no en todos, solo en el 53,4 % de la red.
- Los avisos son texto libre, sin causa, efecto ni fecha de fin. Hay avisos de junio de 2025, alguno repetido y textos en catalán o euskera marcados como castellano.
- Que un tren salga como programado no garantiza que vaya a pasar. Por eso cada alternativa dice cuánto está confirmada.
- Nunca se dice que un trayecto es "accesible". Si un aviso habla de un vestíbulo o una pasarela, no se puede saber la vía y se enseña el texto de Renfe tal cual.

## Carpetas

```
notebook/
├── OtraVia_Madrid.ipynb y .html
├── OtraVia_Valencia.ipynb y .html
├── data/                    captura del 14/12/2026
├── src/
│   ├── capture_data.py      descarga y filtra los feeds
│   ├── renfe_data.py        carga, revisa y resume los datos
│   ├── journey_engine.py    cruza el trayecto y busca alternativas
│   ├── accessibility_parser.py   lee los avisos de ascensores
│   └── visuals.py           gráficos y tarjeta del aviso
└── graficos/                los gráficos del notebook, ya generados
```

Los datos de `data/` son de Renfe Operadora, con licencia CC BY 4.0.
