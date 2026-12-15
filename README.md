<h1 align="center">Otra vía, Hackathon Renfe Digital 2026</h1>

![Otra vía. Cuando tu viaje cambia, Renfe te ofrece Otra vía. Los avisos de tu trayecto, antes de que te afecten. Equipo 6, Hackathon Renfe Digital, TheCUBE Suanzes, 14 de diciembre de 2026](docs/imagenes/cabecera.png)

<p align="center">
  <img src="https://img.shields.io/badge/Hackathon-Renfe%20Digital%202026-E1261C?style=flat-square" alt="Hackathon Renfe Digital 2026">
  <img src="https://img.shields.io/badge/Reto%2001-Informaci%C3%B3n%20en%20tiempo%20real-2C2A86?style=flat-square" alt="Reto 01">
  <img src="https://img.shields.io/badge/Modalidad-M2%20maqueta%20%2B%20notebook-1C6832?style=flat-square" alt="Modalidad M2">
  <img src="https://img.shields.io/badge/Datos-Renfe%20GTFS%20%2B%20GTFS--RT-B45309?style=flat-square" alt="Datos GTFS y GTFS-RT">
</p>

<p align="center">
  <a href="https://www.figma.com/proto/DAKb7LSjAnesWOf2ER9rNz/Otra-v%C3%ADa---Concepto-en-la-app-de-Cercan%C3%ADas?node-id=83-1122&scaling=min-zoom&content-scaling=fixed&page-id=46%3A197&starting-point-node-id=134%3A1004&show-proto-sidebar=1"><b>Abrir el prototipo</b></a>
  &nbsp;|&nbsp;
  <a href="docs/video/otra-via-demo-corta.mp4"><b>Ver el vídeo (1:15)</b></a>
  &nbsp;|&nbsp;
  <a href="notebook/"><b>Notebook con los datos</b></a>
  &nbsp;|&nbsp;
  <a href="docs/presentacion/otra-via-presentacion.pdf"><b>Presentación</b></a>
  &nbsp;|&nbsp;
  <a href="docs/one-pager/otra-via-one-pager.pdf"><b>One-pager</b></a>
</p>

![Inicio, buscador, viaje en curso y mapa de la ruta](docs/imagenes/portada.png)

> [!NOTE]
> Prototipo no oficial hecho en un hackathon. No es una app de Renfe.

## El problema

El 14 de diciembre a las 15:59, 129 de los 456 trenes de Cercanías con dato en tiempo real llevaban 5 minutos o más de retraso. Más de 1 de cada 4. Y muchas veces te enteras en el mismo andén.

Lo curioso es que los datos ya existen. Renfe registra y publica casi todo lo que necesita quien viaja, pero cada cosa está en un sitio distinto y le toca juntarlo a esa persona.

| Dato | Dónde está hoy |
|---|---|
| Avisos e incidencias | En el feed de avisos y en la web, por línea o por estación |
| Retrasos y cancelaciones | En el tiempo real de cada tren |
| Posición del tren | En el tiempo real y en el mapa de la app |
| Horarios y vía de salida | En el horario GTFS y en los paneles de la estación |
| Ascensores | En los avisos de accesibilidad, que casi siempre dicen la vía y el sentido |
| Tus viajes de siempre | En tu cuenta y tu abono |

### El caso que mejor lo explica

Si vas en silla de ruedas y el ascensor de tu andén no funciona, lo normal es enterarte al llegar. Pero Renfe lo publica. En su feed de avisos hay textos como este.

> Ascensor de la estación de Nuevos Ministerios, con acceso a vía 6, sentido Colmenar y Alcobendas-San Sebastián de los Reyes, se encuentra fuera de servicio

El aviso dice la vía y el sentido, como 5 de los 7 avisos de ascensores que había en Madrid ese día. Pero el buscador trabaja por estación. El 10 de diciembre, buscando en la web de Renfe de Parla a Nuevos Ministerios con el filtro de accesibles, salían trenes **C-4** que llegan justo por esa vía 6.

