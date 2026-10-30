# SAD MEX · Programación de los jobs

Los horarios se interpretan en la **zona horaria del host** que corre Hermes, no en la del blog.
Medido el 2026-10-08: el planificador resolvió los horarios en **UTC−5** (`Next run:
2026-10-09T07:00:00-05:00`). Si el host cambia de zona —al pasar al VPS— **los horarios se
desplazan con él**, así que hay que revisarlos después de migrar con `hermes cron list`.

Equivalencia con República Dominicana (UTC−6): **07:00 del host = 06:00 en CR.** El desfase es de una hora y
en la práctica no molesta: los jobs corren antes de que abra la jornada dominicana.

Registro: **una sola vez**, con el usuario que corre Hermes.

---

## El principio: qué decide cada corrida

El error de diseño que hay que evitar es un job que «haga de todo». Cada job tiene **una**
responsabilidad, y el paso de información entre ellos son **archivos**, no memoria del agente:

```
radar ──▶ data/radar_latest.json ──▶ decidir.py ──▶ data/plan_editorial.json
                                                          │
                                                          ▼
                    productor ──▶ qa.py ──▶ hechos.py ──▶ verificación semántica ──▶ WP
```

Un job que no encuentra trabajo **no inventa trabajo**: termina y lo dice.

---

## 1. `sad-mex-radar` — estación 1 · L-V 07:00

Detecta novedades normativas. Es el único que mira hacia afuera.

```bash
hermes cron create "30 5 * * 1-5" --name "sad-mex-radar" \
  --skill sad-mex-blog --workdir "$HOME/sad-mex" --deliver local --continuity \
  --prompt "ESTACIÓN 1 (Radar) del pipeline SAD MEX. Lee prompts/radar.md y data/fuentes.yaml. Recorre cada fuente (RSS si existe; si no, la página). Filtra novedades de las últimas 24-72 horas, aplica los descartes de prompts/radar.md y escribe data/radar_latest.json con {fuente,titulo,url,fecha,contenido_corto,peso,es_normativa}, anexando a data/radar_history.jsonl. Si una fuente falla, regístralo en el JSON y sigue con las demás: una fuente caída no puede tumbar la corrida. NO propongas artículos ni escribas nada en WordPress. Devuelve máximo 12 líneas: fuentes OK, fuentes fallidas, nº de novedades y las 3 más relevantes con su enlace."
```

## 2. `sad-mex-plan` — estación 2 · **L-V 07:30**

Construye la semana. Es el job que **recoge el Excel del equipo de SEO**: si hay un `.xlsx` nuevo
en `data/paretos/`, lo traduce y lo mete al plan como Cola 0. Separado del radar para que un fallo
del radar no deje sin plan.

```bash
hermes cron edit <job_id> --prompt "$(cat deploy/prompt-plan.txt)"
```

El prompt vive en `deploy/prompt-plan.txt` a propósito: es largo, cambia con el flujo y editarlo
en línea invita a errores de comillas. Para instalarlo desde cero, ver `deploy/instalar_jobs.sh`.

**Lo que hace, en orden:**
1. Si hay un `.xlsx` nuevo en `data/paretos/` → `scripts/paretos.py` → `data/plan_paretos.json`.
   Es **instrucción del equipo de SEO**: entra como Cola 0, por encima de lo que calcule el agente.
2. `scripts/decidir.py` fusiona paretos + declives reales de GSC + gaps → `data/plan_editorial.json`.
3. Prioriza por impacto real: Cola 0 primero; luego gaps por volumen×(1/dificultad); y la Cola 2
   por **impresiones recuperables** (`gsc.py --paginas`), no por tráfico pasado — una página con
   50.000 impresiones y CTR de 0,1 % vale más que una con 5.000 y CTR de 3 %.

Sin archivo nuevo, el paso 1 no hace nada y el plan sale igual.

## 3. `sad-mex-producir` — estaciones 3, 4, 6 y 6b · L-V 08:00 y 14:00 (dos por día)

El único job que escribe en el blog. **Una pieza por corrida, dos por día hábil.**

