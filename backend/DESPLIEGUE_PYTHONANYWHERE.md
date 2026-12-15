# Publicar en PythonAnywhere

Dirección del sistema: **https://llavesatm.pythonanywhere.com**  ·  Cuenta: `LlavesATM` (plan Developer)

La base de datos sigue en Supabase; PythonAnywhere solo ejecuta Django (API + panel). No se usa Git.

---

## 1. Preparar el paquete (en el PC)

```powershell
cd C:\Proyecto_completo\backend
.\.venv\Scripts\python.exe manage.py empaquetar
```

Deja en el Escritorio `LlavesATM_publicacion_<fecha>.zip` con `backend/` y `web/`.
**No incluye** `.env`, el entorno virtual ni respaldos.

## 2. Subir y descomprimir (PythonAnywhere)

1. Pestaña **Files** → carpeta `/home/LlavesATM/` → **Upload a file** → elegir el .zip.
2. Pestaña **Consoles** → **Bash**:

```bash
cd ~
unzip -o LlavesATM_publicacion_*.zip
ls Proyecto_completo        # debe mostrar: backend  web
```

## 3. Entorno virtual (solo la primera vez)

```bash
mkvirtualenv --python=python3.13 llavesatm      # si no existe 3.13, usar python3.12
pip install -r ~/Proyecto_completo/backend/requirements.txt
```

> En próximas consolas se activa con `workon llavesatm`.

## 4. Archivo `.env` del servidor (solo la primera vez)

```bash
cd ~/Proyecto_completo/backend
cp .env.produccion.ejemplo .env
python -c "from django.core.management.utils import get_random_secret_key as g; print(g())"
nano .env
```

- En `SECRET_KEY=` pegar la clave que imprimió el comando anterior.
- En `DATABASE_URL=` pegar la misma dirección de Supabase que está en el `.env` del PC.
- Guardar con `Ctrl+O`, `Enter`, y salir con `Ctrl+X`.

Proteger el archivo: `chmod 600 .env`

## 5. Verificar y preparar archivos estáticos

```bash
cd ~/Proyecto_completo/backend
python manage.py check --deploy        # solo deben aparecer avisos W005/W021 de HSTS (normales)
python manage.py migrate               # debe decir "No migrations to apply"
python manage.py collectstatic --noinput
```

## 6. Configurar la aplicación web (pestaña **Web**, solo la primera vez)

1. **Add a new web app** → *Next* → **Manual configuration** (no "Django") → **Python 3.13** (la misma del paso 3).
2. Sección **Code**:
   - *Source code*: `/home/LlavesATM/Proyecto_completo/backend`
   - *Working directory*: `/home/LlavesATM/Proyecto_completo/backend`
3. Sección **Virtualenv**: `/home/LlavesATM/.virtualenvs/llavesatm`
4. Sección **Code** → abrir el **WSGI configuration file**, borrar todo y dejar solo:

```python
import os
import sys

RUTA = "/home/LlavesATM/Proyecto_completo/backend"
if RUTA not in sys.path:
    sys.path.insert(0, RUTA)
os.environ["DJANGO_SETTINGS_MODULE"] = "config.settings"

from django.core.wsgi import get_wsgi_application  # noqa: E402

application = get_wsgi_application()
```

5. Sección **Static files** → *Enter URL*: `/static/` · *Enter path*: `/home/LlavesATM/Proyecto_completo/backend/staticfiles`
6. Sección **Security** → **Force HTTPS: Enabled**.
7. Botón verde **Reload llavesatm.pythonanywhere.com**.

## 7. Comprobar

- `https://llavesatm.pythonanywhere.com/api/salud` → debe responder `{"ok": true, ...}`.
- `https://llavesatm.pythonanywhere.com/` → login del panel; entrar con un tesorero o el administrador.
- Si algo falla: pestaña **Web** → **Error log** (el último error aparece al final).

## 8. App en los equipos (TC26 / teléfonos)

1. **Desinstalar** la versión anterior de "Llaves ATM" (estaba firmada con otra clave; Android no deja instalar encima).
2. Instalar la APK de producción (`TrazabilidadLlavesATM.apk`). Ya trae la dirección `https://llavesatm.pythonanywhere.com`.
3. Ingresar con el usuario del vigilante. Los equipos necesitan internet (Wi-Fi o datos móviles) y GPS.

## Actualizar después de un cambio

1. En el PC: `python manage.py empaquetar` (paso 1).
2. Subir el nuevo .zip y en Bash: `cd ~ && unzip -o LlavesATM_publicacion_<fecha>.zip` (el `.env` del servidor se conserva).
3. `workon llavesatm` · `cd ~/Proyecto_completo/backend`
4. Si cambió `requirements.txt`: `pip install -r requirements.txt`
5. Si hay un script nuevo en `backend/sql/`, aplicarlo en Supabase (una sola vez, ya sea desde el PC o desde el SQL Editor).
6. `python manage.py collectstatic --noinput`
7. Pestaña **Web** → **Reload**.

## Clave de firma de la APK (importante)

`movil/android/llaves-atm-release.jks` y `movil/android/key.properties` firman la APK de producción.
**Respaldarlos fuera del PC** (p. ej. un pendrive y un gestor de contraseñas): si se pierden, las próximas
versiones de la app no se podrán instalar encima y habrá que desinstalar la app en cada equipo.

## Probar en red local o emulador (APK de desarrollo)

La APK de producción solo usa HTTPS. Para probar contra el servidor del PC por `http://`:

```powershell
cd C:\Proyecto_completo\movil
$env:LLAVES_PERMITIR_HTTP = "true"; flutter build apk --release; Remove-Item Env:LLAVES_PERMITIR_HTTP
```

## Advertencias

- **Supabase gratuito pausa el proyecto tras 7 días sin actividad.** Si pasa, reactivarlo en el panel de Supabase.
  Para operación real conviene el plan Pro (respaldos diarios y sin pausa).
- El PC de desarrollo y la publicación usan **la misma base**: lo que se pruebe en el PC aparece en el sistema publicado.
