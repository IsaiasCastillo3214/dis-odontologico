"""Instala aditivamente la app Odontograma 1.0. Idempotente y con respaldos."""
from pathlib import Path

ROOT = Path(__file__).resolve().parent
BACKEND = ROOT / 'backend'
URLS = BACKEND / 'config' / 'urls.py'
SETTINGS = [BACKEND / 'config' / 'settings.py', BACKEND / 'config' / 'settings' / 'base.py']
APP = 'apps.odontogram.apps.OdontogramConfig'
ROUTE = 'apps.odontogram.urls'


def main():
    if not URLS.is_file():
        raise SystemExit('No se encontró backend/config/urls.py. Coloque el instalador en la raíz del repositorio.')
    settings = next((s for s in SETTINGS if s.is_file() and 'INSTALLED_APPS' in s.read_text(encoding='utf-8')), None)
    if settings is None:
        raise SystemExit('No se encontró el archivo de configuración Django con INSTALLED_APPS.')
    current = {p: p.read_text(encoding='utf-8') for p in (settings, URLS)}
    changes = {}
    if APP not in current[settings]:
        changes[settings] = current[settings].rstrip() + (
            '\n\n# Odontograma 1.0: aplicación clínica independiente.\n'
            f'INSTALLED_APPS += ["{APP}"]\n'
        )
    if ROUTE not in current[URLS]:
        changes[URLS] = current[URLS].rstrip() + (
            '\n\n# Odontograma 1.0: URL clínica independiente; no modifica las rutas existentes.\n'
            'from django.urls import include as _odontogram_include, path as _odontogram_path\n'
            f'urlpatterns += [_odontogram_path("api/v1/clinical/", _odontogram_include("{ROUTE}"))]\n'
        )
    if not changes:
        print('Odontograma ya registrado: no es necesario modificar la configuración.')
        return
    for path, contents in changes.items():
        compile(contents, str(path), 'exec')
        backup = path.with_suffix('.py.bak_odontogram_1')
        if backup.exists():
            raise SystemExit(f'El respaldo {backup} ya existe. Se detuvo sin modificar archivos.')
    try:
        for path in changes:
            path.with_suffix('.py.bak_odontogram_1').write_text(current[path], encoding='utf-8')
        for path, contents in changes.items():
            path.write_text(contents, encoding='utf-8')
    except Exception:
        for path in changes:
            path.write_text(current[path], encoding='utf-8')
        raise
    print('Odontograma instalado. Revisar migraciones antes de aplicar.')
    for path in changes:
        print('Archivo actualizado:', path)
        print('Respaldo:', path.with_suffix('.py.bak_odontogram_1'))


if __name__ == '__main__':
    main()
