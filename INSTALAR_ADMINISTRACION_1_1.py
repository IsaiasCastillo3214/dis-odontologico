"""Instalador aditivo e idempotente de Administración 1.1.

Ejecutar en raíz del repositorio después de copiar backend/apps/admin_catalog.
Hace respaldos únicamente al tocar URLs y settings; jamás reemplaza apps anteriores.
"""
from pathlib import Path

ROOT = Path(__file__).resolve().parent
BACKEND = ROOT / 'backend'
URLS = BACKEND / 'config' / 'urls.py'
SETTINGS = [BACKEND / 'config' / 'settings.py', BACKEND / 'config' / 'settings' / 'base.py']
APP = 'apps.admin_catalog.apps.AdminCatalogConfig'
ROUTE = 'apps.admin_catalog.urls'


def main():
    app_path = BACKEND / 'apps' / 'admin_catalog' / 'views.py'
    if not URLS.is_file() or not app_path.is_file():
        raise SystemExit('No se encontró Django o apps/admin_catalog. Ejecuta el instalador desde la raíz del DIS.')
    settings = next((p for p in SETTINGS if p.is_file() and
                     'INSTALLED_APPS' in p.read_text(encoding='utf-8')), None)
    if not settings:
        raise SystemExit('No se pudo encontrar settings con INSTALLED_APPS.')
    existing = {p: p.read_text(encoding='utf-8') for p in [settings, URLS]}
    updates = {}
    if APP not in existing[settings]:
        updates[settings] = existing[settings].rstrip() + (
            '\n\n# DIS Administración 1.1 (módulo aditivo).\n'
            f'INSTALLED_APPS += ["{APP}"]\n'
        )
    if ROUTE not in existing[URLS]:
        updates[URLS] = existing[URLS].rstrip() + (
            '\n\n# DIS Administración 1.1 (rutas separadas).\n'
            'from django.urls import include as _catalog_include, path as _catalog_path\n'
            f'urlpatterns += [_catalog_path("api/v1/administration/catalog/", _catalog_include("{ROUTE}"))]\n'
        )
    if not updates:
        print('Administración 1.1 ya estaba instalada; no hay cambios.')
        return
    for p, updated in updates.items():
        compile(updated, str(p), 'exec')
        backup = p.with_name(p.name + '.bak_administracion_1_1')
        if backup.exists():
            raise SystemExit(f'Respaldo existente en {backup}. Revisar antes de instalar de nuevo.')
    for p, updated in updates.items():
        backup = p.with_name(p.name + '.bak_administracion_1_1')
        backup.write_text(existing[p], encoding='utf-8')
        p.write_text(updated, encoding='utf-8')
        print(f'Actualizado: {p.relative_to(ROOT)}. Respaldo: {backup.name}')
    print('Instalación de rutas y app completada. Ejecuta check, migrate admin_catalog y tests.')


if __name__ == '__main__':
    main()