![Cercanías Madrid, 14 de diciembre a las 12:32. 7 avisos de ascensor en 5 estaciones. 235 paradas de trenes que Renfe marca como accesibles en un andén con avería comunicada. Plan B por Atocha con 15 minutos más de mediana. 127 de las 128 paradas afectadas en Nuevos Ministerios tienen alternativa.](docs/imagenes/cifras.png)

<sub>Los retrasos del principio son del feed de las 15:59. Los avisos de ascensores son de las 12:32.</sub>

## La propuesta

Otra vía junta esos datos en tu trayecto. Te dice qué te afecta a ti, a tu tren y a tu vía, dónde está tu tren de verdad y qué hacer, con lo que te cuesta en minutos. No es otra app. Son pantallas dentro de la app de Cercanías que ya existe.

Si tienes un trayecto de siempre, el aviso te llega antes de salir de casa. En la demo, el directo de Parla llega a Nuevos Ministerios por la vía cuyo ascensor tiene una avería comunicada. La app propone cambiar en Atocha.

```mermaid
flowchart LR
    A["Abres la app<br/>08:00 en Parla"] --> B["Buscas<br/>Nuevos Ministerios"]
    B --> C{"¿Ascensor de<br/>la vía 6?"}
    C -- "avería comunicada" --> D["Por Atocha<br/>C-4 y C-10, +17 min"]
    C -- "avería comunicada" --> E["Por Chamartín<br/>y volver"]
    D --> F["En camino<br/>dónde va tu tren<br/>y dónde cambias"]
    E --> F
    classDef renfe fill:#E1261C,stroke:#E1261C,color:#fff
    classDef aviso fill:#FFF3DC,stroke:#B45309,color:#B45309
    classDef ok fill:#E6F4EA,stroke:#1C6832,color:#1C6832
    classDef base fill:#F2F3F5,stroke:#6B6F76,color:#1A1A1A
    class A,B base
    class C aviso
    class D,E ok
    class F renfe
```

<p align="center"><img src="docs/imagenes/demo.gif" width="260" alt="Grabación del prototipo"></p>

<p align="center">Hay dos vídeos del prototipo, la <a href="docs/video/otra-via-demo-corta.mp4">demo de 1:15</a> y el <a href="docs/video/otra-via-demo-completa.mp4">recorrido completo de 1:53</a>, que enseña también la notificación, los avisos, Mis viajes y la vuelta a mediodía.</p>

La app nunca dice que algo es "accesible". Solo usa tres estados, siempre con la hora del dato y el texto original de Renfe.

