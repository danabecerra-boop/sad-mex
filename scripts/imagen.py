#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Imagen destacada de SAD MEX por el Gateway de IA de Alegra (LiteLLM).

**Por qué el gateway y no otra vía.** El Gateway de Alegra es la vía oficial y presupuestada:
el modelo `alegra-image` está habilitado para el equipo, cuesta entre 1 y 3 centavos por imagen
y se descuenta del presupuesto de la persona. Usarlo mantiene la automatización dentro de las
reglas de la casa en vez de depender de una herramienta externa.

**El prompt no se escribe a mano: lo arma el script.** La plantilla obligatoria de SAD MEX
(`prompts/sistema.md` §8.1) vive acá dentro, así que la regla se cumple por construcción y no
porque alguien se acuerde. Se pasa solo `--tema`.

**Sobre el tamaño.** El gateway ofrece 1024x1024, 1536x1024 y 1024x1536. Ninguno es 16:9. La
regla de SAD MEX pide 16:9, así que se pide 1536x1024 (3:2), se recorta al centro a 16:9 y se
reduce a 1024x576 con promedio de caja. Todo en Python puro: en el VPS no hay Pillow y no
queremos instalar nada.

Uso:
    python3 scripts/imagen.py --tema "las incapacidades laborales y el pago de planilla" \\
                              --salida data/img-incapacidad.png
    python3 scripts/imagen.py --editar-de data/img-incapacidad.png \\
                              --cambio "cambia el fondo por una bodega, no cambies a la persona"
    python3 scripts/imagen.py --comprobar      # ¿está configurado el gateway?
