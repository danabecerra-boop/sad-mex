#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Cliente de Google Search Console para el pipeline SAD MEX.

**GSC no estaba «sin conectar»: Rank Math y Ahrefs no tenían SU integración activa.** El
acceso directo a la API existía desde antes: el service account `gsc-ga4-*` del proyecto
`seo-growth-automations-claude` (el mismo de GA4) ya está habilitado y ya tiene permiso
sobre las propiedades. Este script lo usa directamente, sin OAuth interactivo y sin
navegador — o sea, sirve tal cual en el VPS.

Autenticación: JWT RS256 firmado con openssl (no hace falta `google-auth` ni
`cryptography`). El token se cachea en `data/.gsc_token.json` hasta que expira.

Uso:
    python3 scripts/gsc.py --top-queries
    python3 scripts/gsc.py --paginas --dias 28
    python3 scripts/gsc.py --declives          # la señal de la Cola 2
    python3 scripts/gsc.py --consulta "salario minimo" --dias 90
"""
import json, os, sys, time, base64, subprocess, tempfile, argparse, urllib.request, urllib.parse

HOME = os.environ.get("SAD_MEX_HOME") or os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CRED = (os.environ.get("GA4_CREDENTIALS_PATH")
        or os.path.expanduser("~/ga4-credentials.json"))
TOKEN_CACHE = os.path.join(HOME, "data", ".gsc_token.json")
API = "https://searchconsole.googleapis.com/webmasters/v3"
# Un solo token para las dos APIs: el service account lo es también de GA4, así que se piden
# los dos scopes juntos. Con solo el de GSC, Analytics responde
# «403 Request had insufficient authentication scopes» — que fue el error real que apareció
# en la primera auditoría.
SCOPE = ("https://www.googleapis.com/auth/webmasters.readonly "
         "https://www.googleapis.com/auth/analytics.readonly")

# Propiedad y prefijo por defecto: el blog de México.
PROPIEDAD = "sc-domain:siemprealdia.co"
PREFIJO_DOM = "/mexico/"


# --------------------------------------------------------------------------- #
# Autenticación
# --------------------------------------------------------------------------- #
def _b64(x: bytes) -> bytes:
    return base64.urlsafe_b64encode(x).rstrip(b"=")


def token(force: bool = False) -> str:
    """Devuelve un access token válido, reusando el cacheado mientras no expire."""
    if not force and os.path.exists(TOKEN_CACHE):
        try:
            t = json.load(open(TOKEN_CACHE, encoding="utf-8"))
            if t.get("expira_en", 0) > time.time() + 60:
                return t["access_token"]
        except Exception:
            pass

    d = json.load(open(CRED, encoding="utf-8"))
    cabecera = _b64(json.dumps({"alg": "RS256", "typ": "JWT"}).encode())
    ahora = int(time.time())
    cuerpo = _b64(json.dumps({
        "iss": d["client_email"], "scope": SCOPE, "aud": d["token_uri"],
        "iat": ahora, "exp": ahora + 3600,
    }).encode())
    sin_firma = f"{cabecera.decode()}.{cuerpo.decode()}".encode()

    # openssl en vez de una librería de criptografía: así el script corre en cualquier
    # máquina sin instalar nada, que es la condición para que viva en el VPS.
    with tempfile.NamedTemporaryFile("w", suffix=".pem", delete=False) as f:
        f.write(d["private_key"])
        pem = f.name
    try:
        firma = subprocess.run(["openssl", "dgst", "-sha256", "-sign", pem],
                               input=sin_firma, capture_output=True, check=True).stdout
    finally:
        os.unlink(pem)

    jwt = sin_firma + b"." + _b64(firma)
    req = urllib.request.Request(
        d["token_uri"],
        data=urllib.parse.urlencode({
            "grant_type": "urn:ietf:params:oauth:grant-type:jwt-bearer",
            "assertion": jwt.decode()}).encode())
    with urllib.request.urlopen(req, timeout=45) as r:
        tok = json.load(r)
    os.makedirs(os.path.dirname(TOKEN_CACHE), exist_ok=True)
    json.dump({"access_token": tok["access_token"],
               "expira_en": time.time() + tok.get("expires_in", 3600)},
              open(TOKEN_CACHE, "w", encoding="utf-8"))
    return tok["access_token"]


# --------------------------------------------------------------------------- #
# Consultas
# --------------------------------------------------------------------------- #
def _rango(dias: int, desplazamiento: int = 0):
    """Fechas ISO. GSC cierra los datos con ~2 días de retraso: se descuentan."""
    from datetime import date, timedelta
    fin = date.today() - timedelta(days=2 + desplazamiento * dias)
    ini = fin - timedelta(days=dias - 1)
    return ini.isoformat(), fin.isoformat()


def consultar(dimensiones, dias=28, desplazamiento=0, prefijo=PREFIJO_DOM,
              propiedad=PROPIEDAD, limite=500, filtro_consulta=None, token_forzado=None):
    """Ejecuta searchAnalytics.query y devuelve las filas."""
    ini, fin = _rango(dias, desplazamiento)
    cuerpo = {"startDate": ini, "endDate": fin,
              "dimensions": dimensiones, "rowLimit": limite,
              "type": "web"}
    filtros = []
    if prefijo:
        filtros.append({"dimension": "page", "operator": "contains", "expression": prefijo})
    if filtro_consulta:
        filtros.append({"dimension": "query", "operator": "contains",
                        "expression": filtro_consulta})
    if filtros:
        cuerpo["dimensionFilterGroups"] = [{"filters": filtros}]

    req = urllib.request.Request(
        f"{API}/sites/{urllib.parse.quote(propiedad, safe='')}/searchAnalytics/query",
        data=json.dumps(cuerpo).encode(),
        headers={"Authorization": f"Bearer {token_forzado or token()}",
                 "Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=60) as r:
        return json.load(r).get("rows", []), ini, fin


def _fila(r, dims):
    claves = [d.get("keys", [""])[0] for d in [r]][0] if False else r.get("keys", [])
    etiqueta = " | ".join(claves)[:70]
    return (f"  {r.get('clicks', 0):>6.0f} clics  {r.get('impressions', 0):>8.0f} impr  "
            f"CTR {r.get('ctr', 0) * 100:>5.1f} %  pos {r.get('position', 0):>5.1f}   {etiqueta}")


# --------------------------------------------------------------------------- #
# Informes
# --------------------------------------------------------------------------- #
def top_queries(dias, prefijo, limite):
    filas, ini, fin = consultar(["query"], dias=dias, prefijo=prefijo, limite=limite)
    print(f"\n【 Top consultas · {ini} → {fin} · {prefijo or 'todo el sitio'} 】")
    if not filas:
        print("  sin datos en el rango")
        return []
    for r in filas:
        print(_fila(r, ["query"]))
    return filas


def _canon(url: str) -> str:
    """Quita el ancla de una URL.

    GSC devuelve la MISMA página varias veces, una por ancla (`#Preguntas_frecuentes...`,
    `#Tabla_de_salarios...`). Sin agrupar, un informe de «top páginas» muestra el mismo
    artículo repetido y suma mal. Y hay un dato importante ahí: medido el 2026-10-08,
    **el 28 % de las impresiones del blog venían de URLs con ancla y producían el 0,25 %
    de los clics** (189.398 impresiones → 9 clics en 28 días). Es visibilidad que no
    convierte, y merece mirarse aparte, no esconderse dentro del total de la página.
    """
    return url.split("#")[0].rstrip("/")


def agrupar_por_pagina(filas):
    """Suma clics e impresiones por página canónica y separa lo que vino de anclas."""
    paginas, anclas = {}, {}
    for r in filas:
        url = r["keys"][0]
        destino = anclas if url.split("#")[0] != url else paginas
        k = _canon(url)
        d = destino.setdefault(k, {"clics": 0, "impresiones": 0, "pos_px": [], "n": 0})
        d["clics"] += r.get("clicks", 0)
        d["impresiones"] += r.get("impressions", 0)
        if r.get("position"):
            d["pos_px"].append((r["position"], r.get("impressions", 0)))
        d["n"] += 1
    for d in list(paginas.values()) + list(anclas.values()):
        d["pos"] = (sum(p * w for p, w in d["pos_px"]) / sum(w for _, w in d["pos_px"])
                    if d["pos_px"] else 0)
        d["ctr"] = d["clics"] / d["impresiones"] * 100 if d["impresiones"] else 0
    return paginas, anclas


def paginas(dias, prefijo, limite):
    filas, ini, fin = consultar(["page"], dias=dias, prefijo=prefijo, limite=1000)
    paginas_, anclas = agrupar_por_pagina(filas)
    orden = sorted(paginas_.items(), key=lambda x: -x[1]["impresiones"])

    print(f"\n【 Top páginas · {ini} → {fin} · agrupadas por URL canónica 】")
    for url, d in orden[:limite]:
        print(f"  {d['clics']:>6.0f} clics  {d['impresiones']:>8.0f} impr  "
              f"CTR {d['ctr']:>5.2f} %  pos {d['pos']:>5.1f}   "
              f"{url.replace('https://siemprealdia.co/mexico', '')[:56]}")

    ia = sum(d["impresiones"] for d in paginas_.values())
    ic = sum(d["clics"] for d in paginas_.values())
    fa = sum(d["impresiones"] for d in anclas.values())
    fc = sum(d["clics"] for d in anclas.values())
    print(f"\n  canónicas: {ia:>8.0f} impr · {ic:>5.0f} clics · CTR {ic / ia * 100 if ia else 0:.2f} %")
    print(f"  anclas   : {fa:>8.0f} impr · {fc:>5.0f} clics · CTR {fc / fa * 100 if fa else 0:.2f} %"
          f"   ← {fa / (ia + fa) * 100 if ia + fa else 0:.0f} % de las impresiones")
    return orden


def declives(dias, prefijo, minimo_clics=3):
    """La señal de la Cola 2: páginas que pierden clics contra el período anterior.

    Se compara por PÁGINA y no por consulta a propósito: una caída de posición en una
    consulta suele venir con la página entera moviéndose, y la página es la unidad sobre
    la que se puede actuar (actualizar el artículo).

    Y se compara por página **canónica**: sin agrupar las anclas, el mismo artículo
    aparece varias veces y las cifras no significan nada.
    """
    ca, ia1, fa1 = consultar(["page"], dias=dias, prefijo=prefijo, limite=1000)
    cb, ia2, fa2 = consultar(["page"], dias=dias, desplazamiento=1,
                             prefijo=prefijo, limite=1000)
    ahora, _ = agrupar_por_pagina(ca)
    antes, _ = agrupar_por_pagina(cb)

    cambios = []
    for url in set(ahora) | set(antes):
        a, b = ahora.get(url, {}), antes.get(url, {})
        ca_, cb_ = a.get("clics", 0), b.get("clics", 0)
        if max(ca_, cb_) < minimo_clics:
            continue
        cambios.append({
            "url": url, "clics_ahora": ca_, "clics_antes": cb_,
            "delta_clics": ca_ - cb_,
            "impr_ahora": a.get("impresiones", 0), "impr_antes": b.get("impresiones", 0),
            "pos_ahora": round(a.get("pos", 0), 1), "pos_antes": round(b.get("pos", 0), 1),
        })
    cambios.sort(key=lambda x: x["delta_clics"])

    print(f"\n【 Declives por página · {ia1}→{fa1}  vs  {ia2}→{fa2} 】")
    print("  (la señal de la Cola 2: esto es lo que hay que actualizar)")
    caidas = [c for c in cambios if c["delta_clics"] < 0]
    if not caidas:
        print("  sin caídas por encima del mínimo")
    for c in caidas[:15]:
        # Un clic que cae puede ser por dos cosas opuestas: menos visibilidad (bajan las
        # impresiones) o menos conversión de la que ya había (baja el CTR). Distinguirlo
        # es la diferencia entre reescribir el título y pelear por posición.
        d_impr = c["impr_ahora"] - c["impr_antes"]
        causa = "perdió visibilidad" if d_impr < -abs(c["impr_antes"]) * 0.05 else "bajó el CTR"
        print(f"  {c['delta_clics']:>+6.0f} clics  ({c['clics_antes']:.0f}→{c['clics_ahora']:.0f})"
              f"  impr {c['impr_antes']:.0f}→{c['impr_ahora']:.0f} ({d_impr:+.0f})"
              f"  pos {c['pos_antes']}→{c['pos_ahora']}"
              f"   {c['url'].replace('https://siemprealdia.co/mexico/', '')[:34]}"
              f"  «{causa}»")

    print(f"\n【 Ganadores 】")
    for c in [c for c in reversed(cambios) if c["delta_clics"] > 0][:8]:
        print(f"  {c['delta_clics']:>+6.0f} clics  ({c['clics_antes']:.0f}→{c['clics_ahora']:.0f})"
              f"  pos {c['pos_antes']}→{c['pos_ahora']}"
              f"   {c['url'].replace('https://siemprealdia.co/mexico/', '')[:40]}")
    return caidas


def propiedades():
    req = urllib.request.Request(f"{API}/sites", headers={"Authorization": f"Bearer {token()}"})
    with urllib.request.urlopen(req, timeout=45) as r:
        return json.load(r).get("siteEntry", [])


def main() -> int:
    ap = argparse.ArgumentParser(description="Search Console para SAD MEX (service account)")
    ap.add_argument("--top-queries", action="store_true")
    ap.add_argument("--paginas", action="store_true")
    ap.add_argument("--declives", action="store_true", help="señal de la Cola 2")
    ap.add_argument("--propiedades", action="store_true")
    ap.add_argument("--consulta", help="filtrar por una consulta que contenga este texto")
    ap.add_argument("--dias", type=int, default=28)
    ap.add_argument("--prefijo", default=PREFIJO_DOM, help="prefijo de URL ('' = todo el sitio)")
    ap.add_argument("--limite", type=int, default=25)
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args()

    if not os.path.exists(CRED):
        print(f"✗ faltan las credenciales: {CRED}")
        return 1

    if a.propiedades:
        print("【 Propiedades visibles para el service account 】")
        for s in propiedades():
            print(f"  {s.get('permissionLevel'):20s} {s.get('siteUrl')}")
        return 0

    if a.consulta:
        filas, ini, fin = consultar(["query", "page"], dias=a.dias, prefijo=a.prefijo,
                                    limite=a.limite, filtro_consulta=a.consulta)
        print(f"\n【 «{a.consulta}» · {ini} → {fin} 】")
        for r in filas:
            print(_fila(r, ["query", "page"]))
        return 0

    if a.declives:
        caidas = declives(a.dias, a.prefijo)
        if a.json:
            print(json.dumps(caidas, ensure_ascii=False, indent=2))
        return 0

    if a.paginas:
        paginas(a.dias, a.prefijo, a.limite)
        return 0

    top_queries(a.dias, a.prefijo, a.limite)
    return 0


if __name__ == "__main__":
    sys.exit(main())