| Estado | Cuándo |
|---|---|
| ![Avería comunicada](https://img.shields.io/badge/-Aver%C3%ADa%20comunicada-B45309?style=flat-square) | Hay un aviso de Renfe del ascensor de esa vía |
| ![Sin averías comunicadas](https://img.shields.io/badge/-Sin%20aver%C3%ADas%20comunicadas-1C6832?style=flat-square) | No hay aviso, lo que no confirma que funcione |
| ![Sin datos](https://img.shields.io/badge/-Sin%20datos-6B6F76?style=flat-square) | No se pudo leer el feed o el dato es antiguo |

![Notificación, avisos de accesibilidad, salidas en directo y Mis avisos](docs/imagenes/mas-pantallas.png)

## Qué se mediría

Renfe dijo en uno de los webinars que el impacto que más le importa es la confianza de quien viaja. Otra vía la trabaja por tres lados y cada uno se puede medir.

| | Qué cambia | Cómo se mide |
|---|---|---|
| Transparencia | Ves qué pasa y por qué te afecta, con el texto de Renfe y su hora | Viajeros con rutina avisados antes de salir |
| Esperas realistas | El "5 min" se puede comprobar viendo el tren en el mapa | Diferencia entre la espera anunciada y la real |
| Renfe te tiene en cuenta | El aviso te encuentra a ti, con una alternativa | Minutos de antelación y tiempo para encontrar otro tren |

La propuesta para Renfe fue un piloto de un mes en Cercanías Madrid, dentro de la app, midiendo estos tres indicadores.

## El hackathon

Renfe organizó el hackathon con TheCUBE. Estos eran los retos.

| | Reto |
|:-:|---|
| **01** | **Información al viajero en tiempo real** (el de este proyecto) |
| 02 | Inteligencia de demanda y servicios que se anticipan |
| 03 | Accesibilidad e inclusión digital |
| 04 | El billete, origen de una movilidad conectada y sostenible |

El proyecto va en el reto 01, con avisos personalizados para tu tren y tu trayecto, con la alternativa calculada. Las averías de ascensores por vía son el caso que mejor lo explica. Por eso toca también de lleno el 03.

Cada equipo elegía además hasta dónde llegar. Las modalidades se sumaban y tenían nombres de servicios de Renfe.

| Modalidad | Qué se entregaba | En este proyecto |
|---|---|---|
| ![M1](https://img.shields.io/badge/M1-Cercan%C3%ADas-E1261C?style=flat-square) | Maqueta navegable del recorrido principal, obligatoria para todos | Prototipo en Figma |
| ![M2](https://img.shields.io/badge/M2-Media%20distancia-B45309?style=flat-square) | Notebook o cuadro de mando con datos reales y repositorio público | [Notebook con el análisis](notebook/) |
| ![M3](https://img.shields.io/badge/M3-Alta%20velocidad-2C2A86?style=flat-square) | Aplicación desplegada que resuelve un caso completo, en directo | No hacía falta |

El proyecto se presentó en M2, con el prototipo de Figma y el notebook con datos reales.

Antes de la final hubo una semana de ideación con dos mentores y dos webinars de Renfe. Entre el 2 y el 14 de diciembre, el equipo descargó los datos abiertos en cuatro días distintos. El ascensor de la vía 6 tenía aviso en todos, primero con un identificador y desde el 30 de noviembre con otro.

<details>
<summary><b>Lo que pedía Renfe</b></summary>
<br>

No un sistema completo ni una gran plataforma, sino usar mejor la información que Renfe ya tiene para mejorar un servicio concreto. Había que partir de un problema real y acotado, decir para qué viajero y en qué momento. Y que se pudiera hacer con los datos de hoy.

En un webinar se puso justo este ejemplo. Avisar de que el ascensor de Nuevos Ministerios no funciona aporta algo, pero lo que ayuda es decir qué alternativa tiene esa persona. De ahí sale el plan B con sus minutos.

</details>

<details>
<summary><b>Por qué no una app nueva</b></summary>
<br>

Renfe estrenó en julio de 2026 la nueva app de Cercanías. Ya enseña los trenes en tiempo real, detecta la estación cercana, guarda trayectos y dice la vía de cada salida. Lo que no hace es cruzar esa vía con los avisos de ascensores.

Nadie se instala una app aparte para saber si funciona un ascensor. Además repetiría lo que la de Renfe ya hace bien. Por eso el prototipo son pantallas dentro de la app de Cercanías. Todo sale de los datos abiertos que Renfe ya publica.

</details>

<details>
<summary><b>Otras decisiones</b></summary>
<br>

- La guía de datos del hackathon sugería reunir los avisos de ascensores en un listado. Aquí se va más lejos y se dice cuál afecta a tu andén y a tu sentido. Y qué hacer entonces.
- La misma guía avisaba de que la falta de información no significa que algo sea accesible. De ahí los tres estados.
- Los avisos se leen con reglas fijas y no con IA, para poder comprobar siempre qué se ha leído.
- Un solo trayecto de ida y vuelta, porque se pedía un caso acotado de principio a fin.

</details>

## Por debajo

```mermaid
flowchart LR
    A["Avisos de Renfe<br/>GTFS-RT"] --> C["Vía y sentido<br/>de cada aviso"]
    B["Horario de Cercanías<br/>GTFS"] --> D["Vía de<br/>cada tren"]
    C --> E{"¿Coinciden?"}
    D --> E
    E -- "sí" --> F["Aviso en la app<br/>con la alternativa"]
    classDef base fill:#F2F3F5,stroke:#6B6F76,color:#1A1A1A
    classDef aviso fill:#FFF3DC,stroke:#B45309,color:#B45309
    classDef renfe fill:#E1261C,stroke:#E1261C,color:#fff
    class A,B,C,D base
    class E aviso
    class F renfe
```

Los textos de los avisos no siguen un formato fijo. Unos están en mayúsculas y sin tildes, otros escriben `ASC 01` y uno dice `GRAN VIA`, que es una calle y no una vía de tren.

Para comprobar el plan B se miró la posición de los trenes en directo. A las 12:34, un C-4a hacia el sur estaba parado en Nuevos Ministerios con la etiqueta `PLATF.(8)`. Es una sola observación, pero cuadra con que en ese sentido no se usa la vía 6.

## El notebook

En [`notebook/`](notebook/) está el análisis con datos reales del 14 de diciembre, hecho en Python con el mismo feed de Renfe. Parte de un trayecto, busca la incidencia que le afecta, calcula las alternativas y genera el aviso. Hay dos casos con el mismo motor, Parla a Nuevos Ministerios en Madrid y Algemesí a Xàtiva en Valencia.

![Aviso generado por el notebook para Parla a Nuevos Ministerios. Tu tren de las 14:04 está cancelado. Mejor opción, el C4b de las 14:13, que llega a las 14:50. El ascensor de la vía 6 tiene una avería comunicada desde el 30/11.](notebook/graficos/madrid_05_aviso_personalizado.png)

Es el caso de la captura de las 13:54. La alternativa que encuentra el notebook resuelve la cancelación, pero es otro C-4 y llega por la misma vía 6. Para evitar el ascensor hay que cambiar en Atocha, como en el prototipo.

Se puede leer sin instalar nada en [OtraVia_Madrid.html](notebook/OtraVia_Madrid.html) y [OtraVia_Valencia.html](notebook/OtraVia_Valencia.html). Para ejecutarlo, hay instrucciones en su [README](notebook/README.md).

## Paleta

Los colores salen de la app de Cercanías y de sus líneas.

![Paleta de colores](docs/imagenes/paleta.png)

## Equipo

Equipo 6 del Hackathon Renfe Digital 2026.

<p align="center">
  <img src="docs/fotos/equipo.jpg" width="49%" alt="Los cinco miembros del equipo 6 delante de la pantalla del Hackathon Renfe Digital">
  <img src="docs/fotos/equipo-mesa.jpg" width="49%" alt="Tres miembros del equipo trabajando en su mesa, con el cartel del equipo 6 y el prototipo abierto en los portátiles">
</p>
<p align="center"><sub>El equipo al completo y trabajando en su mesa durante la jornada. Fotos del Hackathon Renfe Digital 2026.</sub></p>

| Persona | Qué hizo |
|---|---|
| Pablo Casado Rodríguez | Diseño y prototipo en Figma, idea de los ascensores, datos de Renfe y vídeo de la demo |
| Denis Casian Balosin | Presentación del prototipo en el pitch, idea de los avisos de incidencias y revisión del prototipo |
| Ismael Martínez Pérez | Guion y estructura del pitch, el one-pager final, ideas y correcciones |
| Darío Rincón | Diseño y montaje de la presentación del pitch, el one-pager final, ideas y correcciones |
| Pablo Santiago Rodríguez | Notebook con el análisis de datos, su presentación en el pitch e información sobre Renfe |

## Contenido

El diseño completo, con todas las pantallas, los flujos y los componentes, está en el [archivo de Figma](https://www.figma.com/design/DAKb7LSjAnesWOf2ER9rNz/Otra-v%C3%ADa---Concepto-en-la-app-de-Cercan%C3%ADas?node-id=46-197).

```
notebook/           análisis en Python con datos del 14 de diciembre
docs/
├── imagenes/       cabecera, cifras, paleta, pantallas en grupo y GIF de la demo
├── pantallas/      pantallas del prototipo por separado
├── fotos/          fotos del equipo en el hackathon
├── video/
│   ├── otra-via-demo-corta.mp4      demo corta de 1:15
│   └── otra-via-demo-completa.mp4   recorrido completo de 1:53
├── presentacion/   presentación del pitch en PDF
└── one-pager/      resumen del proyecto en una página
```

---

<sub>Datos abiertos de Renfe Operadora (CC BY 4.0). Renfe y Cercanías son marcas de Renfe Operadora. Aparecen aquí solo para ilustrar el concepto.</sub>
