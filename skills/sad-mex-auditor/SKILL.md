---
name: sad-mex-auditor
description: "Use when auditing SAD México credibility: verifies each normative claim against the act itself (DOF, SAT, ley, RMF), hunts false or outdated statements, and reports only real errors without touching the article."
version: 1.0.0
author: Dana Becerra (Content Manager, Alegra)
license: MIT
metadata:
  hermes:
    tags: [alegra, sad, sad-mex, auditoria, credibilidad, sat]
    related_skills: [sad-mex-blog, regulatory-analysis]
---

# SAD México — auditor de credibilidad

Capa independiente del productor. Responde una sola pregunta:

> **¿Esta pieza puede seguir publicada sin que el portal pierda credibilidad?**

## Qué es y qué no es un hallazgo

| Sí | No |
|---|---|
| tasa, plazo, tope o monto equivocado | que falte un bloque del manual |
| norma derogada presentada como vigente | que no haya checklist o pasos numerados |
| plazo vencido presentado como futuro | `class` duplicado (defecto heredado) |
| institución o trámite de otro país | que un H2 esté de más |
| cifra que no se rastrea a ninguna fuente | que falten enlaces internos |
| «tasa única de IMSS» o cualquier simplificación falsa | que la pieza sea vieja y no cumpla el manual nuevo |

## Cómo se corre

```bash
python scripts/auditar.py --post 7263
python scripts/auditar.py --url https://siemprealdia.co/mexico/fiscal/recargos-sat/
python scripts/auditar.py --ultimos 5
```

El JSON trae `afirmaciones_normativas`: cada frase que cita una ley, artículo, regla o anexo. Esa es
la cola de trabajo del verificador semántico.

## Verificación semántica

Por cada afirmación: buscar el acto (DOF, LeyesBiblio, RMF, regla, anexo), leer el artículo citado y
clasificar `CONFIRMADO`, `MATIZADO`, `FALSO`, `DESACTUALIZADO` o `NO_VERIFICABLE`. Guardar en
`data/auditoria/<slug>.verificacion.json` con la fuente.

Reglas:

- **La fuente es el acto**, no `data/regulatory-facts.md` ni el blog de un despacho.
- Si no se encontró el acto: `NO_VERIFICABLE`. Nunca `CONFIRMADO` por omisión.
- **Auditar el contenido en vivo**: un extracto guardado puede describir un texto que ya cambió.
- El auditor **no edita**: propone y la owner corrige.

## Cómo se reporta

Solo si hay `FALSO`, `DESACTUALIZADO` o un enlace oficial roto:

```
🔴 Credibilidad · <título>
· FALSO: «<frase del artículo>»
  El art. X de <acto> dice: «<texto>». Fuente: <url>
  Corrección: <qué poner>
URL: <editor>
```

Si todo está confirmado, no se manda nada.
