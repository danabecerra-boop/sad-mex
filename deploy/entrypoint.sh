#!/bin/sh
# Arranque de SAD MEX en contenedor.
#
# Hace tres cosas antes de cederle el control a s6:
#   1. Reconstruye /opt/sad-mex/.env desde las variables de entorno (los secretos viven en Coolify,
#      no en la imagen ni en el repo).
#   2. Siembra el estado de trabajo que el pipeline espera encontrar (data/ y data/inbox/).
#   3. Instala las skills y registra los jobs de cron, una sola vez: `hermes cron create` escribe en
#      /opt/data, que es volumen, así que sobreviven a los redeploys.
#
# Todo es idempotente: si el contenedor se reinicia, no duplica nada.

set -eu

SAD_MEX_HOME="${SAD_MEX_HOME:-/opt/sad-mex}"
export SAD_MEX_HOME

log() { printf '[sad-mex] %s\n' "$*"; }

# --- interruptor de pausa (PAUSA en la raíz del proyecto) ---------------------------------
# Permite detener al agente sin tocar Coolify: si existe el archivo PAUSA, el contenedor
# arranca pero no registra jobs ni ejecuta pipeline. Para reanudar, borrar el archivo.
if [ -f "$SAD_mex_HOME/PAUSA" ]; then
    log "PAUSA activa: $(head -1 "$SAD_mex_HOME/PAUSA" 2>/dev/null). El agente no trabaja."
    exec sleep infinity
fi

. "$SAD_MEX_HOME/deploy/marca-arranque.sh" 2>/dev/null || true

# --- 1. .env desde el entorno --------------------------------------------------------------
# Se escribe completo cada arranque: así, si una variable cambia en Coolify, el contenedor la toma
# sin reconstruir la imagen. Se listan solo las claves que el pipeline lee.
ENV_FILE="$SAD_MEX_HOME/.env"
: > "$ENV_FILE.chunks"
for k in WP_USER WP_APP_PASSWORD WP_SITE_URL WP_AUTH_HEADER \
         GCHAT_WEBHOOK_SADMEX \
         LITELLM_API_KEY LITELLM_BASE_URL \
         SAD_MEX_AUTOPUBLICAR_HASTA \
         GA4_CREDENTIALS_PATH GSC_SITE GSC_PREFIX; do
    eval "v=\${$k:-}"
    [ -n "$v" ] && printf '%s=%s\n' "$k" "$v" >> "$ENV_FILE.chunks"
done
mv "$ENV_FILE.chunks" "$ENV_FILE"
chmod 600 "$ENV_FILE"
log "variables escritas en .env: $(grep -c '=' "$ENV_FILE" || true)"

# Aviso explícito de lo que falta: un pipeline sin webhook no avisa, y eso no se nota hasta que
# nadie se entera de nada.
for k in WP_USER WP_APP_PASSWORD GCHAT_WEBHOOK_SADMEX LITELLM_API_KEY; do
    eval "v=\${$k:-}"
    [ -z "$v" ] && log "AVISO: $k sin valor — esa función no va a operar"
done

# Hermes vive en /opt/data: ahí van su .env y su config de modelo. Solo se escribe lo que falta,
# para no pisar una configuración hecha desde el panel.
mkdir -p /opt/data
if [ -n "${LITELLM_API_KEY:-}" ]; then
    grep -q '^LITELLM_API_KEY=' /opt/data/.env 2>/dev/null || \
        printf 'LITELLM_API_KEY=%s\n' "$LITELLM_API_KEY" >> /opt/data/.env
fi
# Se reescribe en cada arranque: es configuración derivada de las variables, no un archivo que se
# edite a mano. Antes se creaba solo si faltaba y salía SIN api_key, así que el proveedor recibía el
# marcador de relleno y respondía «LiteLLM Virtual Key expected. Received=no-key-configured» (401).
cat > /opt/data/config.yaml <<YAML
model:
  default: "${SAD_MEX_MODEL:-deepseek/deepseek-v4-flash}"
  provider: "custom"
  base_url: "${LITELLM_BASE_URL:-https://alegra-litellm.alegra.com/v1}"
  api_key: "${LITELLM_API_KEY}"
YAML
log "config de modelo escrita (incluye api_key: sin ella el proveedor da 401)"

# --- 2. Estado de trabajo ------------------------------------------------------------------
mkdir -p "$SAD_MEX_HOME/data/inbox" "$SAD_MEX_HOME/data/drafts" "$SAD_MEX_HOME/data/auditoria" \
         "$SAD_MEX_HOME/data/investigacion" "$SAD_MEX_HOME/data/radar" "$SAD_MEX_HOME/logs"
[ -f "$SAD_MEX_HOME/data/estado.json" ] || echo '{"publicaciones": []}' > "$SAD_MEX_HOME/data/estado.json"
log "estado de trabajo en $SAD_MEX_HOME/data"

# --- 3. Skills y jobs ----------------------------------------------------------------------
# Las skills del repo viven en /opt/data/skills (volumen), que es donde Hermes las busca.
for s in sad-mex-blog sad-mex-auditor; do
    if [ -d "$SAD_MEX_HOME/skills/$s" ]; then
        mkdir -p "/opt/data/skills/alegra"
        cp -r "$SAD_MEX_HOME/skills/$s" "/opt/data/skills/alegra/" 2>/dev/null || \
            log "no se pudo copiar la skill $s"
    fi
done

