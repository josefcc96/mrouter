# Guía de configuración para agentes de IA

Esta guía explica cómo levantar **mrouter**, conectarlo al router autorizado y verificar la instalación sin aplicar cambios de red. Lee primero el código actual: este proyecto depende del firmware del router, no de una API universal.

## 1. Alcance y autorización

- Trabaja únicamente con el router y el servidor que el propietario autorice.
- La instalación y las pruebas de lectura NO autorizan cambios de LAN/WAN, Wi-Fi, reglas, contraseñas, firmware, restauraciones ni reinicios.
- No pulses Apply ni envíes peticiones de configuración para comprobar que un formulario funciona. Simula las escrituras; valida por separado cualquier cambio real solicitado.
- Nunca muestres ni registres `.env`, contraseñas Wi-Fi, cookies de sesión, tokens, archivos de autenticación de HA o credenciales de NPM. No los adjuntes a issues ni commits.
- No escanees otras redes ni modifiques DNS, firewall o servicios ajenos para solucionar el despliegue sin autorización específica.

## 2. Comprobar compatibilidad y conectividad

Implementación actual:

| Elemento | Valor esperado |
|---|---|
| Fabricante/modelo | MitraStar GPT-2841GX2X2v10 |
| Origen del router | `https://192.168.1.1:8000` |
| Login | `/cgi-bin/logIn_mhs.cgi` |
| Configuración avanzada | `/cgi-bin/indexmain.cgi` |
| Catálogo de módulos | `/cgi-bin/menuJson.cgi` |
| Sesión | Cookie `COOKIE_SESSION_KEY`, gestionada por el backend |

El equipo que ejecuta el backend debe alcanzar al router: no basta con que lo alcance el navegador. Un contenedor alojado fuera de esta red necesitaría conectividad privada autorizada, por ejemplo una VPN ya configurada. No abras puertos de administración del router hacia Internet.

Comprueba primero el origen autorizado con una petición GET, sin credenciales:

```powershell
# Windows: solo verifica que la página de login responde.
curl.exe -k --connect-timeout 5 --max-time 10 -s -o NUL -w "%{http_code}" https://192.168.1.1:8000/cgi-bin/logIn_mhs.cgi
```

```bash
# Linux
curl -k --connect-timeout 5 --max-time 10 -s -o /dev/null -w '%{http_code}' https://192.168.1.1:8000/cgi-bin/logIn_mhs.cgi
```

El uso de `-k` se limita a este diagnóstico del router. El backend actual utiliza `verify=False` para ese origen fijo, debido al certificado local; no desactives la verificación TLS global del sistema ni la del dominio público del panel.

**Si la IP, puerto o firmware son distintos:** no basta con cambiar `.env`. `settings()` en `app.py` rechaza cualquier `ROUTER_URL` diferente del valor de la tabla. Confirma el nuevo destino con el propietario, ajusta esa restricción de forma explícita e inspecciona su login y formularios. No elimines la restricción para aceptar URLs arbitrarias.

## 3. Obtener el código y preparar los secretos

```bash
git clone git@github.com:josefcc96/mrouter.git
cd mrouter
```

Revisa `git status`, los remotos y los archivos existentes antes de cambiar una instalación previa. No reemplaces su `.env` o `data/`.

Solo en una instalación nueva, copia `.env.example` a `.env` y pide al propietario que introduzca la contraseña real de su router mediante un editor o un mecanismo local seguro:

```dotenv
ROUTER_URL=https://192.168.1.1:8000
ROUTER_PASSWORD=replace-me
```

- Cambia `replace-me`; no uses contraseñas de conversaciones o documentación antigua.
- No pases la contraseña en argumentos de shell, URLs ni comandos de ejemplo.
- El código lee el archivo `.env` junto a `app.py`; no utiliza dotenv ni toma estas dos claves directamente del entorno del proceso.
- El parser de `.env` es sencillo: usa una asignación por línea, sin comentarios al final ni expansión de variables. Si la clave tiene espacios o comillas significativos, revisa ese parser antes de usarla.
- En Linux, restringe los permisos de `.env` y `data/` al usuario del servicio. En Windows, restringe su ACL si el equipo es compartido.

Comprueba la exclusión de secretos sin imprimirlos:

```bash
git check-ignore .env data/client_aliases.json
git ls-files .env data/
```

El primer comando debe indicar que están ignorados. El segundo no debe listar archivos privados. También se excluyen de la imagen con `.dockerignore`.

## 4. Desarrollo local

Python 3.11 o compatible con `requirements.txt`; Node solo es necesario para la comprobación opcional de JavaScript.

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe app.py
```

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python app.py
```

Abre `http://127.0.0.1:8765/`. El servidor de desarrollo escucha en loopback. No lo publiques mediante `0.0.0.0` ni lo uses como servidor de producción. Si ese puerto está ocupado, identifica el proceso antes de actuar; no detengas procesos que no pertenezcan a esta aplicación.

