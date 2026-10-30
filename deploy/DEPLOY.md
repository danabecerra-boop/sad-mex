# Llevar el pipeline SAD MEX a un VPS

Esta es la guía para que el pipeline **deje de depender de la PC de Dana**. Hoy los 6 jobs corren
en su máquina: si se apaga o se cierra Hermes, **no se ejecuta nada y no avisa**. Ese es el único
bloqueante que queda de la auditoría, y no lo arregla código.

---

## 1. Qué necesita el VPS

| | Mínimo | Recomendado | Por qué |
|---|---|---|---|
| **Sistema** | Ubuntu 22.04 LTS | **Ubuntu 24.04 LTS** | El instalador de Hermes apunta a Debian/Ubuntu. |
| **CPU** | 1 vCPU | **2 vCPU** | Cada job es un agente razonando; con 1 va, pero lento. |
| **RAM** | 2 GB | **4 GB** | Margen para el agente y la extracción de páginas. |
| **Disco** | 10 GB | **40 GB** | Logs de ejecución, imágenes y copias. |
| **Red** | salida a internet | **salida + IP fija** | Nada entrante. La IP fija ayuda si algún día hay que autorizarla. |
| **SO de 64 bits** | — | — | Obligatorio. |

**Software a instalar.** El pipeline es **Python stdlib puro**: no hay que instalar nada con `pip`.
Solo hacen falta tres binarios, y dos ya vienen en Ubuntu:

```bash
sudo apt update && sudo apt install -y curl openssl git ca-certificates
```

- `curl` — lo usa la edición de imágenes del gateway y las descargas.
- `openssl` — firma el JWT del service account de Google (por eso no hace falta `google-auth`).
- `git` — para traer el bundle.

Y **Hermes**, que trae su propio entorno.

## 1.5. De dónde sale el código: el repositorio

El proyecto vive en GitHub, **privado**:

```bash
git@github.com:danabecerra-boop/sad-mex.git
```

Ese es el primer paso en el VPS —no se copia nada a mano—:

```bash
git clone git@github.com:danabecerra-boop/sad-mex.git ~/sad-mex
cd ~/sad-mex && git config core.hooksPath .githooks   # el candado contra credenciales
```

Para clonar desde el servidor hace falta que el VPS tenga una llave SSH autorizada en GitHub
(como implementación: `ssh-keygen` en el VPS, y la pública se agrega en GitHub → Settings → SSH
keys). Sin eso, el clon falla con "Permission denied (publickey)".

**Lo que NO está en el repositorio, y por eso se configura a mano en cada máquina:**

| Falta | Dónde vive | Cómo se consigue |
|---|---|---|
| `.env` | solo en la máquina | se copia aparte, nunca por git |
| `ga4-credentials.json` | `~/` | el JSON del service account de Google |
| `data/.gsc_token.json` | se genera solo | lo crea `gsc.py` la primera vez |

> ⚠️ **Un detalle que muerde:** `git clone` trae el código pero **no** los secretos. Si el pipeline
> arranca sin `.env`, no falla ruidosamente: los jobs se ejecutan y mueren sin poder publicar. Por
> eso el `bootstrap.sh` verifica las variables **una por una** antes de dar por bueno el despliegue.


> ⚠️ **A verificar en el VPS, no antes:** si Hermes necesita Chromium para la herramienta de
> navegador, habrá que instalarlo. El radar y la investigación usan la **extracción de páginas**,
> no un navegador — por eso hoy no hace falta en la PC. Confirmarlo en la primera corrida real:
> si el radar falla por falta de navegador, se instala y listo.

## 2. A qué tiene que poder salir

Todo es **salida**; el VPS no expone nada y no necesita puertos abiertos. Eso es bueno: menos
superficie de ataque.

| Destino | Para qué |
|---|---|
| `blog.alegra.com` | Publicar y leer por REST |
| `alegra-litellm.alegra.com` | Modelos del agente **e imágenes** |
| `oauth2.googleapis.com` + `searchconsole.googleapis.com` + `analyticsdata.googleapis.com` | GSC y GA4 |
| `chat.googleapis.com` | Avisos a #sad-mex |
| `api.ahrefs.com` | Keywords (si se usa) |
| `consultoria.gov.do`, `mt.gob.do`, `dgii.gov.do`, `tss.gob.do` | Fuentes oficiales |

> Los sitios del gobierno **devuelven 403 a un cliente directo** (`curl`/`urllib`) pero se leen por
> la vía de extracción del agente. Por eso la Cola 1 depende de esa vía — está documentado en
> `data/fuentes.yaml`.

## 3. Los secretos que hay que migrar

**Nada de esto va por chat ni por git.** Se copian por `scp` o se pegan a mano en el servidor.

| Qué | Dónde vive hoy | Dónde va en el VPS |
|---|---|---|
| `.env` del proyecto | `C:\Users\danaa\sad-mex\.env` | `~/sad-mex/.env` |
| Credenciales de Google (GSC + GA4) | `C:\Users\danaa\ga4-credentials.json` | `~/ga4-credentials.json` |
| Llave del gateway (modelos) | `custom_providers` de `config.yaml` de Hermes | El `config.yaml` de Hermes del VPS |
| Llave de Ahrefs | `.env` de Hermes | `.env` de Hermes del VPS |