if command -v hermes >/dev/null 2>&1; then
    # bash, no sh: el instalador usa BASH_SOURCE para ubicar el proyecto. Con `sh` (dash) la ruta
    # se resolvía como `/` y los jobs se creaban sin Workdir y sin los scripts --no-agent.
    if bash "$SAD_MEX_HOME/deploy/instalar_jobs.sh" >/tmp/jobs.log 2>&1; then
        log "jobs verificados: $(grep -c '^  +' /tmp/jobs.log || true) nuevo(s), $(grep -c '^  =' /tmp/jobs.log || true) ya existían"
    else
        log "AVISO: el instalador de jobs falló — revisar /tmp/jobs.log"
        tail -5 /tmp/jobs.log 2>/dev/null || true
    fi
else
    log "AVISO: no encuentro el CLI de Hermes; los jobs no se registran"
fi

# --- 4. planificador -----------------------------------------------------------------------
# El ticker de cron vive DENTRO del gateway. En un contenedor no hay systemd que lo levante, así
# que `hermes cron run` responde «Scheduler is not ready» y los jobs no se disparan nunca: se ven
# programados y activos, y no corren. Se lanza aquí, en segundo plano, y se comprueba el latido.
if command -v hermes >/dev/null 2>&1; then
    if hermes cron status 2>/dev/null | grep -qiE "ticker heartbeat: *[0-9]"; then
        log "planificador ya activo"
    else
        nohup hermes gateway run >/var/log/sad-mex-gateway.log 2>&1 &
        i=0
        while [ "$i" -lt 30 ]; do
            hermes cron status 2>/dev/null | grep -qiE "ticker heartbeat: *[0-9]" && break
            i=$((i+1)); sleep 2
        done
        if hermes cron status 2>/dev/null | grep -qiE "ticker heartbeat: *[0-9]"; then
            log "planificador activo — $(hermes cron status 2>/dev/null | grep -iE "ticker heartbeat: *[0-9]" | head -1 | sed 's/^ *//')"
        else
            # Segunda vía: el backend (`hermes serve`) también lleva el ticker en proceso. Se prueba
            # solo si el gateway no dio latido, para no tener dos planificadores compitiendo.
            log "el gateway no dio latido; probando el backend en proceso"
            nohup hermes serve --port 0 >/var/log/sad-mex-serve.log 2>&1 &
            j=0
            while [ "$j" -lt 20 ]; do
                hermes cron status 2>/dev/null | grep -qiE "ticker heartbeat: *[0-9]" && break
                j=$((j+1)); sleep 2
            done
            if hermes cron status 2>/dev/null | grep -qiE "ticker heartbeat: *[0-9]"; then
                log "planificador activo por el backend — $(hermes cron status 2>/dev/null | grep -iE "ticker heartbeat: *[0-9]" | head -1 | sed 's/^ *//')"
            else
                # Tercera vía, la que no depende de ningún servicio: un tick propio cada minuto.
                # `hermes cron tick` ejecuta lo que esté vencido, así que con este bucle los jobs
                # corren igual aunque el gateway no arranque en el contenedor.
                log "arrancando tick propio cada 60 s"
                (
                    while true; do
                        hermes cron tick >>/var/log/sad-mex-tick.log 2>&1
                        sleep 60
                    done
                ) &
                sleep 3
                if hermes cron status 2>/dev/null | grep -qiE "ticker heartbeat: *[0-9]"; then
                    log "planificador activo por tick propio"
                else
                    log "AVISO: sin latido del planificador; revisar /var/log/sad-mex-tick.log"
                    tail -3 /var/log/sad-mex-tick.log 2>/dev/null | sed 's/^/  tick: /'
                    tail -3 /var/log/sad-mex-gateway.log 2>/dev/null | sed 's/^/  gw: /'
                fi
            fi
        fi
    fi
fi

# --- 5. s6 ---------------------------------------------------------------------------------
log "arrancando el árbol de supervisión"
exec /init /opt/hermes/docker/main-wrapper.sh "$@"

# --- 4. sincronizar el prompt de los jobs que ya existen ------------------------------------
# `hermes cron create` guarda el prompt DENTRO del job, y ese registro vive en /opt/data (volumen):
# sobrevive a los redeploys. Consecuencia medida en SAD COL el 21-11-2026: cambiar
# deploy/prompt-producir.txt en el repo NO cambiaba lo que el agente leía, y dos corridas seguidas
# siguieron con las reglas viejas. Aquí se reescribe el prompt de cada job desde su archivo, en
# cada arranque. Es idempotente y no toca horarios ni skills.
sincronizar_prompt() {
  nombre="$1"; archivo="$2"
  [ -f "$archivo" ] || return 0
  id=$(hermes cron list 2>/dev/null | awk -v n="$nombre" '
        /^[[:space:]]*[0-9a-f]{12}[[:space:]]+\[/ { id=$1 }
        /Name:/ { if ($2==n) print id }' | head -1)
  if [ -n "$id" ]; then
    if hermes cron edit "$id" --prompt "$(cat "$archivo")" >/dev/null 2>&1; then
      log "prompt sincronizado: $nombre"
    else
      log "AVISO: no se pudo sincronizar el prompt de $nombre"
    fi
  fi
}

sincronizar_prompt "sad-mex-producir"   "$SAD_MEX_HOME/deploy/prompt-producir.txt"
sincronizar_prompt "sad-mex-plan"       "$SAD_MEX_HOME/deploy/prompt-plan.txt"
sincronizar_prompt "sad-mex-auditor"    "$SAD_MEX_HOME/deploy/prompt-auditor.txt"
sincronizar_prompt "sad-mex-radar"      "$SAD_MEX_HOME/deploy/prompt-radar.txt"
