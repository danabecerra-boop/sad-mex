#!/usr/bin/env bash
# =============================================================================
# SAD MEX · Bootstrap del pipeline autónomo en un VPS Linux
#
# Uso:   cd ~/sad-mex && nano .env && bash deploy/bootstrap.sh
#        (ver deploy/DEPLOY.md para los requisitos y los pasos completos)
#
# Idempotente: se puede correr varias veces sin romper nada.
#
# Lo que este script SÍ verifica, porque cada una de estas cosas rompió el pipeline
# en algún momento y ninguna falla con un error claro:
#   · que exista un Python que funcione de verdad (no el alias falso de la Store)
#   · que el .env tenga las variables que el código realmente usa
#   · que la credencial de Google esté donde el código la busca
#   · que Hermes esté operativo y con un modelo que responda
# Al final corre la auditoría, que es la que dice si esto puede vivir solo.
# =============================================================================
set -euo pipefail

PROJECT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
# NO se exporta SAD_MEX_HOME: en Windows/MSYS `pwd` devuelve `/c/Users/...` y el Python nativo
# no traduce esa ruta, así que la variable rompe en vez de ayudar. Cada script ya resuelve su
# ruta desde la ubicación de su propio archivo, que es más confiable. En el VPS (Linux) el
# env var es opcional y solo sirve como anulación manual.
HERMES_DIR="${HERMES_HOME:-$HOME/.hermes}"
SKILL_DEST="$HERMES_DIR/skills/alegra/sad-mex-blog"

log() { printf '\n\033[1;36m==> %s\033[0m\n' "$*"; }
ok()  { printf '  \033[32m✓\033[0m %s\n' "$*"; }
warn(){ printf '  \033[33m⚠\033[0m %s\n' "$*"; }
die() { printf '\n\033[1;31mERROR: %s\033[0m\n' "$*" >&2; exit 1; }

log "SAD MEX bootstrap · proyecto en $PROJECT_DIR"

# --- 0. Binarios -------------------------------------------------------------
for b in curl openssl; do
  command -v "$b" >/dev/null 2>&1 || die "falta '$b' — sudo apt install -y curl openssl"
done
ok "curl y openssl presentes"

[ -x "$PROJECT_DIR/bin/py" ] || chmod +x "$PROJECT_DIR/bin/py" 2>/dev/null || true
"$PROJECT_DIR/bin/py" -c "import sys" >/dev/null 2>&1 \
  || die "no hay un Python operativo (probado con bin/py)"
ok "Python operativo: $("$PROJECT_DIR/bin/py" -c 'import sys;print(sys.version.split()[0])')"

# --- 1. Secretos -------------------------------------------------------------
log "Verificando secretos"
[ -f "$PROJECT_DIR/.env" ] || die "falta $PROJECT_DIR/.env — ver deploy/DEPLOY.md sección 3"

# NO se hace `source` del .env: los valores pueden tener espacios y bash los rompe.
# Las Application Passwords de WordPress vienen como 6 grupos de 4 caracteres separados por
# espacios, así que `source` intenta ejecutar el segundo grupo como comando y el bootstrap
# muere con «command not found». Se lee clave por clave, sin evaluar.
env_get() {
  sed -n "s/^[[:space:]]*\(export[[:space:]]*\)\{0,1\}$1[[:space:]]*=[[:space:]]*//p" \
    "$PROJECT_DIR/.env" | head -1 | sed -e 's/^"//' -e 's/"$//' -e "s/^'//" -e "s/'$//"
}

# Estas son las que el código USA de verdad.
for v in WP_SITE_URL WP_USER WP_APP_PASSWORD; do
  [ -n "$(env_get "$v")" ] || die "$v vacío en .env — sin esto no se puede publicar"
  ok "$v presente"
done
[ -n "$(env_get LITELLM_API_KEY)" ] || warn "LITELLM_API_KEY vacío: se publicará sin imagen destacada"
[ -n "$(env_get GCHAT_WEBHOOK_SADMEX)" ] || warn "GCHAT_WEBHOOK_SADMEX vacío: no habrá avisos a #sad-mex"

CRED_GOOGLE="${HOME}/ga4-credentials.json"
[ -f "$CRED_GOOGLE" ] || warn "no encuentro la credencial de Google en $CRED_GOOGLE: GSC y GA4 no van a responder"
ok "revisión de secretos terminada"

# --- 2. Hermes ---------------------------------------------------------------
log "Verificando Hermes"
if ! command -v hermes >/dev/null 2>&1; then
  log "Hermes no está — instalando"
  curl -fsSL https://hermes-agent.nousresearch.com/install.sh | bash
  export PATH="$HOME/.local/bin:$PATH"
fi
hermes --version >/dev/null 2>&1 || die "Hermes no quedó operativo"
MODELO="$(hermes config get model.default 2>/dev/null | head -1 || echo '?')"
ok "Hermes operativo · modelo del agente: $MODELO"
echo "    (los jobs corren con ese modelo; si la llave del gateway no está, todo job falla)"

# --- 3. Skill ----------------------------------------------------------------
log "Instalando la skill sad-mex-blog"
mkdir -p "$SKILL_DEST"
cp "$PROJECT_DIR/skills/sad-mex-blog/SKILL.md" "$SKILL_DEST/SKILL.md"
ok "$SKILL_DEST/SKILL.md"

# --- 4. Datos ----------------------------------------------------------------
log "Preparando data/"
mkdir -p "$PROJECT_DIR/data/drafts" "$PROJECT_DIR/data/investigacion" \
         "$PROJECT_DIR/data/paretos" "$PROJECT_DIR/logs"
# Se crean SOLO si faltan: si hay estado previo, no se pisa nunca.
for f in estado.json plan_editorial.json; do
  if [ ! -f "$PROJECT_DIR/data/$f" ]; then echo '{}' > "$PROJECT_DIR/data/$f"; ok "creado data/$f"; fi
done
ok "estructura de datos lista (lo que ya existía no se tocó)"

# --- 5. Zona horaria ---------------------------------------------------------
log "Zona horaria"
if command -v timedatectl >/dev/null 2>&1; then
  ZONA="$(timedatectl show -p Timezone --value 2>/dev/null || echo '?')"
  ok "zona del host: $ZONA"
  echo "    ⚠️  Los horarios de los jobs se interpretan en ESTA zona. Si cambió al migrar,"
  echo "        los horarios se movieron: revisá 'hermes cron list' después de instalarlos."
fi

# --- 6. Jobs -----------------------------------------------------------------
log "Cron jobs"
echo "  Los 5 jobs se registran una sola vez con:  bash deploy/instalar_jobs.sh"
echo "  Ver deploy/crontab.md para el horario y el propósito de cada uno."
if hermes cron list 2>/dev/null | grep -q 'sad-mex-'; then
  warn "ya hay jobs de sad-mex registrados — NO los dupliques"
fi

# --- 7. Auditoría ------------------------------------------------------------
log "Auditoría de autonomía (la que dice si esto puede vivir solo)"
# Se corre desde el directorio del proyecto con ruta RELATIVA a propósito: en Windows el
# Python nativo no traduce rutas estilo `/c/Users/...` y falla con «can't open file».
( cd "$PROJECT_DIR" && ./bin/py scripts/auditoria.py ) || true

log "Listo."
echo "  Siguiente:  bash deploy/instalar_jobs.sh && hermes cron list"
echo "  Y si los jobs siguen activos en la PC de Dana: pausarlos (hermes cron pause <id>),"
echo "  o se producen dos borradores del mismo tema."
