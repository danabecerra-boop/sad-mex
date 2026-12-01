#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Bloque de Alegra Bot para los artículos de SAD.

El estándar (medido en el portal el 30-11-2026, artículos de diciembre de COL, MEX y DOM) es que
cada pieza enseñe al usuario a usar Alegra Bot con un pedido copiable, y enlace al agente con la
UTM del bloque. No es un banner genérico: el H2 y el pedido hablan del tema del artículo.

Uso:
    bin/py scripts/bloque_alegra_bot.py --pais col --articulo vencimientos-diciembre \\
        --h2 "¿Cómo puede ayudarte Alegra Bot a preparar los vencimientos de diciembre?" \\
        --headline "¿Tienes todo listo para los vencimientos de diciembre?" \\
        --prompt "Analiza la información disponible de mi empresa..."

    --pais      col | mex | dom
    --imprimir  (por defecto) escribe el HTML en stdout, listo para pegar en el cuerpo

Los textos que no se pasan se rellenan con una versión neutra del tema, nunca con «lorem».
"""
import argparse
import os
import re
import sys

HOME = os.environ.get("SAD_COL_HOME", "/opt/sad-col")

# La UTM del bloque de agente, tal como está en las piezas vivas de cada país.
PAISES = {
    "col": {"dominio": "colombia", "attr": "colombia", "id_prefijo": "colombia", "prefijo": "col", "autoridad": "DIAN",
            "moneda": "pesos", "formulario": "Formulario 350"},
    "mex": {"dominio": "mexico", "attr": "mexico", "id_prefijo": "mexico", "prefijo": "mex", "autoridad": "SAT",
            "moneda": "pesos", "formulario": "declaración provisional de ISR"},
    "dom": {"dominio": "rdominicana", "attr": "republica-dominicana", "id_prefijo": "dom", "prefijo": "dom",
            "autoridad": "DGII", "moneda": "pesos", "formulario": "IT-1"},
}


def url_cta(pais):
    p = PAISES[pais]
    return ("https://www.alegra.com/{dominio}/ia/agente/"
            "?utm_source=siempre_al_dia&utm_medium=referral"
            "&utm_campaign={prefijo}_allpmkt-agente-ia-alegra-global_agente"
            "&utm_term=bloque-agente&utm_content=abierta-click").format(**p)


def slug_id(texto):
    t = re.sub(r"[^a-zA-Z0-9]+", "-", texto.lower()).strip("-")
    return t[:60]


def generar(pais, articulo, h2, headline, prompt, contexto_1=None, contexto_2=None,
            contexto_3=None, subtitulo=None):
    if pais not in PAISES:
        raise SystemExit(f"✗ país desconocido: {pais} (usa col, mex o dom)")
    p = PAISES[pais]
    ruta = os.path.join(HOME, "data", "bloques", "alegra-bot.html")
    tpl = open(ruta, encoding="utf-8").read()

    base = {
        "H2": h2,
        "HEADLINE": headline or h2.rstrip("?"),
        "SUBTITULO": subtitulo or ("Con Alegra Bot puedes explorar tus registros contables y detectar "
                                   "información que conviene revisar antes de cumplir con esta obligación."),
        "PROMPT": prompt,
        "CONTEXTO_1": contexto_1 or (
            "Cumplir no depende únicamente de conocer la fecha. También exige que los registros de "
            "ingresos, compras, gastos y retenciones del periodo estén completos y bien clasificados."),
        "CONTEXTO_2": contexto_2 or (
            "puede ayudarte a explorar la información disponible en tu cuenta, identificar diferencias "
            "que requieren revisión y organizar preguntas para validar los registros antes de preparar "
            "las declaraciones."),
        "CONTEXTO_3": contexto_3 or (
            "Por ejemplo, antes de presentar la declaración del periodo puedes pedir un resumen de los "
            "conceptos contables asociados, revisar movimientos que requieran validación e identificar "
            "asuntos pendientes de conciliación."),
        "CTA_URL": url_cta(pais).replace("&", "&amp;"),
        "AUTORIDAD": p["autoridad"],
        "ID_MODULO": f"sad-{p['id_prefijo']}-agente-{slug_id(articulo)}",
        "PAIS_ATRIBUTO": p["attr"],
        "ARTICULO": articulo,
    }
    html = tpl
    for k, v in base.items():
        html = html.replace("{{" + k + "}}", v)
    faltan = re.findall(r"\{\{[A-Z0-9_]+\}\}", html)
    if faltan:
        raise SystemExit(f"✗ quedaron marcadores sin rellenar: {sorted(set(faltan))}")
    return html


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--pais", required=True, choices=sorted(PAISES))
    ap.add_argument("--articulo", required=True, help="slug del artículo (para el id del módulo)")
    ap.add_argument("--h2", required=True)
    ap.add_argument("--headline", default="")
    ap.add_argument("--prompt", required=True)
    ap.add_argument("--contexto1", default=None)
    ap.add_argument("--contexto2", default=None)
    ap.add_argument("--contexto3", default=None)
    a = ap.parse_args()
    print(generar(a.pais, a.articulo, a.h2, a.headline, a.prompt,
                  a.contexto1, a.contexto2, a.contexto3))
    return 0


if __name__ == "__main__":
    sys.exit(main())
