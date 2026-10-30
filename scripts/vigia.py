#!/usr/bin/env python3
"""Vigia del pipeline SAD MEX: avisa SOLO cuando algo esta mal.

Por que existe: el 13-10-2026 el job de produccion fallo con "the model's reply was cut off" y
NADIE se entero. El error quedo en el log del planificador y la unica senal fue que durante
cuatro dias no aparecio ningun articulo nuevo — que es exactamente el sintoma que Dana no puede
ver, porque no esta mirando el blog todos los dias.

Un job que falla en silencio es peor que no tener el job: se cree que esta trabajando.

Patron vigia: si todo esta bien NO imprime nada, y un job sin salida no manda mensaje. Solo
habla cuando hay algo que hacer. Asi no genera ruido y, cuando llega un aviso, significa algo.

    bin/py scripts/vigia.py          # imprime solo si hay problema
    bin/py scripts/vigia.py --todo   # imprime el estado aunque este todo bien

Devuelve siempre 0: el vigia nunca es el problema.
"""
import argparse
import json
import os
import re
import sqlite3
import sys
from datetime import datetime, timedelta, timezone

HOME = os.environ.get("SAD_MEX_HOME") or os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CRON_DIR = os.path.join(os.environ.get("LOCALAPPDATA") or os.path.expanduser("~/.local/share"),
                        "hermes", "cron")
DB = os.path.join(CRON_DIR, "executions.db")

# El job de produccion. Si no corre, no hay articulos: es el que importa vigilar.
JOB_PRODUCIR = "f1ca8b5368bc"
DIAS_ESPERA_SIN_ARTICULO = 2      # dos dias habiles sin pieza nueva ya es un problema


def _ahora():
    return datetime.now(timezone.utc)


def _leer_estado():
    try:
        return json.load(open(os.path.join(HOME, "data", "estado.json"), encoding="utf-8"))
    except (OSError, ValueError):
        return {"publicaciones": []}


def _ultima_publicacion():
    pubs = _leer_estado().get("publicaciones") or []
    fechas = []
    for p in pubs:
        try:
            t = datetime.fromisoformat(str(p.get("fecha")))
        except (TypeError, ValueError):
            continue
        # `max()` revienta si se mezclan fechas con zona y sin zona, y el estado las tiene
        # de las dos formas ("2026-10-27T15:09:00-04:00" y "2026-10-23T09:12:00"). El vigia
        # se caia entero y quedaba sin avisar de nada, que es justo lo que existe para evitar.
        if t.tzinfo is None:
            t = t.replace(tzinfo=timezone.utc)
        fechas.append((t, p))
    return max(fechas)[1] if fechas else None


def _corridas_fallidas(horas=26):
    """Corridas con estado 'failed' en las ultimas N horas, leidas de la base del planificador."""
    if not os.path.exists(DB):
        return []
    desde = (_ahora() - timedelta(hours=horas)).isoformat()
    fallidas = []
    try:
        con = sqlite3.connect(f"file:{DB}?mode=ro", uri=True, timeout=5)
        cur = con.cursor()
        cols = {r[1] for r in cur.execute("PRAGMA table_info(executions)")}
        col_job = "job_id" if "job_id" in cols else None
        col_est = "status" if "status" in cols else None
        col_fec = "started_at" if "started_at" in cols else ("created_at" if "created_at" in cols else None)
        if col_job and col_est:
            q = f"SELECT {col_job}, {col_est}"
            q += f", {col_fec}" if col_fec else ", ''"
            q += f" FROM executions WHERE {col_est}='failed'"
            if col_fec:
                q += f" AND {col_fec} >= ?"
                filas = cur.execute(q, (desde,)).fetchall()
            else:
                filas = cur.execute(q).fetchall()
            fallidas = [{"job_id": f[0], "status": f[1], "cuando": str(f[2])[:16]} for f in filas]
        con.close()
    except sqlite3.Error:
        return []
    return fallidas


def _ultima_corrida(job_id=None, horas=26):
    """La corrida más reciente del planificador en las últimas N horas (cualquier estado)."""
    if not os.path.exists(DB):
        return None
    desde = (_ahora() - timedelta(hours=horas)).isoformat()
    try:
        con = sqlite3.connect(f"file:{DB}?mode=ro", uri=True, timeout=5)
        cur = con.cursor()
        cols = {r[1] for r in cur.execute("PRAGMA table_info(executions)")}
        col_job = "job_id" if "job_id" in cols else None
        col_fec = "started_at" if "started_at" in cols else ("created_at" if "created_at" in cols else None)
        col_est = "status" if "status" in cols else None
        if not (col_job and col_fec):
            return None
        est = col_est if col_est else "''"
        q = f"SELECT {col_job}, {est}, {col_fec} FROM executions WHERE {col_fec} >= ?"
        filas = cur.execute(q, (desde,)).fetchall()
        if job_id:
            filas = [f for f in filas if f[0] == job_id]
        con.close()
        return max(filas, key=lambda f: str(f[2])) if filas else None
    except sqlite3.Error:
        return None


