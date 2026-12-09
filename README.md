# VidaPlena CDMX — Sistema de gestión y monitoreo para adultos mayores

Python · Streamlit · PostgreSQL · SQLAlchemy · Plotly · Folium · Docker  (datos 100 % sintéticos)

## Puesta en marcha
1. `cp .env.example .env` y completa `DB_PASSWORD` y `FIELD_ENCRYPTION_KEY` (la instrucción para generarla está en el archivo).
2. `docker compose up -d`
3. `pip install -r requirements.txt`
4. `python seed.py --reset`   (BD nueva) — o `python seed.py` para **migrar** una BD existente (cifra teléfonos, crea usuarios).
   Las contraseñas demo se muestran una vez y se guardan en `credenciales_demo.txt` (no se sube a git).
5. `streamlit run app.py`
6. Pruebas: `python tests/test_seguridad.py` (SQLite temporal; 43 comprobaciones CID).

Nota: una migración sin `--reset` no agrega las restricciones CHECK/índices a tablas ya existentes; para tenerlas usa `--reset`.

## Alta de un familiar y un cuidador

Ejecuta estos comandos con la configuración de la misma base de datos que usa la aplicación. Sustituye los IDs de ejemplo por los registros autorizados.

```sh
python crear_perfil.py familiar familiar1 "Nombre del familiar" 42
python crear_perfil.py cuidador cuidador1 "Nombre del cuidador" 17
```

Para el familiar, el ID corresponde a la persona adulta mayor vinculada. Para el cuidador, corresponde a su ficha en el catálogo. Cada comando solicita la contraseña en privado y guarda su hash. Si el usuario ya existe, el alta se rechaza.

El familiar puede consultar el programa, la salud y las solicitudes de la persona vinculada. El cuidador tiene acceso al programa, la salud y las solicitudes de las personas que tenga asignadas o en atención. Ambos roles requieren iniciar sesión y aceptar el aviso de privacidad vigente.

## Seguridad y privacidad (CID)
- **Confidencialidad:** login, roles (coordinación / familiar / cuidador), mínimo privilegio, cifrado de teléfonos (Fernet), aviso de privacidad + consentimiento versionado, ARCO.
- **Integridad:** restricciones CHECK en BD, validación de formularios, bitácora encadenada con SHA-256 (detecta alteración o borrado).
- **Disponibilidad:** reintentos de conexión, pool con pre-ping, `restart: unless-stopped` + healthcheck, `backup.py`, página *Estado del sistema*.

El texto legal es una plantilla: requiere revisión de un profesional del derecho antes de usarse con datos reales.
