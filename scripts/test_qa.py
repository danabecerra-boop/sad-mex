#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Calibración del QA de SAD MEX en las dos direcciones.

Un control de calidad que aprueba lo malo es peor que no tenerlo; uno que reprueba lo bueno se
termina desactivando. Este test exige las dos cosas: la pieza correcta sale VERDE y cada ruptura
sale ROJA por el motivo correcto.

    python scripts/test_qa.py
"""
import copy, json, os, re, sys

HOME = os.environ.get("SAD_MEX_HOME") or os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(HOME, "scripts"))
import qa  # noqa: E402
# Enlaces del estándar (herramienta + descargable con anchor descriptivo): el fixture los lleva
# porque el QA los exige como crítico desde el 01-12-2026.
_ENLACES = ('<p>Para aplicarlo, revisa <a href="https://www.alegra.com/mexico/contabilidad/?utm_source=siempre_al_dia&utm_medium=referral&utm_campaign=mex-herramienta-contable&utm_term=enlace-herramienta&utm_content=abierta-click" target="_blank" rel="noopener">el software contable para tu despacho</a> y descarga <a href="https://siemprealdia.co/mexico/wp-content/uploads/sites/4/2026/11/Siempre-Al-Dia-Guia-cierre-contable-y-fiscal-2026-alegra-mexico.pptx.pdf" target="_blank" rel="noopener">la guía de cierre contable y fiscal 2026 (PDF)</a>.</p>')



def parrafo(i):
    return (f"<p>En la práctica, el contador revisa el punto {i} contra el comprobante y contra la "
            f"declaración, anota la diferencia y deja el papel de trabajo con la fecha de corte. "
            f"Cuando el dato no coincide, la corrección se documenta antes de reenviar, porque el "
            f"SAT observa la consistencia entre lo emitido, lo cobrado y lo declarado.</p>")


def construir():
    partes = [
        '<!-- wp:paragraph -->',
        '<p class="tip-entrada">El CFDI 4.0 en México exige datos fiscales exactos del emisor y del '
        'receptor; si algo no coincide, el SAT rechaza el comprobante o lo marca como inconsistente '
        'frente a la declaración.</p>',
        '<!-- /wp:paragraph -->',
    ]
    for i in range(4):
        partes += ['<!-- wp:paragraph -->', parrafo(f"intro {i}"), '<!-- /wp:paragraph -->']

    partes += ['<!-- wp:heading -->', '<h2>Respuestas rápidas sobre el CFDI 4.0</h2>', '<!-- /wp:heading -->',
               '<!-- wp:html -->',
               '<div style="max-width:880px;margin:26px auto;padding:24px;border-radius:16px;background:#f4fbfa;border:1px solid #cdeee8;">',
               '<p style="margin:0 0 12px;color:#18283f;font-size:18px;font-weight:800;">Respuestas rápidas sobre el CFDI 4.0</p>',
               '<section aria-label="Respuestas rápidas">',
               '<div class="sad-card"><h3>¿Qué valida el SAT al timbrar?</h3><p>Valida el RFC, el '
               'régimen fiscal y el código postal del emisor y del receptor.</p></div>',
               '<div class="sad-card"><h3>¿Se puede corregir un CFDI emitido?</h3><p>Sí, con una '
               'nota de crédito o sustituyendo el comprobante, según el caso.</p></div>',
               '<div class="sad-card"><h3>¿Aplica a todos los contribuyentes?</h3><p>Sí, a quienes '
               'emiten comprobantes fiscales por internet.</p></div>',
               '</section>', '</div>', '<!-- /wp:html -->']

    for i in range(14):
        partes += ['<!-- wp:heading -->',
                   f'<h2>Cómo revisa el contador el punto {i} del CFDI 4.0</h2>',
                   '<!-- /wp:heading -->',
                   '<!-- wp:paragraph -->', parrafo(f"sección {i}"), '<!-- /wp:paragraph -->']

    partes += ['<!-- wp:html -->',
               '<div style="overflow-x:auto;margin:24px 0;">'
               '<table style="width:100%;border-collapse:collapse;min-width:720px;">'
               '<thead><tr style="background:#18283f;color:#fff;">'
               '<th style="padding:12px;text-align:left;">Concepto</th>'
               '<th style="padding:12px;text-align:left;">Qué se revisa</th></tr></thead><tbody>'
               '<tr><td style="padding:12px;border-bottom:1px solid #e2e8f0;">RFC del receptor</td>'
               '<td style="padding:12px;border-bottom:1px solid #e2e8f0;">Que coincida con la constancia</td></tr>'
               '<tr><td style="padding:12px;border-bottom:1px solid #e2e8f0;">Régimen fiscal</td>'
               '<td style="padding:12px;border-bottom:1px solid #e2e8f0;">Que corresponda a la actividad</td></tr>'
               '</tbody></table></div>', '<!-- /wp:html -->',
               '<!-- wp:html -->',
               '<div style="background:#eef8ff;border-left:5px solid #2f80ed;padding:20px 22px;'
               'border-radius:10px;margin:26px 0;"><strong>Regla práctica</strong>'
               '<p style="margin:8px 0 0;">Valida el RFC y el régimen antes de timbrar.</p></div>',
               '<!-- /wp:html -->',
               '<!-- wp:html -->',
               '<div style="background:#fff8e7;border:1px solid #f1d28a;border-radius:12px;'
               'padding:20px 22px;margin:26px 0;"><strong>Control previo</strong>'
               '<p style="margin:8px 0 0;">Compara el comprobante contra el pago antes de declarar.</p></div>',
               '<!-- /wp:html -->',
               '<!-- wp:html -->',
               '<div style="margin:30px 0;padding:26px;border-radius:18px;background:#18283f;color:#fff;">'
               '<div style="font-size:13px;font-weight:800;color:#62e6d5;letter-spacing:.6px;'
               'margin-bottom:10px;">RUTA DE REVISIÓN</div>'
               '<div style="font-size:21px;font-weight:800;">RFC → régimen → uso → timbrado</div></div>',
               '<!-- /wp:html -->',
               '<!-- wp:html -->',
               '<div style="max-width:840px;margin:25px auto;padding:24px;border-radius:15px;'
               'background:#18283f;color:#fff;text-align:center;">'
               '<span style="font-size:13px;color:#00d6bc;font-weight:800;">CRITERIO DE CONTROL</span>'
               '<p style="margin:10px 0 0;font-size:19px;font-weight:800;">Un comprobante, una operación</p></div>',
               '<!-- /wp:html -->',
               '<!-- wp:html -->',
               '<div style="margin:28px 0;padding:24px;border:1px solid #dce7ea;border-radius:16px;">'
               '<div style="font-weight:800;color:#18283f;margin-bottom:14px;">No confundas:</div>'
               '<div style="display:grid;gap:9px;"><div>CFDI emitido no es IVA cobrado</div>'
               '<div>ISR causado no es ISR pagado</div></div></div>',
               '<!-- /wp:html -->',
               '<!-- wp:html -->',
               '<div style="margin:25px 0;padding:20px;background:#eafbf8;border-radius:13px;'
               'color:#18283f;"><strong>Punto clave:</strong> el uso del comprobante define la deducción.</div>',
               '<!-- /wp:html -->',
               '<!-- wp:html -->',
               '<div style="margin:24px 0;padding:24px 28px;border-left:5px solid #00d6bc;'
               'background:#f6f9fc;border-radius:0 14px 14px 0;">'
               '<p style="margin:0;color:#18283f;font-size:21px;font-weight:800;line-height:1.45;">'
               'Lo que no se comprueba con el comprobante, no se comprueba con nada.</p></div>',
               '<!-- /wp:html -->']

    partes += ['<!-- wp:heading -->', '<h2>Errores frecuentes al emitir el CFDI 4.0</h2>', '<!-- /wp:heading -->',
               '<!-- wp:list -->', '<ul><li>Capturar un régimen distinto al del receptor.</li>'
               '<li>Emitir sin verificar el uso del comprobante.</li>'
               '<li>Corregir sin cancelar el comprobante anterior.</li></ul>', '<!-- /wp:list -->']

    partes += ['<!-- wp:heading -->', '<h2>Preguntas frecuentes sobre el CFDI 4.0</h2>', '<!-- /wp:heading -->',
               '<!-- wp:paragraph -->', '<p>Estas son las dudas que más llegan al despacho.</p>',
               '<!-- /wp:paragraph -->']
    for i in range(5):
        partes += ['<!-- wp:heading {"level":3} -->',
                   f'<h3>¿Pregunta {i} sobre el CFDI 4.0?</h3>', '<!-- /wp:heading -->',
                   '<!-- wp:paragraph -->', parrafo(f"respuesta {i}"), '<!-- /wp:paragraph -->']

    # Bloque de Alegra Bot (estándar del portal, 30-11-2026): se genera con el mismo script que
    # usa el productor para que la prueba no dependa de un HTML escrito a mano.
    import bloque_alegra_bot as _bot
    partes.append(_bot.generar("mex", "obligaciones-fiscales",
        "¿Cómo puede ayudarte Alegra Bot a preparar las obligaciones del periodo?",
        "¿Tienes el cierre del mes bajo control?",
        "Analiza los registros del periodo y señala las diferencias que debo revisar antes de "
        "declarar. No determines impuestos: entrégame una tabla de hallazgos y preguntas."))
    partes += ['<!-- wp:heading -->', '<h2>Artículos relacionados</h2>', '<!-- /wp:heading -->',
               '<!-- wp:paragraph -->',
               '<p>Revisa <a href="https://siemprealdia.co/mexico/fiscal/constancia-de-situacion-fiscal-csf/">la constancia de situación fiscal</a>, '
               '<a href="https://siemprealdia.co/mexico/fiscal/recargos-sat/">los recargos del SAT</a> y '
               '<a href="https://siemprealdia.co/mexico/fiscal/isr-para-sueldos-y-salarios-2026/">el ISR de sueldos</a>.</p>',
               '<!-- /wp:paragraph -->',
               '<!-- wp:paragraph -->',
               '<p>Con <a href="https://www.alegra.com/mexico/facturacion-electronica/?utm_source=siempre_al_dia&utm_medium=referral&utm_campaign=mex-cfdi-cfdi-4-0">la '
               'facturación de Alegra</a> el comprobante sale con los datos validados.</p>',
               '<!-- /wp:paragraph -->',
               '<!-- wp:heading -->', '<h2>Fuentes oficiales</h2>', '<!-- /wp:heading -->',
               '<!-- wp:list -->', '<ul>'
               '<li><a href="https://www.sat.gob.mx/consultas/50466/consulta-los-datos-de-tu-cfdi">SAT — consulta de CFDI</a></li>'
               '<li><a href="https://www.diputados.gob.mx/LeyesBiblio/pdf/LIVA.pdf">Cámara de Diputados — Ley del IVA</a></li>'
               '<li><a href="https://www.dof.gob.mx/">DOF — publicación oficial</a></li>'
               '</ul>', '<!-- /wp:list -->']

    return "\n".join(partes)


DRAFT = {
    "tarea_id": "task_prueba",
    "origen": "productor",
    "accion": "nuevo",
    "keyword_principal": "CFDI 4.0",
    "meta_title": "CFDI 4.0 en México: qué revisa el SAT y cómo corregirlo",
    "meta_description": "CFDI 4.0 en México: qué valida el SAT al timbrar, los errores más comunes con el RFC, el régimen y el uso del comprobante, y cómo corregirlos a tiempo.",
    "h1": "CFDI 4.0 en México: qué revisa el SAT y cómo corregirlo",
    "categoria_id": 1,
    "sumario": 'El CFDI 4.0 en México depende del régimen del emisor y de los datos fiscales que exige el artículo 29-A del Código Fiscal de la Federación para el comprobante. Conoce qué valida el SAT al timbrar, por qué el RFC del receptor y el uso del comprobante deben coincidir con la operación y cómo se corrige un comprobante mal emitido sin duplicar ingresos.',
    "html": construir(),
    "faqs": [{"pregunta": f"¿Pregunta {i}?", "respuesta": "Respuesta."} for i in range(5)],
    "datos_por_verificar": [],
    "recurso": {"tipo": "existente", "nombre": "Kit de migración contable México",
                "url": "https://siemprealdia.co/mexico/herramientas/kit-de-migracion-contable-mexico/"},
}

DRAFT["html"] = DRAFT["html"] + _ENLACES

CASOS = [
    ("sin entradilla", lambda d: d.update(html=d["html"].replace(' class="tip-entrada"', "")),
     "entradilla"),
    ("sin respuestas rápidas", lambda d: d.update(html=d["html"].replace("Respuestas rápidas sobre el CFDI 4.0", "Contexto general")),
     "respuestas rápidas"),
    ("término de otro país", lambda d: d.update(html=d["html"] + "<p>Ante la DIAN el trámite es distinto.</p>"),
     "DIAN"),
    ("Guía Tributaria", lambda d: d.update(html=d["html"] + "<p>Descarga la Guía Tributaria del año.</p>"),
     "Guía Tributaria"),
    ("meta sin keyword", lambda d: d.update(meta_description="Todo lo que necesitas saber sobre el "
                                                             "tema, explicado paso a paso y con ejemplos "
                                                             "prácticos para tu despacho contable en México."),
     "keyword"),
    ("sin tabla", lambda d: d.update(html=re.sub(r'<div style="overflow-x:auto;.*?</table></div>', "", d["html"], flags=re.S)),
     "tabla"),
    ("datos por verificar", lambda d: d.update(datos_por_verificar=["tasa exacta de recargos"]),
     "por verificar"),
    ("sin fuentes oficiales", lambda d: d.update(html=re.sub(r'href="https://(?:www\.)?(?:sat|diputados|dof)[^"]*"', 'href="https://example.com/"', d["html"])),
     "fuente oficial"),
    ("class duplicado", lambda d: d.update(html=d["html"].replace('<h2>', '<h2 class="wp-block-heading" class="wp-block-heading">', 1)),
     "duplicado"),
    ("sin recurso", lambda d: d.update(recurso={}, lead_magnet=None),
     "recurso"),
    ("sumario telegráfico", lambda d: d.update(sumario="CFDI 4.0 en México: todo lo que necesitas saber."),
     "sumario"),
    ("pocos H2", lambda d: d.update(html=re.sub(r"<!-- wp:heading -->\s*<h2>Cómo revisa el contador el punto \d+ del CFDI 4\.0</h2>\s*<!-- /wp:heading -->\s*(<!-- wp:paragraph -->.*?<!-- /wp:paragraph -->)+", "", d["html"], flags=re.S)),
     "H2"),
]


def main():
    base = qa.revisar(copy.deepcopy(DRAFT))
    fallos = []
    print(f"control positivo: {base['semaforo']} · {base['palabras']} palabras · {base['bloques']}")
    if base["semaforo"] == "ROJO":
        for c in base["fallos_criticos"]:
            print(f"   CRÍTICO inesperado: {c}")
        fallos.append("la pieza correcta no pasa")

    for nombre, romper, esperado in CASOS:
        d = copy.deepcopy(DRAFT)
        romper(d)
        r = qa.revisar(d)
        motivos = " ".join(r["fallos_criticos"]).lower()
        ok = r["semaforo"] == "ROJO" and esperado.lower() in motivos
        print(f"  {'✓' if ok else '✗'} {nombre:24s} → {r['semaforo']:8s} ({len(r['fallos_criticos'])} críticos)")
        if not ok:
            fallos.append(f"{nombre}: no bloqueó por «{esperado}» (quedó {r['semaforo']})")

    print()
    if fallos:
        print("✗ QA DESCALIBRADO")
        for f in fallos:
            print("   ·", f)
        return 1
    print("✓ QA CALIBRADO — la pieza correcta pasa y cada ruptura se bloquea por su motivo.")
    return 0


if __name__ == "__main__":
    sys.exit(main())

# El control debe llevar los enlaces del estándar (herramienta + descargable). Se envuelve el
# constructor en vez de editarlo: así la prueba no depende de cómo arme el HTML por dentro.
_ENLACES_CTRL = True
if "construir" in globals():
    _construir_orig = construir
    def construir():
        return _construir_orig() + _ENLACES