El estado final lo decide `pipeline.py`, nunca el prompt ni el agente: deja la pieza
**publicada** si pasaron las tres compuertas y el semáforo está dentro del umbral de
`SAD_MEX_AUTOPUBLICAR_HASTA`; en cualquier otro caso queda **en borrador**.

```bash
hermes cron edit <job_id> --schedule "30 6,14 * * 1-5" --prompt "$(cat deploy/prompt-producir.txt)"
```

**La prioridad del día, en orden:** (a) la Cola 0 del equipo de SEO; (b) un artículo **nuevo** si
toca; (c) la Cola 2 ordenada por impresiones recuperables de GSC.

> ⚠️ **El insumo de artículos nuevos es limitado y hay que vigilarlo.** Al 2026-10-08 el plan tenía
> **5 candidatos CREAR** (aguinaldo, ccapacidades CCSS ×2, calculadora de aguinaldo, SICERE) sobre
> 252 tareas: crear contenido nuevo es el **2 % del backlog**. A un artículo nuevo por día, el
> insumo se agota en menos de una semana.
>
> Por eso el job **no inventa keywords**: si le toca un artículo nuevo y no quedan candidatos, lo
> dice en el reporte y produce en su lugar la tarea de mayor prioridad de la Cola 0. La escasez de
> insumo es un dato que hay que reportar, no algo que se tapa escribiendo de más.
>
> Para sostener una cuota diaria de artículos nuevos hace falta **reponer el insumo**: ampliar la
> fuente de keywords (Ahrefs) y que el radar de la Cola 1 alimente candidatos de forma continua.
>
> **Y hay una tensión de fondo, medida con datos:** el blog tiene ~675.000 impresiones al mes con
> 0,54 % de CTR. El problema medido es **convertir lo que ya rankea**, no publicar más. El plan del
> equipo de SEO lo dice igual: 200 tareas de refresh y defensa contra 5 de creación. Publicar
> artículos nuevos todos los días no mueve la aguja que los datos señalan — por eso el orden de
> prioridad pone la Cola 0 primero.

## 4. `sad-mex-fuentes` — cierre de fuentes · viernes 15:00

Convierte huecos en fuentes. Es el job que hace que el sistema sea cada vez más barato: cada cifra
que se verifica una vez deja de preguntarse.

```bash
hermes cron create "0 15 * * 5" --name "sad-mex-fuentes" \
  --skill sad-mex-blog --workdir "$HOME/sad-mex" --deliver local --continuity \
  --prompt "CIERRE DE FUENTES del pipeline SAD MEX. (1) Recorre data/investigacion/_pendientes_*.md y data/drafts/*_hechos.json: son afirmaciones sin respaldo en los archivos del proyecto. (2) Por cada una, busca la fuente PRIMARIA (texto legal en consultoria.gov.do, o la institución que administra el tema), pega la frase textual y escribe el bloque completo en el archivo data/investigacion/<tema>.md correspondiente. (3) Si una afirmación no se puede respaldar con fuente primaria, márcala como 'NO PUBLICABLE' y anótala en data/investigacion/_no_publicable.md: esas frases hay que sacarlas de los artículos que las usen. (4) Consolida lo estable en data/regulatory-facts.md (cifras fiscales y laborales que aplican a todo el blog), seccionado por tema, siempre con su URL. (5) No toques artículos publicados. Devuelve máximo 15 líneas: cuántas afirmaciones se respaldaron, cuántas quedaron como no publicables, y qué artículos vivos quedan afectados."
```

## 5. `sad-mex-reporte` — reporte semanal · lunes 08:30

Cierra el circuito: qué se hizo y qué dicen los números.

```bash
hermes cron create "30 8 * * 1" --name "sad-mex-reporte" \
  --skill sad-mex-blog --workdir "$HOME/sad-mex" --deliver local \
  --prompt "REPORTE SEMANAL de SAD MEX. Lee data/estado.json, data/plan_editorial.json y data/drafts/. Cuenta: artículos publicados como borrador esta semana, borradores esperando revisión de Dana, y bloqueos (QA rojo, cifras sin fuente, verificación semántica fallida). Suma la variación de tráfico orgánico del blog (GA4 property 416558949) y el plan de la semana que empieza. Sé honesto con los bloqueos: si algo lleva más de una semana parado, dilo explícitamente. Devuelve máximo 15 líneas en formato de mensaje listo para #sad-mex."
```

