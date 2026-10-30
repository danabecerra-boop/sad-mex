# Contrato del agente de monitoreo normativo (externo)

Este pipeline **no vigila normas**. Un agente multi-país (MEX, COL, DOM, CRI) revisa DOF, SAT, IMSS,
INFONAVIT y SHCP, y deja las novedades de México en `data/inbox/*.json`.

Esquema de la tarea entrante:

```json
{
  "pais": "MX",
  "titulo": "Nueva regla de la RMF 2026 sobre ...",
  "fuente": "https://www.dof.gob.mx/...",
  "autoridad": "SAT",
  "fecha_publicacion": "2026-10-28",
  "vigencia_desde": "2026-11-01",
  "tipo": "norma | criterio | aviso | iniciativa",
  "resumen": "…",
  "tiene_plazo": true,
  "al_frente": true,
  "evidencia": ["cita textual del acto"]
}
```

Reglas:
- Solo actos oficiales. **Prensa no es norma.**
- Una iniciativa se marca `tipo: iniciativa` y nunca se presenta como vigente.
- Sin dedupe no entra: si el `titulo` o la `fuente` ya están en `data/radar/historial.jsonl`, se
  descarta.
- El pipeline decide si eso se convierte en artículo nuevo, actualización o nada. El monitor no
  decide eso.
