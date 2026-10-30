#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Auditor de credibilidad de SAD México — capa independiente del productor.

Responde una sola pregunta: ¿esta pieza puede seguir publicada sin que el portal pierda
credibilidad? Mira vigencia, cifras, fuentes oficiales, voz y términos de otros mercados.
La estructura del manual (bloques, checklist, longitud) es deuda editorial: se anota aparte.

Uso:
    python scripts/auditar.py --post 7263
    python scripts/auditar.py --url https://siemprealdia.co/mexico/fiscal/recargos-sat/
    python scripts/auditar.py --ultimos 5
"""
import argparse, json, os, re, sys, urllib.error, urllib.request
from datetime import datetime

HOME = os.environ.get("SAD_MEX_HOME") or os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(HOME, "scripts"))
import hechos  # noqa: E402

UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36")
BASE = "https://siemprealdia.co/mexico"
OUT = os.path.join(HOME, "data", "auditoria")

DOMINIOS_OFICIALES = {
    "dof.gob.mx", "sat.gob.mx", "omawww.sat.gob.mx", "diputados.gob.mx", "gob.mx", "imss.gob.mx",
    "infonavit.org.mx", "portalmx.infonavit.org.mx", "inegi.org.mx", "prodecon.gob.mx",
    "hacienda.gob.mx", "shcp.gob.mx", "conasami.gob.mx", "banxico.org.mx",
}
OTRO_PAIS = {
    "DIAN": "autoridad colombiana", "SUNAT": "autoridad peruana", "AEAT": "autoridad española",
    "DGII": "autoridad dominicana", "ITBIS": "impuesto dominicano", "RNC": "registro dominicano",
    "TSS": "tesorería dominicana", "SFS": "seguro dominicano", "CCSS": "seguridad social de CR",
    "RD$": "peso dominicano", "colones": "moneda de otro país", "Guía Tributaria": "en México es Guía Fiscal",
}
RE_NORMA = re.compile(r"\b(?:Ley|Reglamento|Resoluci[óo]n|Regla|Anexo|Criterio|Decreto|RMF)\s+"
                      r"(?:del?\s+)?[A-ZÁÉÍÓÚ]?[\wáéíóúñ]*\s*\d*(?:[.,]\d+)?", re.I)
RE_ART = re.compile(r"\bart(?:[íi]culo|\.)\s*\d+[A-Z]?(?:\s*(?:fr(?:acci[óo]n|accci[óo]n)\.?|p[áa]rrafo)\s*\d+)?", re.I)
RE_FECHA = re.compile(r"\b(\d{1,2})\s+de\s+(enero|febrero|marzo|abril|mayo|junio|julio|agosto|"
                      r"septiembre|octubre|noviembre|diciembre)\s+(?:de|del)\s+(\d{4})", re.I)
RE_TITULAR_CALENDARIO = re.compile(r"calendario|obligaciones (?:fiscales|mensuales)|vencimientos?|"
                                   r"fechas? (?:clave|l[íi]mite)|plazos?", re.I)
RE_VOSEO = re.compile(r"\b(?:vos|tenés|podés|querés|sabés|hacés|decís|venís|mirá|poné|fijate)\b", re.I)
RE_USTED = re.compile(r"\b(?:usted|ustedes|revise|conozca|verifique|calcule|descargue|ingrese|"
                      r"seleccione|consulte|acceda|diríjase)\b", re.I)


def _env():
    d = {}
    p = os.path.join(HOME, ".env")
    if os.path.exists(p):
        for l in open(p, encoding="utf-8"):
            l = l.strip()
            if l and not l.startswith("#") and "=" in l:
                k, v = l.split("=", 1)
                d[k.strip()] = v.strip()
    return d


def _auth():
    import base64
    e = _env()
    if not (e.get("WP_USER") and e.get("WP_APP_PASSWORD")):
        return None
    return "Basic " + base64.b64encode(f"{e['WP_USER']}:{e['WP_APP_PASSWORD']}".encode()).decode()


def _get(url):
    h = {"User-Agent": UA}
    a = _auth()
    if a:
        h["Authorization"] = a
    with urllib.request.urlopen(urllib.request.Request(url, headers=h), timeout=90) as f:
        return f.read().decode("utf-8", "ignore")


def _post(pid):
    return json.loads(_get(f"{BASE}/wp-json/wp/v2/posts/{pid}?context=edit"))


def _oraciones(txt):
    return [s.strip() for s in re.split(r"(?<=[.;:])\s+|\n+", txt) if len(s.strip()) > 40]


def auditar(html, url, draft=None, fecha=None):
    txt = hechos.texto_visible(html)
    bajo = txt.lower()
    criticos, avisos, estandar = [], [], []
    hoy = datetime.now().year

    def C(cond, msg):
        if not cond:
            criticos.append(msg)
        return cond

    def W(cond, msg):
        if not cond:
            avisos.append(msg)
        return cond

    def E(cond, msg):
        if not cond:
            estandar.append(msg)
        return cond

    titulo = (draft or {}).get("titulo") or (draft or {}).get("h1") or url
    if isinstance(titulo, dict):
        titulo = hechos.texto_visible(titulo.get("rendered", ""))
    titulo = str(titulo)

    # 1. vigencia de la pieza
    anios_titulo = [int(y) for y in re.findall(r"\b(20\d{2})\b", titulo)]
    if anios_titulo and RE_TITULAR_CALENDARIO.search(titulo) and max(anios_titulo) < hoy:
        C(False, f"pieza de calendario de {max(anios_titulo)} publicada como vigente")
    vencidas = [f"{d}/{m}/{y}" for d, m, y in RE_FECHA.findall(txt) if int(y) < hoy]
    W(len(vencidas) < 3, f"{len(vencidas)} fecha(s) de años anteriores en el cuerpo ({vencidas[:3]})")

    # 2. afirmaciones normativas (la cola del verificador semántico)
    por_linea, completo = hechos.cargar_corpus()
    corpus = " ".join(x[0] for x in por_linea) + " " + " ".join(x[0] for x in completo)
    afirmaciones, sueltas = [], set()
    for s in _oraciones(txt):
        normas = set(m.group(0).strip() for m in RE_NORMA.finditer(s)) | set(RE_ART.findall(s))
        if not normas:
            continue
        afirmaciones.append({"normas": sorted(normas), "oracion": s[:400]})
        for n in normas:
            if re.sub(r"\s+", " ", n).strip().lower() not in corpus.lower():
                sueltas.add(n)
    ver = (draft or {}).get("verificacion_normativa") or {}
    malas = [k for k, v in ver.items() if str(v).upper() in ("NO_VERIFICABLE", "FALSO", "DEROGADO")]
    C(not malas, f"afirmaciones sin respaldo o derogadas: {malas[:4]}")

    # 3. cifras
    derivados = hechos.valores_derivados(draft or {})
    sin_respaldo = []
    for a in hechos.extraer(html):
        if a["tipo"] not in ("porcentaje", "monto"):
            continue
        norm = hechos.normalizar(a["afirmacion"])
        if hechos.respaldo(norm, por_linea, completo) or norm in derivados or hechos.clave_num(a["afirmacion"]) in derivados:
            continue
        sin_respaldo.append(a["afirmacion"])
    if (draft or {}).get("calculos_realizados"):
        C(not sin_respaldo, f"{len(sin_respaldo)} cifra(s) sin respaldo ni cálculo declarado: {sin_respaldo[:5]}")
    else:
        W(not sin_respaldo, f"{len(sin_respaldo)} cifra(s) fuera del archivo normativo: {sin_respaldo[:5]}")

    # 4. lo que no se puede decir
    for termino, motivo in OTRO_PAIS.items():
        patron = r"(?<![a-záéíóúñ])" + re.escape(termino.lower()) + r"(?![a-záéíóúñ])"
        C(not re.search(patron, bajo), f"«{termino}» en un artículo de México ({motivo})")
    C(not re.search(r"tasa\s+[úu]nica\s+del\s+imss", bajo), "presenta una «tasa única del IMSS», que no existe")

    # 5. fuentes y enlaces
    hrefs = re.findall(r'href="([^"]+)"', html)
    externos = [h for h in hrefs if h.startswith("http")]
    muertas = [h for h in externos if re.search(r"alegra\.com/mexico/(nomina|software-contable|blog)/", h)]
    C(not muertas, f"enlaces a landings que dan 404: {muertas[:3]}")
    dominios = {re.sub(r"^https?://", "", h).split("/")[0].lower() for h in externos}
    oficiales = {d for d in dominios if any(d == o or d.endswith("." + o) for o in DOMINIOS_OFICIALES)}
    C(bool(oficiales), "no cita ninguna fuente oficial mexicana: la pieza no es verificable")
    W(len(oficiales) >= 2, f"solo {len(oficiales)} dominio(s) oficial(es) citados")
    internos = [h for h in externos if "siemprealdia.co/mexico" in h]
    E(len(internos) >= 3, f"{len(internos)} enlace(s) interno(s)")

    # 6. estándar del manual (deuda, no error)
    E(len(re.findall(r"<h2[^>]*>", html, re.I)) >= 12, "menos de 12 H2")
    E(bool(re.search(r"tip-entrada", html, re.I)), "sin entradilla tip-entrada")
    E(bool(re.search(r"respuestas?\s+r[áa]pidas?", bajo)), "sin respuestas rápidas")
    E(bool(re.search(r"fuentes?\s+oficiales", bajo)), "sin bloque de fuentes oficiales")
    E(not RE_VOSEO.findall(txt), "voseo")
    E(len(RE_USTED.findall(txt)) <= 2, "registro de usted")

    return {
        "url": url, "slug": (draft or {}).get("slug") or url.rstrip("/").split("/")[-1],
        "auditado": datetime.now().isoformat(timespec="seconds"), "fecha_pieza": fecha,
        "palabras": len(txt.split()), "criticos": criticos, "avisos": avisos, "estandar": estandar,
        "afirmaciones_normativas": afirmaciones[:120], "normas_por_verificar": sorted(sueltas),
        "veredicto": "ROJO" if criticos else ("AMARILLO" if avisos else "VERDE"),
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--post", type=int)
    ap.add_argument("--url")
    ap.add_argument("--ultimos", type=int)
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args()
    os.makedirs(OUT, exist_ok=True)

    objetivos = []
    if a.post:
        d = _post(a.post)
        objetivos.append((d["link"], d, (d.get("content") or {}).get("rendered", ""), d.get("date")))
    elif a.url:
        objetivos.append((a.url, {}, _get(a.url), None))
    elif a.ultimos:
        p = json.loads(_get(f"{BASE}/wp-json/wp/v2/posts?per_page={a.ultimos}&orderby=date&order=desc"
                            f"&_fields=id,link,slug,title,date"))
        for x in p:
            d = {"slug": x["slug"], "titulo": x["title"]["rendered"]}
            objetivos.append((x["link"], d, _get(x["link"]), x["date"]))
    else:
        ap.error("indicá --post, --url o --ultimos")

    resultados, rojos = [], 0
    for url, draft, html, fecha in objetivos:
        r = auditar(html, url, draft, fecha)
        resultados.append(r)
        rojos += 1 if r["veredicto"] == "ROJO" else 0
        if not a.json:
            ic = {"ROJO": "🔴", "AMARILLO": "🟡", "VERDE": "🟢"}[r["veredicto"]]
            print(f"{ic} {r['slug'][:50]:50s} {r['veredicto']:9s} {r['palabras']:5d} pal")
            for c in r["criticos"]:
                print(f"    CRÍTICO: {c}")
            for w in r["avisos"][:3]:
                print(f"    aviso:   {w}")
        json.dump(r, open(os.path.join(OUT, f"{r['slug']}.json"), "w", encoding="utf-8"),
                  ensure_ascii=False, indent=2)
    if a.json:
        print(json.dumps(resultados, ensure_ascii=False, indent=2))
    return 1 if rojos else 0


if __name__ == "__main__":
    sys.exit(main())