---

## 6. `sad-mex-vigia` — el que avisa cuando algo no corrió · L-V 09:00 y 11:00 (**sin modelo**)

Es el único job que **no usa el agente**: corre un script y nada más. Existe porque el pipeline avisa
cuando deja un borrador, pero **ese aviso lo manda el propio pipeline** — si la corrida muere antes,
no queda nadie para avisar.

Revisa cuatro cosas y **solo habla si hay problema** (sin salida no manda mensaje, así que cuando
llega un aviso significa algo):

- corridas **fallidas** en las últimas 26 h;
- **corrió y no dejó nada**: si el productor corrió después de la última pieza y pasaron más de 3 h.
  Es la falla más trampa de todas — la corrida no falla, termina, y el job queda en `ok`;
- días sin piezas nuevas;
- radar vacío o con demasiadas fuentes caídas.

**Por qué corre dos veces.** A las 09:00 detecta las corridas fallidas (el estado se sabe al
instante). A las 11:00 detecta el caso «corrió y no dejó nada», que necesita 3 horas para no dar
falsa alarma mientras una corrida normal todavía está trabajando. Cuesta cero, porque no usa modelo.

## Por qué esta cadencia y no otra

| Decisión | Razón |
|---|---|
| Radar **diario** en vez de semanal | Es barato (no escribe artículos) y la novedad normativa pierde valor al envejecer. |
| Plan **diario (L-V 07:30)**, no semanal | El radar es diario: si el plan no se rearma el mismo día, **las novedades del radar no llegan a producción**. Medido antes del cambio: de 5 novedades frescas, 0 habían entrado al plan. |
| Producir **dos piezas por día hábil** | Decisión del 14-10-2026: con el plan de paretos (135 URLs) a una por día el ciclo tardaba ~6 meses. Con dos, ~3. La contrapartida asumida es que la revisión humana pasa a ser **posterior** a la publicación, no anterior. |
| Producción, QA, hechos y publicación **en un job** | Separarlos obliga a inventar un disparador por evento que el cron no tiene. |
| Cierre de fuentes **viernes** | Va después de las dos producciones de la semana: ya existen los huecos que hay que cerrar. |
| `--continuity` en radar, producir y fuentes | Cada corrida ve la anterior, así no reprocesa lo ya hecho ni repite la misma búsqueda. |

## Verificación

```bash
hermes cron list          # ver los jobs, su horario y su última corrida
hermes cron doctor        # diagnóstico
hermes cron status        # ¿está corriendo el planificador?
hermes cron runs          # historial de ejecuciones
```

Antes de confiar en un job recién creado: **dispararlo una vez a mano** y leer la salida. Un job
que nunca corrió no está probado.

> ⚠️ **Disparar un job desde un terminal que después muere lo mata a mitad de camino.** Medido el
> 2026-10-08: se disparó el radar con `hermes cron run` dentro de una llamada de terminal que
> agotó su tiempo; al morir el dueño de la ejecución, el job quedó en estado **`unknown`** —
> *«Scheduler restarted after this execution's owner exited before a durable terminal state;
> whether side effects ran is unknown»* — y no alcanzó a escribir su archivo.
>
> La forma correcta de probar un job es dispararlo **en segundo plano y dejarlo dueño del
> gateway** (la herramienta de cron con `action=run`, o simplemente esperar su horario), nunca
> colgarlo de una sesión de terminal cuyo tiempo de vida uno controla y luego corta.
>
> Y el corolario para leer el historial: **`unknown` no es «falló», es «no se sabe».** No dar por
> buena ni por mala una corrida en ese estado: repetirla.

## Pendientes de programación (deliberadamente fuera de este primer lote)

- **Cola 2 (actualizar artículos que caen de posiciones)**: depende de datos de GSC, que hoy **no
  está conectado** en Rank Math ni en Ahrefs. Programarlo sin esa señal sería inventar la señal.
- **Monitoreo de posición por keyword**: igual, sin GSC no hay serie histórica que vigilar.
