#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Garantía diaria: de lunes a viernes, a las 8:00 hay una pieza publicada y el aviso ya salió al canal.

Este job no escribe contenido. Llega a las 07:30 y hace tres cosas, en orden:

  1. Mira qué se publicó hoy (status=publish, fecha de hoy, hora del sitio).
  2. Si hay publicación y el canal no se ha avisado, manda el aviso que faltaba.
  3. Si NO hay publicación, intenta rescatar el mejor borrador que ya tiene las tres compuertas en
     verde y lo publica. Si no hay ninguno rescatable, avisa al canal con el motivo exacto: es
     preferible un día sin pieza y con la razón dicha, que una pieza inventada.

La marca del día vive en data/estado_diario.json para no escribir dos veces lo mismo.

Uso:
    python sad-mex-diario.py            # corre la garantía
    python sad-mex-diario.py --revisar  # solo informa, no publica ni avisa
"""
import json, os, subprocess, sys, urllib.parse, urllib.request, base64
from datetime import datetime, timedelta, timezone

HOME = os.environ.get("SAD_MEX_HOME") or os.path.expanduser("~/sad-mex")
BASE = "https://siemprealdia.co/mexico"
MARCA = os.path.join(HOME, "data", "estado_diario.json")
TZ_SITIO = timezone(timedelta(hours=-4))   # America/Santo_Domingo, sin horario de verano
UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36")


def env():
    d = {}
    for l in open(os.path.join(HOME, ".env"), encoding="utf-8"):
        l = l.strip()
        if l and not l.startswith("#") and "=" in l:
            k, v = l.split("=", 1)
            d[k.strip()] = v.strip()
    return d


def api(ruta):
    e = env()
    h = {"User-Agent": UA}
    if e.get("WP_USER") and e.get("WP_APP_PASSWORD"):
        h["Authorization"] = "Basic " + base64.b64encode(
            f"{e['WP_USER']}:{e['WP_APP_PASSWORD']}".encode()).decode()
    r = urllib.request.Request(BASE + ruta, headers=h)
    with urllib.request.urlopen(r, timeout=60) as f:
        return json.loads(f.read().decode("utf-8", "ignore"))


def publicados_hoy():
    hoy = datetime.now(TZ_SITIO).replace(hour=0, minute=0, second=0, microsecond=0)
    desde = hoy.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S")
    q = urllib.parse.urlencode({"after": desde, "status": "publish", "per_page": 20,
                                "_fields": "id,date,link,title,slug"})
    return api("/wp-json/wp/v2/posts?" + q)


def marca(leer=True):
    d = {"fecha": None, "aviso_enviado": False, "publicado": [], "intentos": 0}
    if os.path.exists(MARCA):
        try:
            d.update(json.load(open(MARCA, encoding="utf-8")))
        except Exception:
            pass
    hoy = datetime.now(TZ_SITIO).strftime("%Y-%m-%d")
    if d.get("fecha") != hoy:
        d = {"fecha": hoy, "aviso_enviado": False, "publicado": [], "intentos": 0}
    return d


def guardar(d):
    os.makedirs(os.path.dirname(MARCA), exist_ok=True)
    json.dump(d, open(MARCA, "w", encoding="utf-8"), ensure_ascii=False, indent=2)


def publicadas_por_el_agente():
    """IDs que el pipeline registró como publicados hoy.

    Una publicación del equipo editorial no es una publicación del agente. Contarlas juntas haría
    que la garantía diaria diera el día por cubierto cuando el agente no produjo nada: medido el
    29-10-2026, el portal tenía dos piezas publicadas por el equipo y el pipeline ninguna.
    """
    ruta = os.path.join(HOME, "data", "estado.json")
    hoy = datetime.now(TZ_SITIO).strftime("%Y-%m-%d")
    ids = set()
    try:
        for p in json.load(open(ruta, encoding="utf-8")).get("publicaciones", []):
            if str(p.get("fecha", "")).startswith(hoy):
                ids.add(p.get("wp_post_id"))
    except Exception:
        pass
    return ids


def hubo_aviso_hoy():
    """¿Ya salió un mensaje al canal hoy? Lo escribe notificar.enviar en cada envío real."""
    ruta = os.path.join(HOME, "data", "avisos_enviados.jsonl")
    hoy = datetime.now(TZ_SITIO).strftime("%Y-%m-%d")
    if not os.path.exists(ruta):
        return False
    try:
        for l in open(ruta, encoding="utf-8"):
            if l.strip() and json.loads(l).get("ts", "").startswith(hoy):
                return True
    except Exception:
        return False
    return False


def avisar(texto):
    sys.path.insert(0, os.path.join(HOME, "scripts"))
    import notificar
    return notificar.enviar(texto, notificar.cargar_env(), dry=False)


def borradores_listos():
    """Borradores con las tres compuertas en verde, del más reciente al más viejo."""
    carpeta = os.path.join(HOME, "data", "drafts")
    listos = []
    if not os.path.isdir(carpeta):
        return listos
    for f in sorted(os.listdir(carpeta), reverse=True):
        if not f.endswith("_qa.json"):
            continue
        ruta_qa = os.path.join(carpeta, f)
        base = f[:-8]
        ruta_draft = os.path.join(carpeta, base + ".json")
        ruta_hechos = os.path.join(carpeta, base + "_hechos.json")
        ruta_ver = os.path.join(carpeta, base + "_verificacion.json")
        if not (os.path.exists(ruta_draft) and os.path.exists(ruta_hechos)):
            continue
        try:
            qa = json.load(open(ruta_qa, encoding="utf-8"))
            he = json.load(open(ruta_hechos, encoding="utf-8"))
            draft = json.load(open(ruta_draft, encoding="utf-8"))
        except Exception:
            continue
        sem = str(qa.get("semaforo", "")).upper()
        if sem not in ("VERDE",):
            continue
        if he.get("sin_respaldo"):
            continue
        if os.path.exists(ruta_ver):
            try:
                v = json.load(open(ruta_ver, encoding="utf-8"))
                malos = [c for c in v.get("claims", [])
                         if str(c.get("veredicto", "")).upper() in ("FALSO", "NO_VERIFICABLE", "DESACTUALIZADO")]
                if malos:
                    continue
            except Exception:
                continue
        if draft.get("wp_post_id"):
            continue          # ya está en WordPress: no es un borrador rescatable
        listos.append((ruta_draft, draft.get("titulo") or base, sem))
    return listos


def publicar(ruta_draft, titulo):
    r = subprocess.run([sys.executable, os.path.join(HOME, "scripts", "wp_publish.py"),
                        "--draft", ruta_draft, "--estado", "publish"],
                       capture_output=True, text=True, encoding="utf-8", errors="replace",
                       cwd=HOME, env={**os.environ, "SAD_MEX_HOME": HOME})
    return r.returncode, (r.stdout or "") + (r.stderr or "")


def main():
    revisar = "--revisar" in sys.argv
    d = marca()
    hoy = publicados_hoy()
    if hoy and not d["aviso_enviado"] and hubo_aviso_hoy():
        d["aviso_enviado"] = True       # el pipeline ya avisó al publicar
        guardar(d)

    propias = publicadas_por_el_agente()
    del_agente = [p for p in hoy if p.get("id") in propias]
    del_equipo = [p for p in hoy if p.get("id") not in propias]
    if del_agente:
        print(f"hoy el agente publicó {len(del_agente)} pieza(s)"
              + (f" · el equipo publicó {len(del_equipo)}" if del_equipo else ""))
    elif del_equipo:
        print(f"hoy publicó el equipo ({len(del_equipo)}), no el agente: la pieza del agente sigue pendiente")

    if del_agente:
        if not d["aviso_enviado"] and not revisar:
            lineas = ["✅ *SAD MEX — pieza del día publicada*", ""]
            for p in del_agente[:3]:
                titulo = (p.get("title") or {}).get("rendered", "")
                lineas.append(f"· {titulo}")
                lineas.append(f"  {p.get('link')}")
            lineas.append("")
            lineas.append(f"_{len(del_agente)} publicación(es) del agente hoy._")
            avisar("\n".join(lineas))
            d["aviso_enviado"] = True
            d["publicado"] = [p.get("id") for p in del_agente]
            guardar(d)
            print(f"aviso enviado: {len(hoy)} publicación(es) hoy")
        else:
            print("modo revisión: no se avisa" if revisar else "el aviso ya salió")
        return 0

    # No hay publicación DEL AGENTE hoy (las del equipo no cuentan como propias).
    listos = borradores_listos()
    print(f"sin publicación hoy · borradores con compuertas en verde: {len(listos)}")
    margen = datetime.now(TZ_SITIO).hour * 60 + datetime.now(TZ_SITIO).minute
    if not listos:
        if margen < 7 * 60 + 50:
            print("sin pieza todavía, pero dentro del margen de las 08:00: no se avisa aún")
            return 2
        if not revisar and not d["aviso_enviado"]:
            avisar("⚠️ *SAD MEX — hoy no hay pieza publicada*\n\n"
                   "Ningún borrador llegó a las tres compuertas en verde (QA, cifras, verificación), "
                   "así que no se publicó nada. No se fuerza una pieza sin control: el motivo está en "
                   "`data/drafts/*_qa.json` y `logs/`.")
            d["aviso_enviado"] = True
            guardar(d)
        print("nada que rescatar")
        return 1

    ruta, titulo, sem = listos[0]
    print(f"rescatando: {titulo} ({sem})")
    if revisar:
        return 0
    rc, salida = publicar(ruta, titulo)
    if rc != 0:
        avisar(f"⚠️ *SAD MEX — no se pudo publicar la pieza del día*\n\n"
               f"`wp_publish.py` falló con exit {rc} sobre `{os.path.basename(ruta)}`.\n"
               f"```{salida.strip()[-400:]}```")
        d["intentos"] = d.get("intentos", 0) + 1
        guardar(d)
        return 1

    d["aviso_enviado"] = True
    d["publicado"] = ["rescatado"]
    guardar(d)
    print("publicado y avisado")
    return 0


if __name__ == "__main__":
    sys.exit(main())
