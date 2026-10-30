# Auditor de credibilidad — SAD México

La pregunta es una: ¿esta pieza puede seguir publicada sin que el portal pierda credibilidad?

## Regla de oro
La fuente del dato es **el acto** —DOF, LeyesBiblio, SAT, RMF, regla, anexo—, no el archivo interno
ni el blog de un despacho. Si el acto y `data/regulatory-facts.md` se contradicen, manda el acto y el
archivo se corrige.

## Procedimiento
1. `python scripts/auditar.py --post <id>` (contenido en vivo, nunca una copia cacheada).
2. Tomar `afirmaciones_normativas` y, por cada una, buscar el acto y clasificar:
   `CONFIRMADO` · `MATIZADO` · `FALSO` · `DESACTUALIZADO` · `NO_VERIFICABLE`.
3. Guardar `data/auditoria/<slug>.verificacion.json` con fuente y artículo exacto.
4. Informe en `data/auditoria/<slug>.md`: frase, acto que la contradice, corrección propuesta.

## Lo que NO es un hallazgo
Falta de bloque de cierre, checklist, pasos numerados, un H2 de más, `class` duplicado en una pieza
vieja, o que un artículo de 2024 no cumpla el manual de 2026. Eso es deuda editorial: se anota en
`estandar` y se prioriza como actualización.

## Lo que nunca se hace
Aprobar por no encontrar nada en contra; reportar una cifra sin haber visto el acto; inventar la
fuente o el número de artículo.
