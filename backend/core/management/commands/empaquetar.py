"""Arma el .zip para subir a PythonAnywhere (sin Git).

Uso:
    python manage.py empaquetar                 → LlavesATM_publicacion_<fecha>.zip en el Escritorio
    python manage.py empaquetar --destino C:\\ruta

Incluye backend/ y web/. Deja fuera lo que NO debe subirse: .env (secretos), el entorno virtual,
cachés, staticfiles (se generan en el servidor), bases SQLite locales y respaldos.
"""
import zipfile
from datetime import datetime
from pathlib import Path

from django.conf import settings
from django.core.management.base import BaseCommand

EXCLUIR_CARPETAS = {".venv", "venv", "__pycache__", "staticfiles", ".pytest_cache", ".idea", ".vscode", "node_modules"}
EXCLUIR_ARCHIVOS = {".env", "dev.sqlite3", "db.sqlite3"}
EXCLUIR_SUFIJOS = (".pyc", ".pyo", ".log", ".zip", ".apk", ".jks", ".keystore")


def _escritorio():
    for candidato in (Path.home() / "OneDrive" / "Desktop", Path.home() / "Desktop", Path.home()):
        if candidato.is_dir():
            return candidato
    return Path.cwd()


class Command(BaseCommand):
    help = "Crea el paquete .zip (backend + web) para publicar en PythonAnywhere, sin secretos."

    def add_arguments(self, parser):
        parser.add_argument("--destino", help="Carpeta donde dejar el .zip (por defecto, el Escritorio).")

    def handle(self, *args, destino=None, **opts):
        raiz = Path(settings.BASE_DIR).parent            # .../Proyecto_completo
        salida = Path(destino) if destino else _escritorio()
        archivo = salida / f"LlavesATM_publicacion_{datetime.now():%Y%m%d_%H%M}.zip"
        total = 0
        with zipfile.ZipFile(archivo, "w", zipfile.ZIP_DEFLATED) as z:
            for carpeta in ("backend", "web"):
                for ruta in sorted((raiz / carpeta).rglob("*")):
                    relativa = ruta.relative_to(raiz)
                    if any(p in EXCLUIR_CARPETAS for p in relativa.parts) or not ruta.is_file():
                        continue
                    if ruta.name in EXCLUIR_ARCHIVOS or ruta.name.lower().endswith(EXCLUIR_SUFIJOS):
                        continue
                    z.write(ruta, Path("Proyecto_completo") / relativa)
                    total += 1
            nombres = z.namelist()
        if any(n.endswith("/.env") or n.endswith(".env") and not n.endswith(".env.example") for n in nombres):
            archivo.unlink()
            raise SystemExit("Se detectó un .env en el paquete; se eliminó el .zip por seguridad.")
        self.stdout.write(self.style.SUCCESS(f"Paquete creado: {archivo} ({total} archivos, "
                                             f"{archivo.stat().st_size / 1024:.0f} KB). No incluye .env ni secretos."))
