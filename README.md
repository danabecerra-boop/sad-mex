# SAD México — pipeline editorial autónomo de Siempre al Día México

Agente de contenido para **`https://siemprealdia.co/mexico`**, el portal fiscal y contable de Alegra
para el **contador mexicano**. Decide si crear o actualizar una URL, escribe la pieza completa en
Gutenberg con el sistema visual del portal, verifica cada cifra contra el acto oficial, la publica
sobre la URL existente y avisa al canal. Un segundo agente audita la credibilidad de lo publicado.

- **Owner**: Dana Becerra · Content Manager, Alegra
- **Destino**: subsitio WordPress de `siemprealdia.co` (multisitio, sitio 4)
- **Canal**: espacio de Google Chat del equipo (webhook en `.env`)
- **Modelo**: gateway LiteLLM de Alegra
- **Runtime**: Hermes Agent (jobs de cron), contenedor en Coolify

---

## Cadencia

De lunes a viernes hay **como mínimo una pieza publicada antes de las 08:00**, con el aviso ya en el
canal. Una segunda pieza en el día es opcional y la decide el agente.

| Hora | Job | Qué hace |
|---|---|---|
| 04:15 | `sad-mex-ingesta` | lee lo que dejó el agente de monitoreo normativo |
| 04:40 | `sad-mex-plan` | decide la tarea del día |
| 04:50 | `sad-mex-producir` | escribe la pieza y pasa las tres compuertas |
| 07:30 / 07:55 | `sad-mex-diario` | garantía: rescata un borrador verde o dice el motivo |
| 13:00 | `sad-mex-producir` (2.ª) | segunda pieza, solo si vale la pena |
| 08:05 / 16:00 | `sad-mex-vigia` | avisa si el pipeline no corrió |
| viernes 10:00 | `sad-mex-auditor` | credibilidad de lo publicado |
| viernes 15:00 | `sad-mex-fuentes` | cierra fuentes pendientes y consolida el archivo |
| lunes 08:30 | `sad-mex-reporte` | reporte semanal |

## Las tres compuertas

1. **QA** (`scripts/qa.py`): estructura, voz mexicana, sistema visual, sumario, enlaces, recurso.
2. **Hechos** (`scripts/hechos.py`): toda cifra está en `data/regulatory-facts.md` o es un cálculo
   declarado.
3. **Verificación** (`prompts/verificacion-hechos.md`): cada afirmación contra el acto.

Con las tres en verde y `SAD_MEX_AUTOPUBLICAR_HASTA=VERDE`, la pieza se aplica **sobre la URL
existente** —el slug y la canónica se conservan, la fecha pasa a hoy— y el canal recibe el aviso.
Si algo falla, queda en borrador y el canal recibe el motivo.

## El sistema visual del portal (medido, no inventado)

Las piezas expertas del archivo llevan entre **6 y 27 módulos `<!-- wp:html -->` con estilo en
línea**, nunca una hoja de estilo por artículo. El prompt los exige y el QA los cuenta:

- **Respuestas rápidas**: tarjeta `#f4fbfa` con borde `#cdeee8`.
- **Alerta / regla práctica**: `#eef8ff` con borde izquierdo `#2f80ed`.
- **Control previo**: `#fff8e7` con borde `#f1d28a`.
- **Ruta de revisión** oscura (`#18283f`, eyebrow `#62e6d5`).
- **Criterio o fórmula** oscura centrada (eyebrow `#00d6bc`).
- **«No confundas»** (borde `#dce7ea`), **punto clave** (`#eafbf8`), **cita destacada** (borde `#00d6bc`).
- **Tablas** en `overflow-x:auto` con `thead` en `#18283f`.

Dos reglas que se rompieron una vez y ahora bloquean la publicación:

- **Sin `<h1>` en el contenido**: el tema pinta el título; un H1 en el cuerpo deja la página con dos.
- **Sumario en el campo `sumario`** (250–450 caracteres: de qué depende, con la norma y el artículo, y
  «Conoce cuándo…»): va al extracto de WordPress, no al cuerpo.

## Qué hay en este repo

```
sad-mex/
├── prompts/
│   ├── sistema.md            ← PROMPT MAESTRO (manual SAD MEX v1.0 traducido a instrucciones)
│   ├── qa.md                 ← checklist legible (el que bloquea es scripts/qa.py)
│   ├── auditor.md            ← criterio de credibilidad
│   ├── verificacion-hechos.md
│   └── radar.md              ← contrato del agente de monitoreo externo
├── data/
│   ├── regulatory-facts.md   ← cifras de México con ✅ / 🟨 / ⛔ y su fuente
│   ├── interlinks.json       ← 598 URLs vivas del portal
│   ├── taxonomias.json       ← categorías y tags reales
│   ├── productos_mex.json    ← landings de Alegra México verificadas con HTTP
│   ├── fuentes.yaml          ← autoridades y su condición medida
│   └── perfil.json           ← el destino medido
├── scripts/                  ← motor (decidir, qa, hechos, auditar, wp_publish, pipeline…)
├── skills/                   ← sad-mex-blog y sad-mex-auditor
├── deploy/                   ← instalador de jobs, prompts de cron, entrypoint del contenedor
└── docs/
```

## Puesta en marcha

```bash
python scripts/pre_vuelo.py          # ¿está todo en su sitio?
python scripts/test_qa.py            # el QA aprueba lo bueno y bloquea lo malo
python scripts/decidir.py            # plan del día (lleva wp_post_id y url_canonica)
python scripts/pipeline.py --tarea mex-cola2-010
python scripts/auditar.py --ultimos 5
git config core.hooksPath .githooks  # candado de secretos (no se hereda)
```

Los secretos viven en `.env` (ver `.env.example`).

## Medido, no supuesto

| Métrica | Valor |
|---|---|
| Piezas publicadas | 598 |
| Palabras (mediana) | 3.479 · p25 2.929 · p75 4.068 |
| H2 (mediana) | 19 |
| Piezas con tabla | 97 % |
| Piezas con bloque de fuentes | 72 % |
| Voz | tuteo (985 marcas) vs usted (5) |
| Módulos HTML en las piezas expertas | 16 a 27 |

## Despliegue

En contenedor (Coolify): ver `docs/COOLIFY.md`.

## Regla de oro

El agente no se autoaprueba: las compuertas no se relajan y una cifra en `datos_por_verificar` no
puede salir VERDE. Un día sin pieza, con el motivo dicho en el canal, es preferible a una pieza sin
control.

## Estado

Ver `docs/ESTADO_Y_PENDIENTES.md`.
