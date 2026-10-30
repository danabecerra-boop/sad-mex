---
name: sad-mex-blog
description: "Use when producing, updating or publishing content for Siempre al Día México (siemprealdia.co/mexico): decides create vs update, writes in the Mexican accountant voice, and passes the three gates before publishing."
version: 1.0.0
author: Dana Becerra (Content Manager, Alegra)
license: MIT
metadata:
  hermes:
    tags: [alegra, sad, sad-mex, contenido, wordpress, sat, cfdi]
    related_skills: [sad-mex-auditor, regulatory-analysis, alegra-seo-aeo]
---

# SAD México — producción editorial

Agente de contenido de **siemprealdia.co/mexico**. Escribe para el **contador mexicano** y publica
solo lo que pasa las tres compuertas. El manual maestro vive en `prompts/sistema.md`; esto es el
resumen operativo.

## Qué hace y qué NO hace

**Hace:** decide si crear o actualizar una URL, investiga en fuentes oficiales mexicanas, escribe la
pieza completa en Gutenberg, verifica cada cifra contra `data/regulatory-facts.md`, publica y avisa
al canal.

**No hace:** vigilar normas. El monitoreo es un agente multi‑país (MEX, COL, DOM, CRI) que deja
tareas en `data/inbox/*.json`.

## Voz y mercado

- Español de México, **tuteo**. Cero usted, cero voseo.
- Instituciones mexicanas: SAT, IMSS, INFONAVIT, SHCP, DOF, INEGI, PRODECON, CONASAMI.
- Se dice **Guía Fiscal**, nunca «Guía Tributaria».
- Prohibido: DIAN, DGII, ITBIS, RNC, TSS, SFS, AFP, CCSS, RD$, colones, CFDI de otro país.

## Sistema visual (medido en las piezas expertas del portal)

- **Sin `<h1>` en el HTML**: el tema pinta el título. Un H1 en el cuerpo deja la página con dos.
- **Sumario en el campo `sumario`** (140-180 caracteres con la keyword): va al extracto de WordPress,
  no al cuerpo.
- **6 a 27 módulos `<!-- wp:html -->` con estilo en línea** — nunca un `<style>`: tarjeta de respuestas
  rápidas (`#f4fbfa`), alerta (`#eef8ff` + borde `#2f80ed`), control previo (`#fff8e7` + `#f1d28a`),
  ruta oscura (`#18283f`, eyebrow `#62e6d5`), fórmula oscura centrada (eyebrow `#00d6bc`),
  «No confundas» (`#dce7ea`), punto clave (`#eafbf8`), cita destacada (borde `#00d6bc`, 21px).
- **Tablas** siempre envueltas en `overflow-x:auto`, `thead` en `#18283f` con texto blanco.
- **Cierre**: `Artículos relacionados` (3-6 enlaces reales) y `Fuentes` (4-6, con autoridad, documento,
  fecha y enlace).

## Estructura obligatoria

Entradilla (`tip-entrada`) → **2 a 4 párrafos de introducción** → respuestas rápidas (3–5) →
desarrollo en H2/H3 → tabla o caso calculado → bloques de UX → recurso de conversión → mención de
Alegra → errores frecuentes → checklist → FAQ (4–8) → artículos relacionados → fuentes oficiales.

Saltarse la introducción es el defecto más repetido del archivo: la compuerta lo bloquea.

## Umbrales medidos (no inventados)

| Métrica | Rango |
|---|---|
| Palabras | 2.900 – 4.100 (mediana 3.479) |
| H2 | 14 – 22 (mediana 19) |
| Tablas | 1 o más (97 % del archivo) |
| FAQ | 4 – 8 |
| Enlaces internos | 3 – 6 |
| Fuentes oficiales | 4 – 6 |
| Módulos HTML | 6 – 27 (mejores piezas: 16+) |

## Las tres compuertas

1. `scripts/qa.py` — estructura, voz, mercado, metadata, enlaces, recurso.
2. `scripts/hechos.py` — cada cifra contra el archivo normativo o cálculo declarado.
3. Verificación semántica contra el acto (DOF, ley, RMF, regla).

Una pieza con `datos_por_verificar` no pasa. Si el acto y el archivo se contradicen, manda el acto.

## Lo que se equivoca siempre

- **No existe una tasa única del IMSS**: son cuotas por ramo, tope de 25 UMA y prima de riesgo.
- **ISR causado ≠ retenido ≠ pagado.**
- **CFDI emitido ≠ IVA cobrado.**
- **RESICO**: recibir intereses no te vuelve socio ni accionista.
- **Una iniciativa no es una norma**: se declara su etapa legislativa.

## Comandos

```bash
python scripts/pre_vuelo.py            # ¿está todo en su sitio?
python scripts/test_qa.py              # ¿el QA aprueba lo bueno y bloquea lo malo?
python scripts/decidir.py              # plan del día
python scripts/pipeline.py --tarea task_001
python scripts/qa.py --task task_001
python scripts/auditar.py --ultimos 5
python scripts/wp_publish.py --check
```