Variables que el pipeline **usa de verdad** (comprobado leyendo los scripts):

```
WP_SITE_URL, WP_USER, WP_APP_PASSWORD      ← publicar por REST
LITELLM_API_KEY                             ← imágenes por el gateway
GCHAT_WEBHOOK_SADMEX                         ← avisos
AHREFS_API_KEY / MCP_AHREFS_API_KEY         ← keywords
```

> `MCP_SAD_MEX_*` **ya no se usa**: el pipeline entró a WordPress por REST y las abilities se
> ejecutan por REST con la Application Password. Si el `.env` todavía las trae, no molestan, pero
> **no son un requisito** — el `bootstrap.sh` viejo las exigía por error.

El `.env` no viaja en git. Verificar en el VPS que exista y tenga lo mínimo antes de correr nada.

## 4. Pasos

```bash
# 1) Base
sudo apt update && sudo apt install -y curl openssl git ca-certificates
sudo timedatectl set-timezone America/Costa_Rica      # <-- ver el punto 5

# 2) Traer el bundle (git, rsync o scp — el .env va aparte, a mano)
mkdir -p ~/sad-mex && cd ~/sad-mex

# 3) Secretos (a mano, nunca por chat ni por git)
nano ~/sad-mex/.env
#   y copiar la credencial de Google:
#   scp usuario@pc:~/ga4-credentials.json ~/     (o pegarla a mano)

# 4) Bootstrap: instala Hermes, la skill, el MCP y prepara data/
cd ~/sad-mex && bash deploy/bootstrap.sh

# 5) Registrar los 6 jobs (5 con agente + el vigía, que no usa modelo)
bash deploy/instalar_jobs.sh

# 6) Verificar ANTES de confiar
cd ~/sad-mex && bin/py scripts/pre_vuelo.py
cd ~/sad-mex && bin/py scripts/auditoria.py
```

`pre_vuelo.py` revisa las cosas que rompen una migración **y no se notan hasta que falla allá**:
que ningún script dependa de una biblioteca que haya que instalar con `pip`, que no queden rutas de
Windows clavadas, que el kit de despliegue esté completo y que los 6 jobs estén definidos. Tiene que
terminar en **«PAQUETE LISTO PARA MIGRAR»**.

La auditoría tiene que dar **sin bloqueantes salvo, quizá, el de la ubicación**. Si el de
"¿dónde corre?" sigue apareciendo es porque el script lo detecta por cómo está escrito, no porque
el VPS esté mal.

## 5. El horario se mueve con la zona del servidor

**Este es el error más fácil de cometer y el más silencioso.** Los horarios de cron se interpretan
en la zona del host: al migrar, **7:00 pasa a ser otra hora** sin que nadie toque nada.

```bash
sudo timedatectl set-timezone America/Costa_Rica
timedatectl                          # confirmar
hermes cron list                     # REVISAR cada "Next run" después de migrar
```

Lo que se espera después del cambio: `sad-mex-radar` a las **07:00 de República Dominicana**, que es cuando
abre la jornada del mercado al que le escribimos.

## 6. Lo que hay que revisar en la primera semana

- **Que los jobs se disparen.** `hermes cron list` y `hermes cron runs`: que el estado sea `ok` y
  no `unknown` ni vacío.
- **Que salga el aviso a #sad-mex.** Un job que corre y no avisa es un job que nadie ve.
- **Que el radar lea las fuentes oficiales** por la vía de extracción (el 403 de siempre).
- **Que la imagen se genere** — el gateway ya está probado, pero en otro host.
- **Que la zona horaria** quede donde se espera.

## 7. Copias de seguridad

**`data/` es el estado del sistema**: el plan, los borradores, el historial del radar, las
investigaciones con sus fuentes y `estado.json`. Perder eso es perder meses de criterio acumulado.

```bash
# copia diaria del estado, reteniendo 30 días
0 3 * * * cd ~/sad-mex && tar czf ~/backups/sad-mex-$(date +\%F).tgz data/ && \
          find ~/backups -name 'sad-mex-*.tgz' -mtime +30 -delete
```

El `.env` y la credencial de Google **no** van en esa copia sin cifrar.

## 8. Lo que NO hay que hacer

- **No exponer puertos.** El pipeline no necesita nada entrante. Si algo pide abrir un puerto, está
  mal diseñado.
- **No clonar la PC tal cual.** Rutas como `C:\Users\danaa\...` no existen allá. Los scripts ya
  resuelven su ruta con `SAD_MEX_HOME` o desde la ubicación del archivo, así que el bundle es
  portable — pero cualquier ruta absoluta pegada a mano hay que revisarla.
- **No usar el mismo cron dos veces.** Si los jobs quedan activos en la PC **y** en el VPS, se
  producen dos borradores del mismo tema. Al migrar, **pausar los de la PC**:
  `hermes cron pause <job_id>`.
