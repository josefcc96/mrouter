# Instrucciones para agentes

Antes de configurar o desplegar este proyecto, lee `docs/AI_SETUP.md` y verifica el código actual que corresponda.

- Cuando se solicite implementar una configuración, incluye lectura y edición salvo que se pida solo lectura. No declares terminadas funciones pendientes.
- No apliques cambios reales en el router como prueba de implementación. Revisa formularios sin Apply y simula los POST. Los cambios reales requieren una petición concreta del propietario.
- No reveles ni subas `.env`, cookies, contraseñas, tokens o `data/`. Los alias deben persistir en el servidor, fuera de la imagen y de Git.
- No deshabilites las restricciones de Host/Origin, la autenticación de NPM o la protección de red para resolver problemas.
- Mantén una sola instancia worker de Gunicorn mientras la sesión sea global en memoria.
- Reutiliza el despliegue autorizado y conserva sus datos. No alteres DNS, firewall ni otros servicios sin autorización específica.
- Antes de publicar, revisa diff, archivos preparados y exclusión de secretos. No hagas force-push ni reescribas historial por iniciativa propia.
- Informa por separado implementación, pruebas simuladas y verificación real. No presupongas que una IP histórica sigue identificando al mismo dispositivo.
