"""Registro aditivo de Caja 1.0 en Django. Genera respaldos de settings y urls."""
from pathlib import Path

ROOT = Path(__file__).resolve().parent
BACK = ROOT / 'backend'
URLS = BACK / 'config' / 'urls.py'
SETTINGS = [BACK / 'config' / 'settings.py', BACK / 'config' / 'settings' / 'base.py']
APP = 'apps.cash.apps.CashConfig'
ROUTE = 'apps.cash.urls'


def main():
    if not (BACK / 'apps' / 'cash' / 'views.py').is_file() or not URLS.is_file():
        raise SystemExit('Faltan los archivos de backend/apps/cash o backend/config/urls.py.')
    settings = next((p for p in SETTINGS if p.is_file() and 'INSTALLED_APPS' in p.read_text(encoding='utf-8')), None)
    if not settings:
        raise SystemExit('No se encontró INSTALLED_APPS en config/settings.')
    source = {p: p.read_text(encoding='utf-8') for p in (settings, URLS)}
    changes = {}
    if APP not in source[settings]:
        changes[settings] = source[settings].rstrip() + '\n\n# Caja 1.0 (módulo aditivo)\nINSTALLED_APPS += ["' + APP + '"]\n'
    if ROUTE not in source[URLS]:
        changes[URLS] = source[URLS].rstrip() + ('\n\n# Caja 1.0 (ruta separada)\n'
               'from django.urls import path as _cash_path, include as _cash_include\n'
               'urlpatterns += [_cash_path("api/v1/cash/", _cash_include("apps.cash.urls"))]\n')
    if not changes:
        print('Caja 1.0 ya registrada. Sin cambios.'); return
    for path, value in changes.items():
        compile(value, str(path), 'exec')
        backup = path.with_name(path.name + '.bak_cash_1_0')
        if backup.exists():
            raise SystemExit('Ya existe un respaldo: ' + str(backup))
    for path, value in changes.items():
        backup = path.with_name(path.name + '.bak_cash_1_0')
        backup.write_text(source[path], encoding='utf-8')
        path.write_text(value, encoding='utf-8')
        print('Actualizado:', path, 'respaldo:', backup)
    print('Ejecute makemigrations cash, migrate, test apps.cash y npm run build.')


if __name__ == '__main__':
    main()