"""
import os, re, sys, json, zlib, base64, struct, argparse, tempfile, subprocess, urllib.request, urllib.error

HOME = os.environ.get("SAD_MEX_HOME") or os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BASE_POR_DEFECTO = "https://alegra-litellm.alegra.com/v1"
MODELO_IMAGEN = "alegra-image"
SIZE_POR_DEFECTO = "1536x1024"      # 3:2, el horizontal más grande que ofrece el gateway
ANCHO_FINAL, ALTO_FINAL = 1024, 576  # 16:9, la regla de SAD MEX

# La plantilla obligatoria de la owner, literal. El tema se sustituye.
PLANTILLA = ("Genera una imagen hiperrealista con aspecto 16:9 que haga referencia a {tema}, "
             "la imagen para SAD MEX le debe hablar al contador mexicano; no puede tener caricaturas ni texto.")

# Exigencias de la plantilla, explicitas para el modelo.
REGLAS = ("Fotografia hiperrealista, no una ilustracion. Si aparecen personas, son personas reales. "
          "SIN caricaturas, SIN ilustracion, SIN dibujo animado, SIN estilo vectorial ni 3D, "
          "SIN texto ni letras legibles, SIN logotipos. Camara full frame, luz natural, "
          "texturas reales de piel, tela, papel y metal. Que le hable al empresario: una escena "
          "de trabajo creible, sobria, sin dramatizar.")

# POR QUE ESTO EXISTE, y no una descripcion fija del sujeto.
# La version anterior prescribia el sujeto entero —«un empresario o empresaria latinoamericano de
# mediana edad, con camisa clara y expresion seria, en una oficina moderna y luminosa con
# escritorio, documentos y una computadora portatil abierta»— y el resultado fue que TODAS las
# portadas del blog salieron siendo la misma foto: el tema cambiaba, la escena no. Dana lo vio en
# «Lo mas reciente»: tres articulos distintos, tres veces el mismo hombre barbudo frente a una
# laptop. El sujeto NO se prescribe: se deriva del tema, y se prohibe repetir lo ya usado.
VARIEDAD = (
    "La escena tiene que ser ESPECIFICA de este tema y DISTINTA de las que ya usa el blog. "
    "Elegi el enfoque que mejor le sirva al tema sin repetir los anteriores: "
    "(a) una persona en su puesto de trabajo; (b) dos personas revisando algo juntas; "
    "(c) solo las manos y el objeto del tema —un documento, una calculadora, una boleta, una pantalla—; "
    "(d) un plano general del lugar de trabajo sin nadie; (e) un detalle de un objeto que represente el tema. "
    "Varia tambien quien aparece (mujer, hombre, joven, mayor) y el lugar (oficina, local comercial, "
    "bodega, escritorio de contabilidad, oficina en casa). Nunca la misma composicion dos veces seguidas.")


# --------------------------------------------------------------------------- #
# Configuración
# --------------------------------------------------------------------------- #
def cargar_env(ruta=None):
    """Lee el .env tolerando `export `, comillas y BOM."""
    d = {}
    for r in ([ruta] if ruta else [os.path.join(HOME, ".env"),
                                   os.path.expanduser("~/.env")]):
        if not r or not os.path.exists(r):
            continue
        for linea in open(r, encoding="utf-8-sig", errors="ignore"):
            linea = linea.strip()
            if not linea or linea.startswith("#") or "=" not in linea:
                continue
            k, v = linea.split("=", 1)
            d[re.sub(r"^export\s+", "", k.strip())] = v.strip().strip('"').strip("'")
    # El entorno gana sobre el archivo: en el VPS la llave vendrá exportada.
    for k in ("LITELLM_API_KEY", "LITELLM_BASE_URL"):
        if os.environ.get(k):
            d[k] = os.environ[k]
    return d


def _llave_de_hermes():
    """Busca la llave del gateway en el `config.yaml` de Hermes.

    Motivo: el agente ya habla con `alegra-litellm.alegra.com/v1` para sus modelos, así que
    la llave del gateway **ya existe** en la máquina, en `custom_providers`. Leerla de ahí
    evita pedirle a la persona una credencial que ya está puesta.

    Prioridad: `.env` del proyecto (portable, es el que viaja al VPS) > entorno > acá. En el
    VPS esta última opción no aplica, por eso el `.env` manda.
    """
    import glob
    candidatos = [os.path.join(os.environ.get("LOCALAPPDATA", ""), "hermes", "config.yaml"),
                  os.path.expanduser("~/.config/hermes/config.yaml"),
                  os.path.expanduser("~/AppData/Local/hermes/config.yaml")]
    candidatos += glob.glob(os.path.join(os.environ.get("LOCALAPPDATA", ""),
                                         "hermes", "config.yaml"))
    for f in candidatos:
        if not f or not os.path.exists(f):
            continue
        try:
            txt = open(f, encoding="utf-8", errors="ignore").read()
        except OSError:
            continue
        m = re.search(r"custom_providers:.*?base_url:\s*https://alegra-litellm\.alegra\.com/v1"
                      r"\s*\n\s*api_key:\s*(\S+)", txt, re.S)
        if m:
            return m.group(1).strip().strip('"').strip("'")
    return ""


def config():
    e = cargar_env()
    key = (e.get("LITELLM_API_KEY", "") or "").strip()
    if not key:
        key = os.environ.get("LITELLM_API_KEY", "").strip() or _llave_de_hermes()
    return key, (e.get("LITELLM_BASE_URL", "") or BASE_POR_DEFECTO).rstrip("/")


# --------------------------------------------------------------------------- #
# Prompt
# --------------------------------------------------------------------------- #
def armar_prompt(tema, escena=None):
    """Arma el prompt completo.

    `escena` es la descripcion concreta de lo que se ve, elegida a partir del articulo (por ejemplo
    La escena debe ser mexicana y coherente con el tema (por ejemplo, una contadora revisa una obligación del SAT junto a una calculadora y papeles de trabajo).
    """
    partes = [PLANTILLA.format(tema=tema).strip()]
    if escena:
        partes.append(f"Escena concreta: {escena}.")
    partes.append(REGLAS)
    partes.append(VARIEDAD)

    # Anti-repeticion: lo que ya usa el blog se nombra explicitamente. Un "no te repitas" generico
    # no alcanza; el modelo necesita saber QUE no repetir.
    recientes = [r["escena"] for r in _registro() if r.get("escena")][:3]
    if recientes:
        partes.append("Ya se usaron en el blog estas escenas, NO las repitas: " + " | ".join(recientes) + ".")
    return " ".join(partes)


# --------------------------------------------------------------------------- #
# Registro de escenas ya usadas (anti-repeticion)
# --------------------------------------------------------------------------- #
RUTA_REGISTRO = os.path.join(HOME, "data", "imagenes_usadas.json")


def _registro():
    try:
        d = json.load(open(RUTA_REGISTRO, encoding="utf-8"))
        return d if isinstance(d, list) else []
    except (OSError, ValueError):
        return []


def registrar_escena(escena, tema, media_id=None, salida=None):
    """Anota la escena para que la proxima portada no la repita."""
    reg = _registro()
    reg.insert(0, {"escena": escena, "tema": tema, "media_id": media_id,
                   "archivo": os.path.basename(salida) if salida else None})
    os.makedirs(os.path.dirname(RUTA_REGISTRO), exist_ok=True)
    with open(RUTA_REGISTRO, "w", encoding="utf-8") as f:
        json.dump(reg[:40], f, ensure_ascii=False, indent=2)
    return reg[0]


# --------------------------------------------------------------------------- #
# PNG en Python puro (sin Pillow)
# --------------------------------------------------------------------------- #
def _desfiltrar(tipo, linea, anterior, canales, paso):
    """Aplica el filtro de la línea, in situ. Los 5 filtros del estándar PNG."""
    if tipo == 0:
        return
    for i in range(len(linea)):
        izq = linea[i - canales] if i >= canales else 0
        arr = anterior[i]
        dga = anterior[i - canales] if i >= canales else 0
        if tipo == 1:
            linea[i] = (linea[i] + izq) & 255
        elif tipo == 2:
            linea[i] = (linea[i] + arr) & 255
        elif tipo == 3:
            linea[i] = (linea[i] + ((izq + arr) >> 1)) & 255
        elif tipo == 4:
            p = izq + arr - dga
            pa, pb, pc = abs(p - izq), abs(p - arr), abs(p - dga)
            pr = izq if (pa <= pb and pa <= pc) else (arr if pb <= pc else dga)
            linea[i] = (linea[i] + pr) & 255
        else:
            raise ValueError(f"filtro PNG desconocido: {tipo}")


def leer_png(ruta):
    """Devuelve (ancho, alto, canales, bytearray_de_pixeles). PNG 8 bits, sin entrelazar."""
    d = open(ruta, "rb").read()
    if d[:8] != b"\x89PNG\r\n\x1a\n":
        raise ValueError("no es un PNG")
    pos, idat, w, h, bd, ct, inter = 8, b"", None, None, None, None, None
    while pos < len(d):
        ln = struct.unpack(">I", d[pos:pos + 4])[0]
        typ = d[pos + 4:pos + 8]
        datos = d[pos + 8:pos + 8 + ln]
        if typ == b"IHDR":
            w, h, bd, ct, _, _, inter = struct.unpack(">IIBBBBB", datos)
        elif typ == b"IDAT":
            idat += datos
        elif typ == b"IEND":
            break
        pos += 12 + ln
    if bd != 8:
        raise ValueError(f"solo se soporta PNG de 8 bits (el archivo trae {bd})")
    if inter:
        raise ValueError("PNG entrelazado: no soportado")
    if ct not in (2, 6):
        raise ValueError(f"solo PNG RGB o RGBA (color_type={ct})")
    canales = 3 if ct == 2 else 4
    crudo = zlib.decompress(idat)
    paso, salida, anterior, i = w * canales, bytearray(), bytearray(w * canales), 0
    for _ in range(h):
        f = crudo[i]; i += 1
        linea = bytearray(crudo[i:i + paso]); i += paso
        _desfiltrar(f, linea, anterior, canales, paso)
        salida += linea
        anterior = linea
    return w, h, canales, salida


def escribir_png(ruta, w, h, canales, pixeles):
    """Reescribe un PNG con filtro 0 en todas las líneas."""
    ct = 2 if canales == 3 else 6
    paso = w * canales
    crudo = b"".join(b"\x00" + bytes(pixeles[y * paso:(y + 1) * paso]) for y in range(h))

    def trozo(tipo, datos):
        return (struct.pack(">I", len(datos)) + tipo + datos
                + struct.pack(">I", zlib.crc32(tipo + datos) & 0xffffffff))

    open(ruta, "wb").write(
        b"\x89PNG\r\n\x1a\n"
        + trozo(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, ct, 0, 0, 0))
        + trozo(b"IDAT", zlib.compress(crudo, 6))
        + trozo(b"IEND", b""))


def a_16_9(ruta_in, ruta_out, ancho=ANCHO_FINAL, alto=ALTO_FINAL):
    """Recorta al centro a 16:9 y reduce con promedio de caja.

    Un recorte y no un estirado: estirar deforma a las personas, que es exactamente lo que la
    regla de la owner quiere evitar («le debe hablar al empresario»). Se descarta lo que sobra
    arriba y abajo, que en estas escenas suele ser techo y escritorio.
    """
    w, h, ch, px = leer_png(ruta_in)
    # 1) recorte centrado al aspecto 16:9
    objetivo_h = min(h, round(w * 9 / 16))
    y0 = (h - objetivo_h) // 2
    recorte = bytearray()
    paso = w * ch
    for y in range(y0, y0 + objetivo_h):
        recorte += px[y * paso:(y + 1) * paso]

    # 2) reducción por promedio de caja a 1024x576
    if (w, objetivo_h) != (ancho, alto):
        nuevo = bytearray(ancho * alto * ch)
        for y in range(alto):
            sy0, sy1 = y * objetivo_h // alto, max(y * objetivo_h // alto + 1,
                                                   (y + 1) * objetivo_h // alto)
            for x in range(ancho):
                sx0, sx1 = x * w // ancho, max(x * w // ancho + 1, (x + 1) * w // ancho)
                n = (sy1 - sy0) * (sx1 - sx0)
                for c in range(ch):
                    acc = 0
                    for yy in range(sy0, sy1):
                        base = yy * w * ch
                        for xx in range(sx0, sx1):
                            acc += recorte[base + xx * ch + c]
                    nuevo[(y * ancho + x) * ch + c] = acc // n
        escribir_png(ruta_out, ancho, alto, ch, nuevo)
    else:
        escribir_png(ruta_out, w, objetivo_h, ch, recorte)
    return ancho, alto


# --------------------------------------------------------------------------- #
# Gateway
# --------------------------------------------------------------------------- #
def _post(url, cuerpo, key, timeout=300):
    req = urllib.request.Request(
        url, data=json.dumps(cuerpo, ensure_ascii=False).encode("utf-8"),
        headers={"Authorization": f"Bearer {key}",
                 "Content-Type": "application/json; charset=utf-8"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return json.load(r), None
    except urllib.error.HTTPError as e:
        detalle = e.read().decode("utf-8", "ignore")[:400]
        ayudas = {401: "la llave está mal o la borraron — hay que generarla de nuevo",
                  403: "el equipo no tiene acceso al modelo alegra-image (pedirlo a IT)",
                  429: "se agotó el presupuesto del mes"}
        return None, f"HTTP {e.code}: {detalle}  {ayudas.get(e.code, '')}".strip()
    except Exception as e:
        return None, f"fallo de conexión: {e}"


def generar(prompt, size, destino, key, base):
    d, err = _post(f"{base}/images/generations",
                   {"model": MODELO_IMAGEN, "prompt": prompt, "size": size}, key)
    if err:
        return None, err
    b64 = (d.get("data") or [{}])[0].get("b64_json", "")
    if not b64:
        return None, f"respuesta sin imagen: {json.dumps(d)[:200]}"
    crudo = os.path.join(tempfile.gettempdir(), "_gw.png")
    open(crudo, "wb").write(base64.b64decode(b64))
    try:
        w, h = a_16_9(crudo, destino)
        return destino, f"{w}x{h}"
    finally:
        try:
            os.unlink(crudo)
        except OSError:
            pass


def editar(prompt, imagen, destino, key, base):
    """Edición con curl: /images/edits es multipart y urllib lo hace incómodo y frágil."""
    with tempfile.NamedTemporaryFile("w", suffix=".txt", delete=False,
                                     encoding="utf-8") as f:
        f.write(prompt)
        pf = f.name
    try:
        r = subprocess.run(
            ["curl", "-s", f"{base}/images/edits",
             "-H", f"Authorization: Bearer {key}",
             "-F", f"model={MODELO_IMAGEN}", "-F", f"prompt=<{pf}",
             "-F", f"image=@{imagen}"], capture_output=True, text=True, timeout=300)
        try:
            d = json.loads(r.stdout)
        except Exception:
            return None, f"respuesta ilegible: {r.stdout[:200]} {r.stderr[:200]}"
        if "error" in d:
            return None, json.dumps(d["error"], ensure_ascii=False)[:300]
        b64 = (d.get("data") or [{}])[0].get("b64_json", "")
        if not b64:
            return None, f"respuesta sin imagen: {json.dumps(d)[:200]}"
        crudo = os.path.join(tempfile.gettempdir(), "_gw_ed.png")
        open(crudo, "wb").write(base64.b64decode(b64))
        try:
            w, h = a_16_9(crudo, destino)
            return destino, f"{w}x{h}"
        finally:
            try:
                os.unlink(crudo)
            except OSError:
                pass
    finally:
        os.unlink(pf)


# --------------------------------------------------------------------------- #
def main() -> int:
    ap = argparse.ArgumentParser(description="Imagen destacada SAD MEX por el Gateway de Alegra")
    ap.add_argument("--tema", help="el tema del artículo; el prompt se arma solo")
    ap.add_argument("--escena", help="qué se ve exactamente (derivado del artículo). Sin esto la "
                                     "portada vuelve a parecerse a las anteriores: conviene pasarla")
    ap.add_argument("--prompt-directo", help="prompt literal (se salta la plantilla: usar con criterio)")
    ap.add_argument("--salida", default="data/imagen-destacada.png")
    ap.add_argument("--size", default=SIZE_POR_DEFECTO,
                    choices=["1024x1024", "1536x1024", "1024x1536"])
    ap.add_argument("--editar-de", help="imagen existente que se va a editar")
    ap.add_argument("--cambio", help="qué cambia, con --editar-de")
    ap.add_argument("--comprobar", action="store_true", help="solo verifica la configuración")
    a = ap.parse_args()

    key, base = config()

    if a.comprobar or not (a.tema or a.prompt_directo or a.editar_de):
        print("【 Gateway de IA de Alegra · comprobación 】")
        print(f"  LITELLM_BASE_URL : {base}")
        print(f"  LITELLM_API_KEY  : {'configurada ✓' if key else 'VACÍA ✗'}")
        print(f"  modelo de imagen : {MODELO_IMAGEN}")
        if not key:
            print("\n  ✗ Falta la llave. Sin ella no se puede generar nada.")
            print("    Pasos: pedir en la Wiki de Alegra el archivo")
            print("    «Conectar-LiteLLM-INSTRUCCIONES-PARA-TU-IA.txt» y seguir sus pasos,")
            print("    o pedir la llave a IT. Después va en el .env así:")
            print("       LITELLM_API_KEY=...")
            print("    y se comprueba con: python scripts/imagen.py --comprobar")
            return 2
        print("\n  ✓ Configurado.")
        return 0

    prompt = a.prompt_directo or armar_prompt(a.tema, a.escena)
    salida = os.path.abspath(a.salida)
    os.makedirs(os.path.dirname(salida), exist_ok=True)
    if os.path.exists(salida):
        print(f"  ✗ ya existe {salida} — no se sobrescribe; usá otro nombre")
        return 1

    if a.editar_de:
        if not a.cambio:
            print("  ✗ --editar-de necesita --cambio")
            return 1
        print(f"  editando {a.editar_de} …")
        r, info = editar(a.cambio, a.editar_de, salida, key, base)
    else:
        print(f"  prompt: {prompt[:110]}…")
        print(f"  generando {a.size} (tarda 15-30 s)…")
        r, info = generar(prompt, a.size, salida, key, base)

    if not r:
        print(f"  ✗ {info}")
        return 1
    kb = os.path.getsize(salida) // 1024
    print(f"  ✓ {salida}  ({info}, {kb} KB, recortada a 16:9)")

    # Se anota la escena para que la proxima portada del blog no la repita.
    if a.escena:
        registrar_escena(a.escena, a.tema or "", salida=salida)
        print(f"  · escena registrada (anti-repetición)")
    else:
        print("  ⚠ sin --escena: esta portada puede parecerse a las anteriores del blog")
    return 0


if __name__ == "__main__":
    sys.exit(main())
