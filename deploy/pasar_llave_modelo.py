#!/usr/bin/env python3
"""Pasa la llave del modelo desde auth.json al .env de Hermes.

Por que existe: al clonar la configuracion a un servidor nuevo, Hermes arrancaba sin llave y el
proxy respondia:

    HTTP 401: LiteLLM Virtual Key expected. Received=no-k...ired, expected to start with 'sk-'.

O sea: la peticion salia SIN credencial. La llave estaba en `auth.json`, dentro de un pool de
credenciales del proveedor `custom`, pero el pool no se aplica solo en una maquina nueva. El
proveedor tambien acepta la variable de entorno CUSTOM_API_KEY, asi que se escribe ahi.

Regla que respeta: la llave NUNCA se imprime ni se copia al chat. Se lee de un archivo y se escribe
en otro, y solo se informa el largo.
"""
import json
import os
import re

AUTH = "/root/.hermes/auth.json"
ENV = "/root/.hermes/.env"
VAR = "CUSTOM_API_KEY"


def extraer_llave(d):
    """Busca la llave en el pool de credenciales del proveedor custom."""
    pool = d.get("credential_pool") or {}
    candidatos = []
    for nombre, valor in pool.items():
        if "custom" not in nombre and "litellm" not in nombre.lower():
            continue
        items = valor if isinstance(valor, list) else [valor]
        for it in items:
            if isinstance(it, dict):
                for campo in ("api_key", "key", "token", "secret"):
                    if isinstance(it.get(campo), str) and it[campo].startswith("sk-"):
                        candidatos.append((nombre, it[campo]))
            elif isinstance(it, str) and it.startswith("sk-"):
                candidatos.append((nombre, it))
    return candidatos


def main():
    if not os.path.isfile(AUTH):
        print(f"  ✗ no encuentro {AUTH}")
        return 1
    d = json.load(open(AUTH, encoding="utf-8"))
    encontradas = extraer_llave(d)

    if not encontradas:
        print("  ✗ no hay ninguna llave que empiece con 'sk-' en el pool de credenciales.")
        print("    Revisar a mano la estructura de auth.json.")
        return 1

    nombre, llave = encontradas[0]
    print(f"  ✓ llave encontrada en «{nombre}» ({len(llave)} caracteres, empieza con {llave[:3]}…)")
    if len(encontradas) > 1:
        print(f"    (habia {len(encontradas)} en el pool; se usa la primera)")

    # Escribir o reemplazar en el .env, sin duplicar.
    lineas = []
    if os.path.isfile(ENV):
        lineas = open(ENV, encoding="utf-8").read().splitlines()
    lineas = [l for l in lineas if not re.match(rf"\s*{VAR}\s*=", l)]
    lineas.append(f"{VAR}={llave}")
    open(ENV, "w", encoding="utf-8", newline="").write("\n".join(lineas) + "\n")
    os.chmod(ENV, 0o600)
    print(f"  ✓ escrito en {ENV} como {VAR}")
    print(f"    (el archivo queda con permisos 600: solo root lo lee)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
