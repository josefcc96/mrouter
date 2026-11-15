# Panel local del router

Panel inicial de consulta LAN para MitraStar GPT-2841GX2X2v10. No modifica configuraciones.

Requisitos: Python 3, Flask y requests (`pip install flask requests`). Ajusta `.env` con ROUTER_URL y ROUTER_PASSWORD. No compartas ese archivo.

Ejecuta `python app.py` y abre http://127.0.0.1:8765. Pulsa Conectar. El servidor solo escucha en este equipo. El router usa un certificado no verificado; la excepción TLS se limita a la conexión del backend hacia la dirección fija 192.168.1.1:8000. Iniciar sesión puede cerrar otra sesión activa del router. Cierra el servidor con Ctrl+C.

Los valores ausentes se muestran como No disponible. No se han implementado edición, otras páginas ni acceso remoto.

Secciones consultables: resumen LAN, conexiones WAN, reservas DHCP, redirecciones de puertos, activación de puertos y mapeos UPnP. No hay edición ni paridad completa con la interfaz original.

Edición parcial: NAT general (Full Feature y loopback). La lectura se probó con el router real; el guardado únicamente con simulación, sin cambiar el router. El resto sigue en solo lectura o pendiente. Reinicia el servidor para cargar los últimos cambios.

Wi-Fi: editor para AP principal y dos AP adicionales de cada banda (WPA2-PSK/AES). Permite SSID, activar/desactivar AP, ocultar SSID, contraseña opcional y aislamiento en AP adicionales. Conserva radio/canal y parámetros del formulario. No permite editar backhaul/mesh ni cambiar modo de seguridad/canales. Clave actual solo en memoria del backend, nunca en respuestas GET. Control de versión HMAC y confirmación antes de guardar. Lecturas reales y POST simulados probados para los seis AP; no se han probado guardados Wi-Fi reales. Guardar puede desconectar clientes o afectar ambas bandas con SSID unificado.

## Despliegue en Server

`docker compose up -d --build`. Una sola instancia Gunicorn (sesión del router compartida) con cuatro hilos. El contenedor escucha únicamente en 127.0.0.1:8765 del servidor.

Desde Windows ejecuta `Conectar-Server.bat` y abre http://127.0.0.1:8766. SSH debe estar configurado con el host `server`.

Credenciales: `.env` fuera de Git, montado de solo lectura. Alias: `data/client_aliases.json` en almacenamiento persistente del servidor, montado como `/app/data`. No se incluyen en la imagen ni en Git. Respaldar esta carpeta antes de migrar o eliminar el despliegue. Las actualizaciones no deben sobrescribir `.env` ni `data/`.

Repositorio remoto Git privado al acceso SSH del usuario server: `/home/server/repos/router-panel.git`. El panel no está publicado en Internet ni expuesto a toda la LAN.

Server usa temporalmente docker compose -f compose.yaml -f compose.server.yaml up -d --build con Dockerfile.offline, una imagen Python 3.12 ya disponible (baby_shower-web:latest) y wheels locales. Motivo: fallo de DNS de Server al acceder a registros externos. No se modificó su DNS ni servicios existentes.

## Subdominio NPM

https://router.josec.ddns.net apunta a 127.0.0.1:8765 (NPM proxy host 33), HTTPS obligatorio, certificado Let's Encrypt 39 y lista de acceso NPM `admins` (Basic Auth). La aplicación autoriza exclusivamente este Host y Origin HTTPS además de los accesos por túnel local. No retirar la autenticación de NPM: el backend no tiene un login de usuario propio. El puerto del contenedor sigue ligado a loopback. Los alias siguen en el volumen persistente del servidor.

## Interfaz original integrada

El apartado Interfaz original abre un iframe del configurador avanzado mediante `/router-native/`, un puente al único origen fijo del router. Reutiliza la sesión del backend; no transmite las credenciales Basic de NPM al router. Reescribe referencias de recursos, aplica los desbloqueos menuType/display_mask en indexmain y permite los formularios originales. Los botones Apply de esta vista guardan directamente; no existe confirmación adicional del panel para los controles nativos. Solo el puente admite CSP inline/eval heredada y frame-ancestors self; el panel conserva su CSP estricta. Las cargas de archivos se limitan a 32 MiB. Redes y formularios nativos pueden desconectar la sesión. Lecturas y navegación probadas sin Apply; no se realizaron escrituras reales durante el desarrollo.

## Navegación por módulos

Cada módulo tiene ruta propia: /, /clientes, /lan, /dhcp, /wan, /puertos, /upnp, /activacion, /wifi y /avanzado. El sidebar permite navegación, marca la página activa y soporta atrás/adelante y acceso directo. Solo se presenta el módulo elegido. NAT general fue retirado tanto de la interfaz como de la API. Al salir del módulo avanzado se cierra el iframe para evitar actualizaciones de fondo.

Al entrar a cualquier módulo se valida la sesión contra el router, se reconecta si falta o expiró, y se realiza una consulta nueva del módulo. También se aplica al abrir una URL directa, recargar o usar atrás/adelante. La interfaz original se abre automáticamente al entrar a su página. No se reenvían escrituras ni se aplican cambios durante estas actualizaciones.

## Catálogo completo del router

El sidebar consulta `/api/modules` desde `menuJson.cgi` y añade los 30 módulos nativos agrupados por red, seguridad, VoIP, monitorización y mantenimiento. Cada uno tiene ruta `/modulos/<identificador>` propia y abre directamente su menú y pestañas en el iframe original protegido, con controles de lectura y escritura del fabricante. No se han recreado todas estas pantallas como formularios personalizados; se integran las originales. NAT avanzado inicia en mapeo de direcciones; no hay módulo personalizado NAT general. Se valida la sesión y se consulta el catálogo al entrar. Reinicio, firmware, restauración, credenciales y seguridad son operaciones reales: no se aplicaron para probar las páginas.
