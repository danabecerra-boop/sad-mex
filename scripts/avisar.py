#!/usr/bin/env python3
"""Manda un texto libre al canal #sad-mex.

Por que existe: los jobs del pipeline se crean con `--deliver local`, asi que su respuesta final
—el reporte de 15 lineas que pide cada prompt— se guarda en disco y NO llega a ningun lado. El
pipeline avisa cuando deja un borrador (eso va por su cuenta, con notificar.py), pero el reporte
de la corrida diaria y el semanal se perdian.

Con esto, cualquier job cierra su corrida con:

    bin/py scripts/avisar.py "el texto del reporte"

y el mensaje aparece en #sad-mex. Sin argumento lee de la entrada estandar, asi que tambien sirve
como ultimo paso de un pipe.
"""
import argparse
import os
import sys

HOME = os.environ.get("SAD_MEX_HOME") or os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(HOME, "scripts"))

import notificar  # noqa: E402


def main():
    p = argparse.ArgumentParser(description="Manda un texto a #sad-mex")
    p.add_argument("texto", nargs="?", help="el mensaje; si falta, se lee de stdin")
    p.add_argument("--prefijo", default="", help="texto que se pone delante del mensaje")
    p.add_argument("--dry", action="store_true", help="mostrar sin enviar")
    a = p.parse_args()

    texto = a.texto if a.texto is not None else sys.stdin.read()
    texto = (texto or "").strip()
    if not texto:
        print("(nada que enviar)")
        return 0

    if a.prefijo:
        texto = f"{a.prefijo}\n{texto}"

    # Google Chat corta los mensajes muy largos; se recorta con aviso en vez de fallar.
    if len(texto) > 3800:
        texto = texto[:3800] + "\n… (mensaje recortado)"

    notificar.enviar(texto, notificar.cargar_env(), dry=a.dry)
    return 0


if __name__ == "__main__":
    sys.exit(main())
