#!/usr/bin/env python3
"""Muestra la estructura del pool de credenciales de auth.json, SIN imprimir valores.

Se escribe como archivo y no como heredoc porque las comillas anidadas en un one-liner sobre SSH
se rompen facil y el error que sale no dice nada util.
"""
import json
import sys


def describir(o, ruta="", prof=0):
    sangria = "  " * (prof + 1)
    if isinstance(o, dict):
        for k, v in o.items():
            describir(v, f"{ruta}.{k}" if ruta else str(k), prof + 1)
    elif isinstance(o, list):
        print(f"{sangria}{ruta}: lista de {len(o)}")
        for i, it in enumerate(o[:3]):
            describir(it, f"{ruta}[{i}]", prof + 1)
    elif isinstance(o, str):
        pista = ""
        if len(o) > 20:
            pista = f"  ← empieza con {o[:4]!r}, termina con {o[-2:]!r}"
        elif len(o) < 20:
            pista = f"  = {o!r}"
        print(f"{sangria}{ruta}: texto de {len(o)} caracteres{pista}")
    else:
        print(f"{sangria}{ruta}: {type(o).__name__} = {o!r}")


def main():
    p = sys.argv[1] if len(sys.argv) > 1 else "/root/.hermes/auth.json"
    d = json.load(open(p, encoding="utf-8"))
    pool = d.get("credential_pool") or {}
    if not pool:
        print("  (no hay credential_pool)")
        return
    for nombre, valor in pool.items():
        print(f"\n  ── entrada «{nombre}» ──")
        describir(valor, "", 1)


if __name__ == "__main__":
    main()
