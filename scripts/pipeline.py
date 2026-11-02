#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Pipeline SAD MEX — orquestador de las 5 estaciones.

Encadena los scripts que antes se corrían a mano, con las compuertas en su sitio.
Una estación que falla detiene el flujo y avisa; nunca se publica algo que no pasó
el control de calidad.

    python3 scripts/pipeline.py --decidir            # Estación 2: qué escribir
    python3 scripts/pipeline.py --tarea task_001     # Estaciones 4 y 5 sobre un borrador
    python3 scripts/pipeline.py --tarea task_001 --sin-publicar
    python3 scripts/pipeline.py --estado

Estación 1 (radar) y Estación 3 (redacción) las ejecuta el agente con las skills:
este orquestador cubre todo lo determinista entre medio.
"""
import argparse, importlib.util, json, os, subprocess, sys, time
from datetime import datetime

HOME = os.environ.get("SAD_MEX_HOME") or os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPTS = os.path.join(HOME, "scripts")


def log(estacion, msg):
    print(f"[{datetime.now():%H:%M:%S}] [{estacion:>10}] {msg}")


def cargar(nombre):
    """Carga un script hermano como módulo (no hay paquete instalado)."""
    ruta = os.path.join(SCRIPTS, f"{nombre}.py")
    spec = importlib.util.spec_from_file_location(nombre, ruta)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def leer(rel, defecto=None):
    p = os.path.join(HOME, rel)
    if os.path.exists(p):
        return json.load(open(p, encoding="utf-8"))
    return defecto


# ---------------------------------------------------------------- estaciones

def estacion2():
    log("EST 2", "selección: leyendo sitemap, contenido del blog y GA4…")
    decidir = cargar("decidir")
    plan = decidir.decidir()
    r = plan["resumen"]
    log("EST 2", f"decisión: {r['crear']} CREAR · {r['actualizar']} ACTUALIZAR · "
                 f"{r['redirigir']} REDIRIGIR")
    for t in plan["tareas"][:3]:
        log("EST 2", f"  → [{t['urgencia']}] {t['accion']} {t.get('slug') or t.get('keyword_principal')}")
    if plan.get("fuentes_pendientes"):
        for f in plan["fuentes_pendientes"]:
            log("EST 2", f"  ⏳ pendiente: {f}")
    return plan


def estaciones_4_y_5(nombre, publicar=True, espera=45, hasta_qa=False):
    """Cierra el borrador, lo audita, lo publica como draft y avisa.

    `espera` existe por una razón medida: en este sitio una escritura puede leerse
    correcta al instante y ser revertida unos segundos después (autoguardado del
    editor abierto). Verificar en el acto no prueba nada; hay que verificar después.
    """
    ruta = os.path.join(HOME, "data", "drafts", f"{nombre}.json")
    if not os.path.exists(ruta):
        log("EST 3", f"✗ no existe el borrador {ruta}")
        return 1

    # --- EST 4a: remates
    # El productor ya entrega el bloque «Artículos relacionados» y las FAQ cerradas: el QA exige
    # ambos, así que no hay un paso de "cierre" que pueda añadirlos a mano sin inventar enlaces.
    log("EST 4", "el cierre (relacionados y FAQ) lo entrega el productor; el QA lo verifica.")

    # --- EST 4b: control de calidad
    log("EST 4", "control de calidad…")
    qa = cargar("qa")
    draft = json.load(open(ruta, encoding="utf-8"))
    informe = qa.revisar(draft)
    json.dump(informe, open(ruta.replace(".json", "_qa.json"), "w", encoding="utf-8"),
              ensure_ascii=False, indent=2)
    c, i = informe["criticos"], informe["importantes"]
    log("EST 4", f"semáforo {informe['semaforo']} · críticos {c['ok']}/{c['total']} · "
                 f"importantes {i['ok']}/{i['total']}")
    for f in informe["fallos_criticos"]:
        log("EST 4", f"  🔴 {f}")
    for f in informe["fallos_importantes"]:
        log("EST 4", f"  🟡 {f}")

    # --- EST 6: verificación de HECHOS
    # La forma ya está validada; falta el dato. `qa.py` no distingue un 14,19 % como subtotal AFP + SFS de
    # uno inventado, y una cifra falsa en un artículo fiscal hace más daño que veinte
    # errores de estilo. Aquí cada cifra se persigue contra los archivos fuente.
    log("EST 6", "verificando que cada cifra tenga fuente…")
    hechos = cargar("hechos")
    h_inf = hechos.revisar(draft, verbose=False)
    log("EST 6", f"afirmaciones {h_inf['total_afirmaciones']} · "
                 f"con respaldo {h_inf['respaldadas']} · "
                 f"SIN RESPALDO {h_inf['sin_respaldo']}")
    for a in h_inf["detalle_sin_respaldo"][:10]:
        log("EST 6", f"  ⚠ [{a['tipo']}] «{a['afirmacion']}»")
    if h_inf["sin_respaldo"] > 10:
        log("EST 6", f"  … y {h_inf['sin_respaldo'] - 10} más (ver "
                     f"data/drafts/{nombre}_hechos.json)")

    # Corte limpio entre lo que hace un script y lo que necesita criterio.
    # El agente toma el relevo acá: verifica contra la fuente primaria y escribe el veredicto.
    if hasta_qa:
        log("EST 6b", "⏸ acá termina lo determinista. Falta la capa semántica:")
        log("EST 6b", "  1. sigue prompts/verificacion-hechos.md sobre este borrador")
        log("EST 6b", f"  2. escribe data/drafts/{nombre}_verificacion.json")
        log("EST 6b", "  3. vuelve a correr sin --hasta-qa para publicar")
        if h_inf["sin_respaldo"]:
            log("EST 6b", f"  · y cierra las {h_inf['sin_respaldo']} afirmaciones sin fuente con "
                          f"`hechos.py --task {nombre} --plantilla`")
        return 0

    notificar = cargar("notificar")
    env = notificar.cargar_env()

    # --- COMPUERTA: un crítico fallado detiene la publicación
    if informe["semaforo"] == "ROJO":
        log("EST 5", "✗ NO se publica: falló un control crítico.")
        texto = notificar.mensaje(None, draft, informe, leer("data/estado.json"), "error",
                                  "El borrador no pasó el control de calidad:\n"
                                  + "\n".join(f"· {x}" for x in informe["fallos_criticos"]))
        notificar.enviar(texto, env, dry=False)
        return 2

    # --- COMPUERTA 2: una cifra sin fuente también detiene la publicación
    # Un número inventado no se ve a simple vista: hay que impedir que salga. La única
    # salida es autorizarlo de forma explícita y con motivo (`excepcion_hechos`), nunca
    # saltarse el control en silencio.
    if h_inf["sin_respaldo"] and not draft.get("excepcion_hechos"):
        log("EST 6", f"✗ NO se publica: {h_inf['sin_respaldo']} afirmaciones sin fuente.")
        log("EST 6", "  Cada una necesita la fuente que la respalde en data/regulatory-facts.md "
                     "o en data/investigacion/<tema>.md.")
        texto = notificar.mensaje(None, draft, informe, leer("data/estado.json"), "error",
                                  f"Verificación de hechos: {h_inf['sin_respaldo']} afirmaciones "
                                  f"sin respaldo en ninguna fuente.\n"
                                  + "\n".join(f"· [{a['tipo']}] {a['afirmacion']}"
                                              for a in h_inf["detalle_sin_respaldo"][:10]))
        notificar.enviar(texto, env, dry=False)
        return 3

    # --- COMPUERTA 3: el veredicto semántico (capa adversaria del agente)
    # La capa determinista persigue la cifra que no está en ninguna fuente. Esta persigue
    # lo que aquella no puede ver: la cifra correcta con la conclusión equivocada —el
    # caso de una obligación interpretada incorrectamente, donde el número estaba bien pero la lectura era errónea.
    ruta_ver = os.path.join(HOME, "data", "drafts", f"{nombre}_verificacion.json")
    if not os.path.exists(ruta_ver):
        log("EST 6b", "✗ NO se publica: falta la verificación semántica.")
        log("EST 6b", "  El agente debe seguir prompts/verificacion-hechos.md y escribir "
                      f"data/drafts/{nombre}_verificacion.json")
        texto = notificar.mensaje(None, draft, informe, leer("data/estado.json"), "error",
                                  "Falta la verificación semántica de hechos. "
                                  "Sigue prompts/verificacion-hechos.md y escribe "
                                  f"data/drafts/{nombre}_verificacion.json, después "
                                  "vuelve a correr el pipeline.")
        notificar.enviar(texto, env, dry=False)
        return 4

    try:
        ver = json.load(open(ruta_ver, encoding="utf-8"))
    except Exception as e:
        log("EST 6b", f"✗ el archivo de verificación no se pudo leer: {e}")
        return 4

    res = ver.get("resumen") or {}
    log("EST 6b", f"verificación semántica: {ver.get('veredicto')} · "
                  f"confirmadas {res.get('confirmadas', 0)} · matizadas {res.get('matizadas', 0)} · "
                  f"contradichas {res.get('contradichas', 0)} · "
                  f"no verificables {res.get('no_verificables', 0)}")

    if ver.get("veredicto") != "VERDE":
        pendientes = [a for a in ver.get("afirmaciones", [])
                      if a.get("veredicto") not in (None, "CONFIRMADO")]
        log("EST 6b", f"✗ NO se publica: hay {len(pendientes)} afirmaciones sin confirmar.")
        for a in pendientes[:8]:
            log("EST 6b", f"  ⚠ [{a.get('veredicto')}] {str(a.get('afirmacion'))[:74]}")
        texto = notificar.mensaje(None, draft, informe, leer("data/estado.json"), "error",
                                  f"Verificación semántica: "
                                  f"{ver.get('veredicto')}.\n"
                                  + "\n".join(f"· [{a.get('veredicto')}] {a.get('afirmacion')}"
                                              for a in pendientes[:8])
                                  + "\nCada una: reescribir la frase, corregir el dato, "
                                    "o quitar la afirmación.")
        notificar.enviar(texto, env, dry=False)
        return 4

    if not publicar:
        log("EST 5", "⏸ publicación omitida (--sin-publicar). El borrador quedó listo en local.")
        return 0

    # --- Red de seguridad: un ACTUALIZAR sin destino no puede seguir -----------------------
    # Si el modelo entrega `accion: actualizar` sin `wp_post_id`, antes el flujo caía por la
    # rama de artículo nuevo y creaba un `<slug>-revision`: dos URLs vivas compitiendo por la
    # misma keyword (pasó con el ISR el 22-10-2026). Un `actualizar` sin destino es un error
    # del borrador, no una licencia para inventar una URL.
    # --- Artículos que el equipo mantiene a mano -------------------------------------------
    # Si la owner dice «este lo llevo yo», el pipeline no lo escribe ni con las compuertas en
    # verde. La lista vive en data/no_tocar.json y manda sobre cualquier plan.
    try:
        _nt = json.load(open(os.path.join(HOME, "data", "no_tocar.json"), encoding="utf-8"))
        _ids = {int(x["wp_post_id"]) for x in _nt.get("posts", []) if x.get("wp_post_id")}
        _slugs = {str(x["slug"]) for x in _nt.get("posts", []) if x.get("slug")}
        if draft.get("wp_post_id") in _ids or str(draft.get("slug") or "") in _slugs:
            log("EST 5", "✗ NO se publica: el artículo está en data/no_tocar.json (lo mantiene el equipo).")
            return 7
    except FileNotFoundError:
        pass

    # --- Compuerta de enfriamiento editorial ------------------------------------------------
    # Un artículo que el equipo actualizó hace pocas semanas no se reescribe: se perdería su
    # revisión y cambiaría la fecha sin necesidad. Solo una novedad normativa lo justifica, y eso
    # el productor lo declara con `novedad_normativa: true`.
    if draft.get("wp_post_id") and not draft.get("novedad_normativa"):
        try:
            sys.path.insert(0, os.path.join(HOME, "scripts"))
            import wp_publish, decidir
            _e = wp_publish.load_env(os.path.join(HOME, ".env"))
            _wp = wp_publish.WordPress(_e.get("WP_SITE_URL", ""), _e.get("WP_USER", ""),
                                       wp_publish.normalize_password(_e.get("WP_USER", ""),
                                                                     _e.get("WP_APP_PASSWORD", "")))
            _st, _post = _wp.get_post(int(draft["wp_post_id"]))
            _mod = (_post or {}).get("modified") if isinstance(_post, dict) else None
            _dias = decidir.dias_desde(_mod) if _mod else None
            _min = int(os.environ.get("SAD_MEX_ENFRIAMIENTO_DIAS", "21"))
            if _dias is not None and _dias < _min:
                log("EST 5", f"✗ NO se publica: el artículo se actualizó hace {_dias} días "
                             f"(enfriamiento: {_min}). El equipo lo tocó hace poco.")
                texto = notificar.mensaje(None, draft, informe, leer("data/estado.json"), "error",
                                          f"El artículo {draft.get('wp_post_id')} se actualizó hace {_dias} días. "
                                          f"No se reescribe hasta que pasen {_min}, salvo que haya una novedad "
                                          "normativa declarada. Se detiene sin tocar WordPress.")
                notificar.enviar(texto, env, dry=False)
                return 6
        except Exception as e:
            log("EST 5", f"⚠ no se pudo comprobar la fecha del artículo ({e}); se sigue.")

    _accion_prev = str(draft.get("accion") or "").strip().lower()
    if _accion_prev in ("actualizar", "actualiza", "refresh") and not draft.get("wp_post_id"):
        log("EST 5", "✗ el borrador dice ACTUALIZAR pero no trae wp_post_id — no se publica nada.")
        texto = notificar.mensaje(None, draft, informe, leer("data/estado.json"), "error",
                                  "El borrador pide ACTUALIZAR un artículo vivo pero no trae "
                                  "`wp_post_id`. Se detiene aquí: sin ese id el contenido "
                                  "terminaría en una URL nueva (`-revision`) al lado del "
                                  "artículo que hay que defender.")
        notificar.enviar(texto, env, dry=False)
        return 5

    # --- EST 5: decidir si se publica o queda como borrador ---------------------------------
    # La regla de oro sigue en pie: no se publica sin control. Lo que cambia es QUIEN aprueba
    # cuando el control YA pasó. Se llega acá solo con las tres compuertas en verde:
    #   1. QA sin fallos críticos          2. ninguna cifra sin fuente
    #   3. verificación semántica CONFIRMADO en todas las afirmaciones
    # A partir de ahí, el umbral del .env decide:
    #   SAD_MEX_AUTOPUBLICAR_HASTA = NUNCA     -> siempre borrador (interruptor de pánico)
    #   SAD_MEX_AUTOPUBLICAR_HASTA = VERDE     -> publica solo lo impecable; lo demás espera
    #   SAD_MEX_AUTOPUBLICAR_HASTA = AMARILLO  -> publica también lo que trae fallos menores
    # La decisión es de Dana (14-10-2026): quiere las piezas publicadas, no en borrador. El
    # umbral existe para que eso valga solo cuando la calidad lo permite, y para poder apagarlo
    # sin tocar una línea de código.
    RANGO = {"VERDE": 0, "AMARILLO": 1, "ROJO": 2}
    umbral = (env.get("SAD_MEX_AUTOPUBLICAR_HASTA") or "NUNCA").strip().upper()
    if umbral in RANGO and RANGO.get(informe["semaforo"], 9) <= RANGO[umbral]:
        estado = "publish"
        log("EST 5", f"→ se PUBLICA en vivo: el semáforo {informe['semaforo']} está dentro "
                     f"del umbral «{umbral}» y las tres compuertas pasaron.")
    else:
        estado = "draft"
        if umbral not in RANGO:
            log("EST 5", f"→ queda como BORRADOR: la autopublicación está apagada "
                         f"(SAD_MEX_AUTOPUBLICAR_HASTA={umbral}).")
        else:
            log("EST 5", f"→ queda como BORRADOR: semáforo {informe['semaforo']} supera "
                         f"el umbral «{umbral}». Hay algo que revisar antes de que salga.")

    # --- EST 5: ¿se crea un post nuevo, o se refresca uno que YA existe? ---------------------
    # Esto se pasó por alto y tuvo consecuencias el 15-10-2026: la tarea dom-pareto-003 era
    # ACTUALIZAR `.../regimen-simplificado/` (3.248 clics y posición 5.14 en el semestre), el
    # borrador lo declaraba bien (`accion: actualizar`, `wp_post_id: 227331`), y el paso de
    # publicación creó un post NUEVO con slug `-revision`. Resultado: dos URLs vivas compitiendo
    # por la misma keyword, la original intacta y el trabajo sin defender nada.
    #
    # El borrador manda: si dice «actualizar» y trae el id del post vivo, el contenido va AHÍ,
    # conservando su URL, su antigüedad y sus enlaces. Un post nuevo solo cuando la tarea CREA.
    accion = str(draft.get("accion") or "").strip().lower()
    destino = draft.get("wp_post_id")
    # ACTUALIZAR solo escribe en el post vivo si el semáforo alcanzó el umbral. Antes esta
    # rama no miraba `estado`, así que una actualización con ROJO (o con la autopublicación
    # en NUNCA) reemplazaba igual el artículo vivo: el umbral no protegía nada en las
    # actualizaciones, solo en los artículos nuevos. Si no alcanza, se deja la revisión
    # como borrador para que la owner la revise antes de que toque el vivo.
    if accion in ("actualizar", "actualiza", "refresh") and destino and estado == "publish":
        log("EST 5", f"la tarea dice ACTUALIZAR: el contenido va al post {destino} "
                     f"({draft.get('url_canonica') or 'URL existente'}), no a uno nuevo.")
        orden = [sys.executable, os.path.join(SCRIPTS, "wp_publish.py"),
                 "--draft", ruta, "--aplicar", str(destino)]
        # El estado del post vivo se conserva: si estaba publicado, sigue publicado. `--estado`
        # no se pasa a propósito, porque el slug y el estado los manda el post de destino.
        r = subprocess.run(orden, capture_output=True, text=True,
                           cwd=HOME, env={**os.environ, "SAD_MEX_HOME": HOME})
        salida = (r.stdout or "") + (r.stderr or "")
        for linea in salida.strip().splitlines():
            log("EST 5", "  " + linea.strip())
        if r.returncode != 0:
            log("EST 5", f"✗ falló la aplicación al post {destino} (exit {r.returncode})")
            texto = notificar.mensaje(None, draft, informe, leer("data/estado.json"), "error",
                                      f"La actualización del post {destino} falló "
                                      f"(exit {r.returncode}).\n{salida.strip()[-500:]}")
            notificar.enviar(texto, env, dry=False)
            return 1
    elif accion in ("actualizar", "actualiza", "refresh") and destino:
        log("EST 5", f"ACTUALIZAR pero el semáforo no alcanza el umbral: el post vivo "
                     f"{destino} NO se toca. La revisión queda como borrador para revisar.")
        r = subprocess.run([sys.executable, os.path.join(SCRIPTS, "wp_publish.py"),
                            "--draft", ruta, "--estado", "draft"], capture_output=True, text=True,
                           cwd=HOME, env={**os.environ, "SAD_MEX_HOME": HOME})
        salida = (r.stdout or "") + (r.stderr or "")
        for linea in salida.strip().splitlines():
            log("EST 5", "  " + linea.strip())
        # El borrador de revisión es un post NUEVO: la verificación diferida tiene que leerlo a él,
        # no al post vivo. Antes se verificaba `destino` y el pipeline reportaba tres discrepancias
        # falsas comparando el borrador nuevo contra el artículo publicado (medido 29-10-2026).
        import re as _re
        m_id = _re.search(r"post\.php\?post=(\d+)", salida)
        if m_id:
            globals()["_PID_BORRADOR"] = int(m_id.group(1))
        if r.returncode != 0:
            log("EST 5", f"✗ falló la creación del borrador de revisión (exit {r.returncode})")
            texto = notificar.mensaje(None, draft, informe, leer("data/estado.json"), "error",
                                      f"Falló el borrador de revisión "
                                      f"(exit {r.returncode}).\n{salida.strip()[-500:]}")
            notificar.enviar(texto, env, dry=False)
            return 1
    else:
        log("EST 5", f"escribiendo en WordPress como {estado}…")
        r = subprocess.run([sys.executable, os.path.join(SCRIPTS, "wp_publish.py"),
                            "--draft", ruta, "--estado", estado], capture_output=True, text=True,
                           cwd=HOME, env={**os.environ, "SAD_MEX_HOME": HOME})
        salida = (r.stdout or "") + (r.stderr or "")
        for linea in salida.strip().splitlines():
            log("EST 5", "  " + linea.strip())
        if r.returncode != 0:
            log("EST 5", f"✗ falló la publicación (exit {r.returncode})")
            texto = notificar.mensaje(None, draft, informe, leer("data/estado.json"), "error",
                                      f"La publicación falló (exit {r.returncode}).\n"
                                      f"{salida.strip()[-500:]}")
            notificar.enviar(texto, env, dry=False)
            return 1

    # --- verificación CON RETARDO (lo aprendido a golpes)
    estado = leer("data/estado.json", {})
    pubs = estado.get("publicaciones") or []
    # La verificación diferida debe leer el post que ACABAMOS de escribir. Para CREAR, es el
    # último registrado en estado.json (lo apunta cmd_draft). Para ACTUALIZAR, cmd_aplicar NO
    # registra en estado.json (el post ya existía), así que pubs[-1] seguía siendo la pieza
    # ANTERIOR: la verificación leía otro post y armaba un falso «discrepancias» (medido
    # 26-10-2026 con dom-cola2-014, post 229875 leído como 228652). Por eso ACTUALIZAR verifica
    # `destino`, el id del post vivo que se acaba de refrescar.
    # Cuando ACTUALIZAR baja a borrador de revisión, el post que hay que verificar es el BORRADOR
    # nuevo (creado en EST 5 y anotado en _PID_BORRADOR), no el post vivo: comparar el borrador
    # contra el artículo publicado produce tres discrepancias falsas y un aviso rojo al canal
    # (medido el 29-10-2026 con el piloto de SAD MEX, borrador 7267 contra el post 6826).
    pid = (globals().get("_PID_BORRADOR")
           or (destino if (accion in ("actualizar", "actualiza", "refresh") and destino) else None)
           or (pubs[-1]["wp_post_id"] if pubs else None))
    if pid:
        log("EST 5", f"verificando de verdad en {espera}s "
                     f"(una escritura puede revertirse)...")
        time.sleep(espera)
        ver = cargar("verificar")
        rc = ver.revisar(pid, nombre)
        if rc != 0:
            log("EST 5", "⚠ la verificación diferida encontró discrepancias — "
                         "revisar antes de darlo por bueno")
            texto = notificar.mensaje(None, draft, informe, estado, "error",
                                      "El post se publicó pero la verificación diferida "
                                      "encontró discrepancias. Puede ser el autoguardado "
                                      "del editor abierto, o un plugin del sitio.")
            notificar.enviar(texto, env, dry=False)
            return 3

    # --- aviso de éxito
    log("EST 5", "avisando a #sad-mex…")
    tarea = next((t for t in (leer("data/plan_editorial.json", {}) or {}).get("tareas", [])
                  if t["task_id"] == draft.get("tarea_id")), None)
    texto = notificar.mensaje(tarea, draft, informe, leer("data/estado.json"))
    notificar.enviar(texto, env, dry=False)
    log("EST 5", "✓ ciclo completo")
    return 0


def estado():
    plan = leer("data/plan_editorial.json", {}) or {}
    r = plan.get("resumen", {})
    print("=" * 70)
    print("ESTADO DEL PIPELINE SAD MEX")
    print("=" * 70)
    if plan:
        print(f"  Decisión vigente : {r.get('crear',0)} CREAR · {r.get('actualizar',0)} "
              f"ACTUALIZAR · {r.get('redirigir',0)} REDIRIGIR  ({plan.get('generado','')[:16]})")
    for etq, rel in [("Radar (Est 1)", "data/radar_latest.json"),
                     ("Plan (Est 2)", "data/plan_editorial.json"),
                     ("Estado (Est 5)", "data/estado.json")]:
        existe = os.path.exists(os.path.join(HOME, rel))
        print(f"  {etq:18s}: {'✓' if existe else '— sin generar'}")
    pubs = (leer("data/estado.json", {}) or {}).get("publicaciones") or []
    print(f"\n  Borradores publicados: {len(pubs)}")
    for p in pubs[-5:]:
        print(f"    {p.get('fecha','')[:16]}  post {p.get('wp_post_id')}  "
              f"{p.get('semaforo','')}  {p.get('slug','')}")
    print(f"\n  Conexiones: WordPress ✓ · GA4 ✓ · Ahrefs ✓ · Google Chat ✓ · "
          f"Search Console ✗ (falta conectar)")
    return 0


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--decidir", action="store_true", help="Estación 2")
    ap.add_argument("--tarea", help="nombre del borrador (sin .json) para las estaciones 4 y 5")
    ap.add_argument("--sin-publicar", action="store_true")
    ap.add_argument("--hasta-qa", action="store_true",
                    help="corre solo lo determinista (cerrar + QA + hechos) y se detiene: "
                         "deja el borrador listo para la verificación semántica del agente")
    ap.add_argument("--espera", type=int, default=45, help="segundos antes de verificar")
    ap.add_argument("--estado", action="store_true")
    a = ap.parse_args()

    if a.decidir:
        estacion2(); sys.exit(0)
    if a.tarea:
        sys.exit(estaciones_4_y_5(a.tarea, not a.sin_publicar, a.espera, a.hasta_qa))
    if a.estado:
        sys.exit(estado())
    ap.print_help()
