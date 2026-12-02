#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Ingesta de tareas que llegan del agente de monitoreo normativo.

Este agente **no vigila normas**: otro agente (multi-país) vigiel SAT, IMSS, MT, IMSS y
publica aquí lo que hay que hacer en SAD MEX. Este script es la puerta de entrada:

    data/inbox/*.json                ← el agente de monitoreo deja sus hallazgos
    data/tareas_entrantes.json       ← cola normalizada y deduplicada (fuente del planificador)
    data/inbox/procesados/           ← los archivos ya leídos, movidos para no reprocesar

Contrato del archivo de entrada (uno o varios por corrida):

    {
      "origen": "radar-normativo",
      "pais": "dom",
      "detectado": "2026-10-29T06:00:00-04:00",
      "tareas": [
        {
          "titulo": "Aviso 06-26: prórroga de seis meses para pequeños y micros",
          "tema": "facturación electrónica",
          "norma": "Aviso 06-26",
          "url_fuente": "https://dgii.gov.do/...",
          "fecha_norma": "2026-05-06",
          "accion_sugerida": "actualizar",
          "slug_objetivo": "calendario-de-implementacion-de-facturacion-electronica",
          "urgencia": "ALTA",
          "resumen": "…"
        }
      ]
    }

Reglas:
- Solo se aceptan tareas de `pais: dom` (si el campo falta, se asume dom y se avisa).
- `url_fuente` es obligatoria: una tarea sin fuente verificable no entra.
- Se deduplica contra lo ya ingerido (misma norma + mismo slug) y se avisa de la coincidencia.
- La tarea **no** se convierte en artículo: entra al plan como Cola 0 y el productor decide
  crear o actualizar comprobando el archivo vivo (la canibalización no la decide el radar).
"""
import argparse, json, os, shutil, sys
from datetime import datetime, timezone

HOME = os.environ.get("SAD_MEX_HOME") or os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
INBOX = os.path.join(HOME, "data", "inbox")
PROCESADOS = os.path.join(INBOX, "procesados")
COLA = os.path.join(HOME, "data", "tareas_entrantes.json")


def cargar_cola():
    if os.path.exists(COLA):
        try:
            return json.load(open(COLA, encoding="utf-8"))
        except Exception:
            pass
    return {"_leeme": "Tareas que llegan del agente de monitoreo normativo. No editar a mano.",
            "actualizado": None, "tareas": []}


def clave(t):
    return (str(t.get("norma") or "").strip().lower(),
            str(t.get("slug_objetivo") or "").strip().lower(),
            str(t.get("titulo") or "").strip().lower()[:60])


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry", action="store_true", help="mostrar sin escribir")
    a = ap.parse_args()

    os.makedirs(INBOX, exist_ok=True)
    os.makedirs(PROCESADOS, exist_ok=True)
    cola = cargar_cola()
    existentes = {clave(t) for t in cola["tareas"]}
    nuevos, rechazados, leidos = [], [], 0

    for nombre in sorted(os.listdir(INBOX)):
        if not nombre.endswith(".json"):
            continue
        ruta = os.path.join(INBOX, nombre)
        try:
            data = json.load(open(ruta, encoding="utf-8"))
        except Exception as e:
            rechazados.append((nombre, f"JSON inválido: {e}"))
            continue
        leidos += 1
        pais = (data.get("pais") or "dom").lower()
        if pais not in ("mex", "mx", "mexico", "méxico"):
            rechazados.append((nombre, f"país {pais!r} — este agente solo produce para México"))
            continue
        for t in (data.get("tareas") or []):
            if not str(t.get("url_fuente") or "").startswith("http"):
                rechazados.append((nombre, f"sin url_fuente: {t.get('titulo')!r}"))
                continue
            if not str(t.get("titulo") or "").strip():
                rechazados.append((nombre, "tarea sin título"))
                continue
            k = clave(t)
            if k in existentes:
                rechazados.append((nombre, f"duplicada: {t.get('titulo')!r}"))
                continue
            existentes.add(k)
            nuevos.append({
                "task_id": f"ext-{len(cola['tareas']) + len(nuevos) + 1:03d}",
                "origen": data.get("origen") or "radar-normativo",
                "detectado": data.get("detectado") or datetime.now(timezone.utc).isoformat(timespec="seconds"),
                "accion": "ACTUALIZAR" if str(t.get("accion_sugerida", "")).lower().startswith("actual") else "CREAR",
                "cola": "Cola 0 · Entrante del monitoreo",
                "urgencia": (t.get("urgencia") or "MEDIA").upper(),
                "titulo": t["titulo"].strip()[:120],
                "tema": t.get("tema") or "",
                "norma": t.get("norma") or "",
                "url_fuente": t["url_fuente"],
                "fecha_norma": t.get("fecha_norma"),
                "slug": t.get("slug_objetivo"),
                "resumen": (t.get("resumen") or "")[:600],
                "razones": [f"monitoreo normativo: {t.get('norma') or t['titulo']}",
                            f"fuente: {t['url_fuente']}"],
            })

    if not a.dry:
        if nuevos:
            cola["tareas"].extend(nuevos)
        cola["actualizado"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
        json.dump(cola, open(COLA, "w", encoding="utf-8"), ensure_ascii=False, indent=2)
        for nombre in sorted(os.listdir(INBOX)):
            if nombre.endswith(".json"):
                shutil.move(os.path.join(INBOX, nombre), os.path.join(PROCESADOS, nombre))

    print(f"archivos leídos: {leidos} · tareas nuevas: {len(nuevos)} · rechazadas: {len(rechazados)}")
    for t in nuevos:
        print(f"  + [{t['urgencia']}] {t['accion']} · {t['titulo'][:80]}")
    for nombre, motivo in rechazados:
        print(f"  ✗ {nombre}: {motivo}")
    if not nuevos and not rechazados:
        print("  (nada en el inbox)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
