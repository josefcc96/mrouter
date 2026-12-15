# mrouter · Mi Router

Panel de administración para el **MitraStar GPT-2841GX2X2v10**, con backend Flask y frontend HTML/JavaScript. Permite consultar clientes, guardar alias por MAC, gestionar reservas DHCP y puertos, editar determinados AP Wi-Fi e integrar los módulos originales del fabricante.

## Guía para agentes de IA

**[Configuración y conexión al router paso a paso](docs/AI_SETUP.md)**: requisitos, `.env`, compatibilidad del firmware, desarrollo local, Docker, autenticación, HTTPS/NPM, iframe, persistencia de alias, pruebas seguras y diagnóstico. Lee también [AGENTS.md](AGENTS.md).

## Inicio rápido

1. Clona [josefcc96/mrouter](https://github.com/josefcc96/mrouter).
2. Solo si no existe `.env`, copia `.env.example` e introduce localmente la contraseña del router. No compartas ese archivo.
3. Crea un entorno Python e instala `requirements.txt`.
4. Ejecuta `python app.py` y abre `http://127.0.0.1:8765/`.

El destino actual está restringido en código a `https://192.168.1.1:8000`. Cambiar de router exige verificar y adaptar su autenticación y formularios; no basta con editar `.env`.

## Funciones y límites

- Páginas independientes de clientes, LAN, DHCP, WAN, puertos, UPnP, activación de puertos y Wi-Fi.
- Consulta y validación de sesión al entrar en cada módulo.
- Clientes: combinación por IP y MAC coincidentes, filtro y alias persistentes.
- Reservas DHCP y puertos: controles de creación, edición y eliminación, validación y verificación del resultado.
- Wi-Fi personalizado: SSID, activación, visibilidad, contraseña y aislamiento en AP adicionales, para las redes actuales WPA2-PSK/AES. No incluye cambio de canal, otros modos de seguridad ni backhaul/mesh.
- Catálogo dinámico de módulos avanzados: usa las interfaces originales integradas, no formularios personalizados recreados para cada módulo. La cantidad depende del firmware.
- NAT general fue retirado del panel personalizado.

**Los botones Apply originales guardan directamente en el router.** Las pruebas de desarrollo incluyeron lectura y guardados simulados; no equivalen a haber probado cada acción real del firmware.

## Despliegue y seguridad

```bash
mkdir -p data
docker compose up -d --build
```

Revisa antes los permisos: `compose.yaml` usa UID/GID `1000:1000`. Mantén un solo worker Gunicorn y el puerto ligado a `127.0.0.1:8765`. `.env` se monta como solo lectura y `data/` como almacenamiento persistente. El backend no tiene login de usuario propio: no lo expongas sin autenticación de un proxy HTTPS.

La conexión del backend al router usa una excepción de verificación TLS para su certificado local. No se aplica al dominio público del panel.

### Instalación existente en Server

- Código: `/home/server/projects/router-panel`.
- Alias: `/home/server/projects/router-panel/data/client_aliases.json`.
- `.env` y `data/` están fuera de Git y de la imagen Docker.
- Dominio configurado: `https://router.josec.ddns.net`, protegido por la lista **admins** de NPM. Sus credenciales no son las del router.
- Repositorio Git adicional en Server: `/home/server/repos/router-panel.git`.
- La instalación usa `compose.server.yaml` y `Dockerfile.offline`, con una imagen y wheels locales específicos de ese servidor. Consulta la guía antes de reconstruirla.
- Alternativa privada: ejecuta `Conectar-Server.bat` para crear el túnel SSH y abre `http://127.0.0.1:8766/`.

Comprueba siempre el estado actual del servidor; estas rutas describen el despliegue configurado, no garantizan su disponibilidad futura. No sobrescribas los alias al actualizar.

## Archivos principales

- `app.py`: autenticación, sesión, APIs, validaciones y rutas.
- `wifi_editor.py`: adaptadores de los formularios Wi-Fi soportados.
- `native_router.py`: puente al configurador original y desbloqueo de menús en la vista integrada.
- `static/`: interfaz, sidebar, páginas y logo.
- `compose.yaml`, `Dockerfile`: despliegue estándar.
- `docs/AI_SETUP.md`: guía de instalación y operación para agentes.
- `docs/logo-prompt.md`: prompt del logo generado.

## Comprobaciones básicas

```bash
python -m py_compile app.py wifi_editor.py native_router.py
node --check static/app.js
```

La guía incluye pruebas de autenticación y lectura. Nunca uses cambios reales de red para comprobar una instalación sin autorización específica.
