"""Instalación aditiva y reversible de Administración 1.0.

Ejecutar desde la raíz de C:\\Annularity\\dis-odontologico.
Solo añade la aplicación y su ruta; jamás elimina rutas ni apps previas.
"""
from pathlib import Path

ROOT = Path(__file__).resolve().parent
BACKEND = ROOT / 'backend'
URLS = BACKEND / 'config' / 'urls.py'
SETTINGS = [BACKEND / 'config' / 'settings.py', BACKEND / 'config' / 'settings' / 'base.py']
APP = 'apps.administration.apps.AdministrationConfig'
ROUTE = 'apps.administration.urls'


def main():
    if not URLS.is_file():
        raise SystemExit('No existe backend/config/urls.py: ejecute en la raíz del DIS.')
    if not (BACKEND / 'apps' / 'administration' / 'views.py').is_file():
        raise SystemExit('Copie primero backend/apps/administration del paquete.')
    settings = next((p for p in SETTINGS if p.is_file() and
                     'INSTALLED_APPS' in p.read_text(encoding='utf-8')), None)
    if settings is None:
        raise SystemExit('No se encontró archivo Django settings con INSTALLED_APPS.')
    current = {path: path.read_text(encoding='utf-8') for path in (settings, URLS)}
    changes = {}
    if APP not in current[settings]:
        changes[settings] = current[settings].rstrip() + (
            '\n\n# DIS Administración 1.0 — app independiente.\n'
            'INSTALLED_APPS += ["apps.administration.apps.AdministrationConfig"]\n'
        )
    if ROUTE not in current[URLS]:
        changes[URLS] = current[URLS].rstrip() + (
            '\n\n# DIS Administración 1.0 — rutas específicas.\n'
            'from django.urls import include as _admin_include, path as _admin_path\n'
            'urlpatterns += [_admin_path("api/v1/administration/", '
            '_admin_include("apps.administration.urls"))]\n'
        )
    if not changes:
        print('Administración 1.0 ya estaba instalada: no se realizaron cambios.')
        return
    for path, content in changes.items():
        compile(content, str(path), 'exec')
        backup = path.with_name(path.name + '.bak_administracion_1')
        if backup.exists():
            raise SystemExit(f'Ya existe un respaldo anterior: {backup}. Revisar antes de continuar.')
    for path, content in changes.items():
        backup = path.with_name(path.name + '.bak_administracion_1')
        backup.write_text(current[path], encoding='utf-8')
        path.write_text(content, encoding='utf-8')
        print(f'Actualizado: {path.relative_to(ROOT)} | respaldo: {backup.name}')
    print('Instalador completado. Ahora ejecutar check, migrate y test apps.administration.')


if __name__ == '__main__':
    main()