## 5. Producción con Docker

En una instalación nueva:

```bash
mkdir -p data
# El UID/GID del contenedor en compose.yaml es 1000:1000.
# Asegura que ese usuario pueda leer .env y escribir en data/.
docker compose up -d --build
docker compose ps
```

Ajusta `user:` y los permisos solo después de comprobar el UID/GID del servidor. La falta de permisos no se arregla haciendo el contenedor privilegiado ni usando permisos 777.

El despliegue normal usa `Dockerfile` y `compose.yaml`. Requisitos importantes:

- **Un solo worker Gunicorn**: la sesión del router y su bloqueo están en memoria. No aumentes workers ni réplicas sin rediseñar esa gestión.
- Puerto publicado únicamente en `127.0.0.1:8765` del servidor.
- `.env` montado en `/app/.env` como solo lectura.
- `data/` montado en `/app/data` con escritura para persistir los alias.
- Sistema de archivos restante de solo lectura y `/tmp` temporal.

### Excepción del Server existente

La instalación histórica en `/home/server/projects/router-panel` usa:

```bash
docker compose -f compose.yaml -f compose.server.yaml up -d --build
```

`Dockerfile.offline` utiliza una imagen Python ya disponible (`baby_shower-web:latest`) y los wheels de `.deploy-wheels-312/`. Es una solución específica del Server por un fallo de DNS observado durante la instalación; **no es el procedimiento normal de un equipo nuevo**. Los wheels no están en Git. Comprueba si sigue siendo necesario y no asumas que esa imagen o esos archivos existen en otra máquina. No reconstruyas sin verificar primero esos requisitos.

## 6. Verificación segura de conexión

Una respuesta 200 de `/` solo verifica el panel, no la conexión al router.

Con el servidor iniciado, estas son pruebas de autenticación y lectura, no escrituras de configuración:

```powershell
$base = 'http://127.0.0.1:8765'
Invoke-RestMethod -Method Post -Uri "$base/api/session" -Headers @{ Origin = $base }
Invoke-RestMethod -Uri "$base/api/lan"
Invoke-RestMethod -Uri "$base/api/modules"
```

```bash
curl --fail-with-body -X POST -H 'Origin: http://127.0.0.1:8765' http://127.0.0.1:8765/api/session
curl --fail-with-body http://127.0.0.1:8765/api/lan
curl --fail-with-body http://127.0.0.1:8765/api/modules
```

Revisa las respuestas localmente; no publiques inventarios o datos privados sin necesidad.

Criterios de éxito:

1. `POST /api/session` devuelve `{"ok":true}`.
2. `GET /api/lan` devuelve valores de LAN interpretados, no HTML del login.
3. `GET /api/modules` devuelve los módulos realmente reportados por el router; no fijes el número a 30 para otros firmwares.
4. Al entrar a un módulo, el frontend valida/reutiliza la sesión y solicita datos nuevos. No es necesario recargar toda la página.
5. `GET /api/clientes` consulta las fuentes de clientes; puede tardar porque consulta varias bandas y SSID. Unifica registros solo si coinciden IP **y** MAC.

### Cómo funciona la autenticación actual

`login()` obtiene el desafío `sid` del HTML y envía el MD5 de `contraseña:sid`, como hace este firmware. Verifica que se emita la cookie `COOKIE_SESSION_KEY`. La cookie se queda en `requests.Session` del backend, no se expone al frontend.

`POST /api/connect` fuerza un login; `POST /api/session` reutiliza la sesión si una lectura de LAN sigue siendo válida. Reiniciar el backend elimina su sesión en memoria. Un login puede cerrar otra sesión del configurador original. Ante un rechazo, revisa credenciales y compatibilidad; no hagas reintentos rápidos indefinidos.

## 7. Acceso remoto y Nginx Proxy Manager

### Túnel SSH (sin exposición pública)

Si el alias SSH `server` está configurado:

```bash
ssh -N -L 127.0.0.1:8766:127.0.0.1:8765 server
```

Abre `http://127.0.0.1:8766/`. El túnel debe permanecer activo. En Windows se incluye `Conectar-Server.bat`.

### Dominio HTTPS

El despliegue existente usa `https://router.josec.ddns.net` y NPM hacia `http://127.0.0.1:8765`. Mantén:

- Certificado válido y redirección HTTP → HTTPS.
- Lista de acceso **admins**, con Basic Auth, protegiendo el panel, sus APIs y `/router-native/`.
- Backend ligado a loopback; no abras 8765 a toda la red.

Las credenciales de NPM son distintas de la clave del router. **El backend no tiene login de usuario propio** y comparte una sesión de router entre los usuarios autorizados del panel; es una herramienta para administradores de confianza, no multiusuario aislada.

Para un dominio nuevo, actualiza explícitamente las listas de Host y Origin de `protect()` en `app.py`. Origin incluye esquema y puerto cuando corresponda; Host no incluye esquema. No uses comodines ni desactives la protección para solucionar un 403. Los POST requieren un Origin permitido incluso desde curl. No envíes credenciales Basic por HTTP sin cifrar.

