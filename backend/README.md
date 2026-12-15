# Backend: Sistema de Trazabilidad para Llaves ATM (Django + DRF)

Un solo proyecto Django sirve:
- la **API REST** para Flutter (`/api/...`);
- el **panel web** (`/login/`, `/dashboard/`, ...), cuyos templates y estÃ¡ticos viven en `../web`.

## Estructura

| Carpeta | Contenido |
|---|---|
| `config/` | settings, urls, runner de pruebas |
| `core/` | modelos sobre las tablas existentes (`managed=False`), catÃ¡logo de valores, **servicios con todas las reglas de negocio**, bitÃ¡cora, geocerca |
| `api/` | endpoints REST (delgados, llaman a `core.services`) |
| `panel/` | vistas web (delgadas, llaman a `core.services`) |
| `sql/` | scripts para Supabase, que se ejecutan manualmente |
| `../web/templates`, `../web/static` | Bootstrap 5.3.3 local, CSS, templates |

## Puesta en marcha

```powershell
cd C:\Proyecto_completo\backend
.\.venv\Scripts\Activate.ps1          # entorno ya creado; si no: python -m venv .venv
pip install -r requirements.txt
copy .env.example .env                 # completar DATABASE_URL (Session pooler) y SECRET_KEY
```

1. En Supabase > SQL Editor, ejecutar `sql/00_diagnostico.sql` (solo lectura) y revisar los resultados.
2. Ejecutar `sql/01_cambios_mvp.sql`, `sql/02_devolucion_con_aprobacion.sql`, `sql/03_huella_gps_traspaso.sql`, `sql/04_parametros_sistema.sql`, `sql/05_jornada_tesorero.sql`, `sql/06_metodo_lectura_lector.sql` y `sql/07_orden_traspaso.sql` (en ese orden; son idempotentes).
3. Crear las tablas internas de Django (en el esquema `django`):
   `python manage.py migrate`
4. Dar credenciales a usuarios existentes de la tabla `usuario`:
   `python manage.py crear_credencial <nombre_usuario>`
   (opcional, datos demo: `python manage.py datos_demo --password <clave>`)
5. `python manage.py runserver` y abrir http://127.0.0.1:8000/login/

## Pruebas

```powershell
python manage.py test core
```
Las pruebas usan **siempre SQLite en memoria** y no se conectan a Supabase, aunque `.env` tenga `DATABASE_URL`.
Los triggers y la funciÃ³n `atm_interno.confirmar_traspaso` de Supabase se replican solo para pruebas en `core/tests/simulacion_bd.py`.
Para ejecutarlas contra Supabase hay que pedirlo explÃ­citamente con `PRUEBAS_EN_SUPABASE=1`. En ese caso Django crea la base temporal `test_postgres`.

## ParÃ¡metros configurables (`.env`)

`GEOCERCA_RADIO_METROS` (100; valor inicial: el administrador lo cambia en Panel â†’ ConfiguraciÃ³n), `GEOCERCA_PRECISION_MAX_METROS` (50), `TRASPASO_TTL_SEGUNDOS` (120), `TRASPASO_PERMITIR_CODIGO_MANUAL` (true; en producciÃ³n false para exigir la cÃ¡mara), `GPS_ANTIGUEDAD_MAX_SEGUNDOS` (120), `MAX_RETIROS_POR_TURNO` (10; valor inicial, editable en Panel â†’ ConfiguraciÃ³n) y `JORNADA_MAX_HORAS` (16; una jornada de tesorero abierta mÃ¡s tiempo se considera terminada).
Los valores de rol, estado y tipo se definen solo en `core/catalogos.py`.

