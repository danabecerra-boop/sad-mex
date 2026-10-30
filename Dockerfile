# SAD MEX sobre la imagen oficial de Hermes Agent.
#
# Por qué esta base: los jobs del pipeline son agentes de Hermes (prompts + skills + cron), no
# scripts sueltos. La imagen oficial ya trae el intérprete, el planificador y el árbol de
# supervisión (s6) que mantiene el gateway vivo dentro del contenedor.
#
# Lo que NO hace: no lleva secretos. Se inyectan como variables de entorno desde Coolify (o se
# monta el .env como archivo) y el entrypoint los escribe en /opt/sad-mex/.env al arrancar.
#
# Estado: escrito contra la documentación oficial de la imagen; **sin build real todavía**
# (la máquina de desarrollo no tiene Docker). El primer deploy en Coolify es la validación.

FROM nousresearch/hermes-agent:stable

ENV SAD_MEX_HOME=/opt/sad-mex \
    PYTHONUNBUFFERED=1 \
    TZ=America/Santo_Domingo

WORKDIR /opt/sad-mex

# El .dockerignore deja fuera .env, logs, borradores y tokens: entran por variables, nunca por COPY.
COPY . /opt/sad-mex

RUN chmod +x bin/py 2>/dev/null || true; \
    chmod +x deploy/*.sh 2>/dev/null || true; \
    chmod +x /opt/sad-mex/deploy/entrypoint.sh

# El entrypoint hace el trabajo de arranque (semilla de datos, skills, jobs) y después le pasa el
# control a `/init`, que es el PID 1 de s6. Sin `/init` primero, el gateway no arranca bien.
ENTRYPOINT ["/opt/sad-mex/deploy/entrypoint.sh"]