def _avisos():
    avisos = []

    for f in _corridas_fallidas():
        marca = "  ← el que produce articulos" if f["job_id"] == JOB_PRODUCIR else ""
        avisos.append(f"Corrida FALLIDA del job {f['job_id']} el {f['cuando']}{marca}")

    # LA FALLA MAS TRAMPA: el job corre, termina en «ok» y no deja nada.
    # Paso el 13-10-2026: la corrida de las 16:17 duro 37 minutos, se trabo releyendo un archivo,
    # el guardian de bucles la corto, el agente pidio ayuda — y el job quedo registrado como `ok`
    # sin haber producido un solo articulo. Mirar solo las corridas FALLIDAS no lo detecta, porque
    # la corrida no fallo: termino. Hay que cruzar «corrio» contra «dejo algo».
    corrida = _ultima_corrida(JOB_PRODUCIR)
    ult = _ultima_publicacion()
    if corrida and ult:
        try:
            t_corrida = datetime.fromisoformat(str(corrida[2]))
            if t_corrida.tzinfo is None:
                t_corrida = t_corrida.replace(tzinfo=timezone.utc)
            t_pub = datetime.fromisoformat(str(ult.get("fecha")))
            if t_pub.tzinfo is None:
                t_pub = t_pub.replace(tzinfo=timezone.utc)
            # Si el productor corrio DESPUES de la ultima pieza y ya pasaron 3 h, corrio y no dejo nada.
            if t_corrida > t_pub and (_ahora() - t_corrida) > timedelta(hours=3):
                horas = int((_ahora() - t_corrida).total_seconds() // 3600)
                avisos.append(
                    f"El productor corrio hace {horas} h (estado '{corrida[1]}') y NO dejo ninguna pieza nueva. "
                    f"La ultima sigue siendo '{ult.get('slug')}' del {str(ult.get('fecha'))[:10]}. "
                    "Revisar el log de esa corrida: puede haberse trabado sin fallar.")
        except (TypeError, ValueError):
            pass

    if ult:
        try:
            t = datetime.fromisoformat(str(ult.get("fecha")))
            if t.tzinfo is None:
                t = t.replace(tzinfo=timezone.utc)
            dias = (_ahora() - t).days
            if dias >= DIAS_ESPERA_SIN_ARTICULO:
                avisos.append(
                    f"Sin piezas nuevas hace {dias} dias. La ultima fue '{ult.get('slug')}' "
                    f"el {str(ult.get('fecha'))[:10]} (post {ult.get('wp_post_id')}).")
        except (TypeError, ValueError):
            pass

    # Fuentes oficiales caidas: un 403 del gobierno es normal, pero si fallan muchas es otra cosa.
    # El radar guarda `fuentes_fallidas` como CONTADOR (int), no como lista: hay que tolerar las dos
    # formas, porque el formato lo decide el radar y ya cambio una vez.
    try:
        rad = json.load(open(os.path.join(HOME, "data", "radar_latest.json"), encoding="utf-8"))
        novs = rad.get("novedades") or []
        if not novs:
            avisos.append("El radar no trajo ninguna novedad en su ultima corrida.")

        ff = rad.get("fuentes_fallidas")
        if isinstance(ff, int):
            n_fallidas, nombres = ff, []
        elif isinstance(ff, (list, tuple)):
            n_fallidas, nombres = len(ff), list(map(str, ff[:5]))
        else:
            n_fallidas, nombres = 0, []

        total = rad.get("fuentes_ok") or rad.get("total_fuentes")
        if isinstance(total, int) and n_fallidas >= max(5, total // 2):
            detalle = f": {', '.join(nombres)}" if nombres else ""
            avisos.append(f"El radar no pudo leer {n_fallidas} fuentes{detalle}")
    except (OSError, ValueError):
        pass

    return avisos


def main():
    p = argparse.ArgumentParser(description="Vigia del pipeline SAD MEX")
    p.add_argument("--todo", action="store_true", help="imprimir el estado aunque este todo bien")
    p.add_argument("--no-enviar", action="store_true", help="no mandar nada a #sad-mex")
    a = p.parse_args()

    avisos = _avisos()

    if not avisos:
        if a.todo:
            ult = _ultima_publicacion()
            print("SAD MEX: todo bien.")
            if ult:
                print(f"  Ultima pieza: {ult.get('slug')} ({str(ult.get('fecha'))[:10]})")
        return 0

    texto = "⚠️ SAD MEX — revisar:\n" + "\n".join(f"· {x}" for x in avisos)
    print(texto)          # queda en el log del planificador, aunque el envio falle

    # Se avisa por el webhook del canal, NO por el `deliver` del job: los 6 jobs de SAD MEX se
    # crearon con deliver=local, asi que su salida no llega a ningun lado. Dana no se entero de
    # que el pipeline llevaba 4 dias sin producir ni de la corrida que fallo, justamente por eso.
    if not a.no_enviar:
        try:
            sys.path.insert(0, os.path.join(HOME, "scripts"))
            import notificar                                      # noqa: E402
            notificar.enviar(texto, notificar.cargar_env(), dry=False)
            print("  (enviado a #sad-mex)")
        except Exception as e:                                    # noqa: BLE001
            print(f"  (NO se pudo enviar a #sad-mex: {type(e).__name__}: {e})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
