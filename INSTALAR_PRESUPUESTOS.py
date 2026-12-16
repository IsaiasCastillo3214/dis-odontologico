"""Instalador aditivo e idempotente de Presupuestos 1.0.

Ejecutar en la raíz de dis-odontologico. No sustituye modelos, URLs ni settings
previos y no aplica migraciones automáticamente.
"""
from pathlib import Path

ROOT = Path(__file__).resolve().parent
BACKEND = ROOT / 'backend'
URLS = BACKEND / 'config' / 'urls.py'
SETTINGS = [BACKEND / 'config' / 'settings.py', BACKEND / 'config' / 'settings' / 'base.py']
APP = 'apps.estimates.apps.EstimatesConfig'
ROUTE = 'apps.estimates.urls'


def main():
    if not URLS.is_file():
        raise SystemExit('No existe backend/config/urls.py. Ejecute desde la raíz correcta.')
    if not (BACKEND / 'apps' / 'estimates' / 'models.py').is_file():
        raise SystemExit('Primero copie backend/apps/estimates del ZIP a su proyecto.')
    settings = next((path for path in SETTINGS if path.is_file() and
                     'INSTALLED_APPS' in path.read_text(encoding='utf-8')), None)
    if not settings:
        raise SystemExit('No se encontró settings.py con INSTALLED_APPS.')
    current = {file: file.read_text(encoding='utf-8') for file in (settings, URLS)}
    changes = {}
    if APP not in current[settings]:
        changes[settings] = current[settings].rstrip() + (
            '\n\n# Presupuestos odontológicos 1.0 (registro independiente).\n'
            f'INSTALLED_APPS += ["{APP}"]\n'
        )
    if ROUTE not in current[URLS]:
        changes[URLS] = current[URLS].rstrip() + (
            '\n\n# Presupuestos: rutas del módulo independiente.\n'
            'from django.urls import include as _est_include, path as _est_path\n'
            f'urlpatterns += [_est_path("api/v1/clinical/", _est_include("{ROUTE}"))]\n'
        )
    if not changes:
        print('Presupuestos 1.0 ya instalado. No se modificaron archivos.')
        return
    for file, content in changes.items():
        compile(content, str(file), 'exec')
        backup = file.with_suffix('.py.bak_estimates_1')
        if backup.exists():
            raise SystemExit(f'Ya existe el respaldo {backup}. Revise la instalación antes de continuar.')
    try:
        for file in changes:
            file.with_suffix('.py.bak_estimates_1').write_text(current[file], encoding='utf-8')
        for file, content in changes.items():
            file.write_text(content, encoding='utf-8')
    except Exception:
        for file in changes:
            file.write_text(current[file], encoding='utf-8')
        raise
    print('Presupuestos 1.0 registrado. Siga con makemigrations estimates y migrate.')
    for file in changes:
        print('Actualizado:', file, '· respaldo:', file.with_suffix('.py.bak_estimates_1'))


if __name__ == '__main__':
    main()