## 8. Interfaz avanzada y desbloqueo

El puente `native_router.py` sirve la interfaz original bajo `/router-native/`. El navegador abre el mismo origen del panel, evitando los bloqueos de iframe entre dominios. El upstream está fijado al router autorizado; no conviertas esta ruta en un proxy de URLs arbitrarias.

En `indexmain.cgi` se inyectan, antes de los scripts del fabricante, los equivalentes de los scripts de Tampermonkey proporcionados por el propietario:

```javascript
Object.defineProperty(window, 'menuType', { value: '' });
Object.defineProperty(window, 'display_mask', {
  value: 'FFF FFF FFF FFF FFF FFF FFF FFF FFF'
});
```

No hace falta Edge ni Tampermonkey para esta vista integrada. Esto modifica variables de la interfaz; no sustituye el login ni demuestra que todas las operaciones estén autorizadas por cualquier firmware.

Precauciones técnicas:

- Reescribir las rutas `/html/`, `/cgi-bin/`, las referencias relativas y el parámetro `tabJson` es necesario para cargar las pestañas.
- El puente no reenvía la autenticación Basic del navegador al router.
- Solo las respuestas del puente admiten scripts inline/eval y ser embebidas por el mismo origen. No amplíes esa CSP al resto del panel.
- Los formularios originales envían cambios directamente. **Apply no es una simulación ni tiene la confirmación adicional del editor personalizado.**
- No pruebes firmware, reinicio, GPON, restauración o credenciales haciendo clic en sus acciones.

## 9. Alias y datos persistentes

Los nombres personalizados se guardan por MAC en `data/client_aliases.json`, no en el navegador ni en el router. No dependen de que la IP permanezca igual. La app los escribe de forma atómica.

Para mover o actualizar la aplicación:

1. Identifica el directorio de datos REAL del despliegue (en Docker, inspecciona los mounts).
2. Haz una copia privada de `.env` y de `data/` fuera de Git.
3. Conserva esos mounts y sus permisos al actualizar la imagen.
4. Verifica que un alias siga apareciendo tras reiniciar el contenedor.
5. No sobrescribas alias personalizados al importar nombres de HA. Una coincidencia solo por IP es candidata, no identidad confirmada.

En Server, el archivo persistente es `/home/server/projects/router-panel/data/client_aliases.json`. No ejecutes limpiezas de ese directorio ni lo reemplaces por uno vacío para arreglar una instalación.

## 10. Pruebas sin cambiar el router

```bash
python -m py_compile app.py wifi_editor.py native_router.py
node --check static/app.js
```

Para probar endpoints de guardado, usa `unittest.mock` sobre el transporte `requests.Session.post` o `request`; no basta con indicar un valor idéntico: un POST real puede reiniciar componentes incluso si los valores no cambian.

Comprueba al menos: payload inválido rechazado, Origin externo rechazado, sesión expirada, cambios concurrentes, respuesta inesperada del firmware y resultado no confirmado. No registres payloads que incluyan contraseñas. Los editores Wi-Fi actuales soportan WPA2-PSK/AES y preservan claves si el campo nuevo queda vacío; no prometas compatibilidad con otros modos o backhaul/mesh sin implementarla y verificarla.

## 11. Diagnóstico rápido

| Síntoma | Qué comprobar |
|---|---|
| Login rechazado | Clave actual en `.env`, `sid` y formulario de este firmware; detener reintentos repetidos. |
| Timeout al router | Ruta desde el backend/contenedor, IP y puerto; no concluir que el router está caído solo por un navegador. |
| 403 del panel | Host, Origin o Sec-Fetch-Site; no retirar los controles. |
| 401 del dominio público | Protección Basic de NPM; no confundir con el login del router. |
| 401/502 de una API | Sesión expirada, lectura no interpretable o conexión; revisar endpoint y mensaje, no aplicar cambios para diagnosticar. |
| Alias no persisten | Mount `/app/data`, usuario 1000:1000 y permisos; no recrear el archivo con `{}`. |
| Iframe en blanco | Sesión, rutas reescritas, CSP y scripts; comprobar consola y recursos sin pulsar Apply. |
| Error al descargar imágenes/wheels | DNS y disponibilidad del registro; no cambiar configuración global de Server sin autorización. |
| Múltiples sesiones inconsistentes | Gunicorn debe tener un worker; identificar otras sesiones del router. |

## 12. Cierre de tarea del agente

Entrega un informe breve con: origen autorizado utilizado (sin claves), dónde corre el backend, URL de acceso, ubicación persistente de alias, pruebas ejecutadas y límites pendientes. Distingue claramente **implementado**, **probado con lectura**, **guardado simulado** y **cambio real confirmado**. No declares conexión verificada solo porque la página HTML carga.
