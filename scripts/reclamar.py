#!/usr/bin/env python3
"""Reclamo de tareas: evita que dos productores hagan el mismo articulo.

El problema que resuelve, visto en vivo el 2026-10-09: el job automatico de produccion
arranco solo (recuperacion de una corrida perdida) MIENTRAS un productor manual trabajaba
la MISMA tarea del plan. Resultado: dos borradores del mismo tema en WordPress
(posts 231182 y 231184), que ademas compiten entre si en Google: es exactamente la
canibalizacion que el plan de SEO del equipo quiere evitar.

No alcanza con que el plan marque la tarea como hecha DESPUES de publicar: entre que dos
productores eligen la misma tarea y el primero publica pasan 10 o 15 minutos, y en esa
ventana el segundo tambien la elige.

Solucion: reclamar la tarea ANTES de empezar. El reclamo es un archivo por tarea, y el
que llega segundo se encuentra el reclamo hecho y elige otra.

    bin/py scripts/reclamar.py --ver dom-cola1-003     # 0 = es tuya, 1 = ya reclamada
    bin/py scripts/reclamar.py --liberar dom-cola1-003 # 0 = liberada
    bin/py scripts/reclamar.py

Un reclamo VIEJO no bloquea para siempre: si paso el plazo (por defecto 6 horas) se
considera abandonado —un productor que murio a mitad de camino no puede condenar la tarea—
y se puede reclamar de nuevo. La alternativa (reclamo eterno) convierte un fallo en un
articulo que nunca se escribe.
"""
import argparse
import json
import os
import socket
import sys
from datetime import datetime, timedelta, timezone

HOME = os.environ.get("SAD_MEX_HOME") or os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DIR_RECLAMOS = os.path.join(HOME, "data", "reclamos")

# Un reclamo mas viejo que esto se considera abandonado. 6 horas es comodo: una produccion
# real tarda entre 10 y 30 minutos, asi que 6 horas solo se alcanzan si algo se rompio.
HORAS_VIGENCIA = 6


def _ahora():
    return datetime.now(timezone.utc)


def _ruta(task_id):
    # El task_id viene del plan; se sanea igual para que un id raro no escriba fuera de la carpeta.
    limpio = "".join(c for c in task_id if c.isalnum() or c in "-_.")[:120]
    if not limpio:
        raise SystemExit("task_id vacio o invalido")
    return os.path.join(DIR_RECLAMOS, f"{limpio}.json")


def _leer(task_id):
    r = _ruta(task_id)
    if not os.path.exists(r):
        return None
    try:
        return json.load(open(r, encoding="utf-8"))
    except (OSError, ValueError):
        return None


def _vencido(dato):
    try:
        t = datetime.fromisoformat(dato["reclamado_en"])
    except (KeyError, TypeError, ValueError):
        return True
    if t.tzinfo is None:
        t = t.replace(tzinfo=timezone.utc)
    return _ahora() - t > timedelta(hours=HORAS_VIGENCIA)


def ver(task_id, forzar=False):
    """Reclama la tarea. Devuelve 0 si quedo reclamada por este proceso, 1 si ya lo estaba."""
    os.makedirs(DIR_RECLAMOS, exist_ok=True)
    actual = _leer(task_id)

    if actual and not forzar and not _vencido(actual):
        quien = actual.get("por") or "otro productor"
        cuando = str(actual.get("reclamado_en") or "?")[:19]
        print(f"OCUPADA: '{task_id}' la reclamo {quien} el {cuando}.")
        print("Elegi OTRA tarea del plan. NO la produzcas: ya hay alguien escribiendola.")
        return 1

    if actual and _vencido(actual):
        print(f"AVISO: el reclamo anterior de '{task_id}' vencio "
              f"(mas de {HORAS_VIGENCIA} h). Se reclama de nuevo.")

    r = _ruta(task_id)
    tmp = f"{r}.tmp.{os.getpid()}"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump({
            "task_id": task_id,
            "reclamado_en": _ahora().isoformat(),
            "por": os.environ.get("SAD_MEX_PRODUCTOR") or f"{socket.gethostname()}:{os.getpid()}",
        }, f, ensure_ascii=False, indent=2)
    os.replace(tmp, r)          # reemplazo atomico: nunca se lee un archivo a medio escribir
    print(f"RECLAMADA: '{task_id}' es tuya. Podes producirla.")
    return 0


def liberar(task_id):
    r = _ruta(task_id)
    if os.path.exists(r):
        os.remove(r)
        print(f"LIBERADA: '{task_id}'.")
    else:
        print(f"'{task_id}' no estaba reclamada.")
    return 0


def listar():
    if not os.path.isdir(DIR_RECLAMOS):
        print("No hay reclamos.")
        return 0
    archivos = sorted(f for f in os.listdir(DIR_RECLAMOS) if f.endswith(".json"))
    if not archivos:
        print("No hay reclamos.")
        return 0
    print(f"Reclamos ({len(archivos)}):")
    for f in archivos:
        d = _leer(f[:-5]) or {}
        estado = "VENCIDO" if _vencido(d) else "vigente"
        print(f"  {f[:-5]:32s} {str(d.get('reclamado_en'))[:19]}  {estado:8s} {d.get('por','?')}")
    return 0


def main():
    p = argparse.ArgumentParser(description="Reclamo de tareas del pipeline SAD MEX")
    p.add_argument("--ver", metavar="TASK_ID", help="reclamar la tarea (0 = libre, 1 = ocupada)")
    p.add_argument("--liberar", metavar="TASK_ID", help="liberar una tarea reclamada")
    p.add_argument("--forzar", action="store_true", help="con --ver, ignorar un reclamo vigente")
    p.add_argument("--json", action="store_true", help="salida en JSON")
    a = p.parse_args()

    if a.liberar:
        return liberar(a.liberar)
    if a.ver:
        if a.json:
            r = ver(a.ver, forzar=a.forzar)
            print(json.dumps({"task_id": a.ver, "libre": r == 0}))
            return r
        return ver(a.ver, forzar=a.forzar)
    return listar()


if __name__ == "__main__":
    sys.exit(main())
