"""Instala solo la app/ruta clínica, sin sobrescribir módulos existentes.

Se ejecuta desde raíz: python INSTALAR_CLINICA.py
Crea copias .bak_clinical_1 de settings.py y urls.py antes de modificar.
"""
from pathlib import Path

ROOT = Path(__file__).resolve().parent
BACKEND = ROOT / 'backend'
URLS = BACKEND / 'config' / 'urls.py'
SETTINGS_CANDIDATES = [BACKEND / 'config' / 'settings.py', BACKEND / 'config' / 'settings' / 'base.py']
APP = 'apps.clinical.apps.ClinicalConfig'
ROUTE = 'apps.clinical.urls'


def main():
    if not URLS.is_file():
        raise SystemExit('No se encontró backend/config/urls.py. Copie este script a la raíz del repositorio.')
    settings = next((p for p in SETTINGS_CANDIDATES if p.is_file() and 'INSTALLED_APPS' in p.read_text(encoding='utf-8')), None)
    if settings is None:
        raise SystemExit('No se encontró INSTALLED_APPS en backend/config/settings.py o config/settings/base.py.')

    original = {p: p.read_text(encoding='utf-8') for p in [settings, URLS]}
    changes = {}
    if APP not in original[settings]:
        changes[settings] = original[settings].rstrip() + f'\n\n# Ficha Clínica 1.0 - módulo independiente.\nINSTALLED_APPS += ["{APP}"]\n'
    if ROUTE not in original[URLS]:
        changes[URLS] = original[URLS].rstrip() + (
            '\n\n# Ficha Clínica 1.0 - endpoints clínicos protegidos.\n'
            'from django.urls import include as _clinical_include, path as _clinical_path\n'
            f'urlpatterns += [_clinical_path("api/v1/clinical/", _clinical_include("{ROUTE}"))]\n'
        )
    if not changes:
        print('Ficha clínica ya instalada. No hay cambios.')
        return
    for p, new in changes.items():
        compile(new, str(p), 'exec')
        backup = p.with_suffix('.py.bak_clinical_1')
        if backup.exists():
            raise SystemExit(f'Ya existe el respaldo {backup}; no se modificaron archivos.')
    try:
        for p in changes:
            p.with_suffix('.py.bak_clinical_1').write_text(original[p], encoding='utf-8')
        for p, new in changes.items():
            p.write_text(new, encoding='utf-8')
    except Exception:
        for p, content in original.items():
            if p in changes:
                p.write_text(content, encoding='utf-8')
        raise
    print('App clínica y ruta instaladas.')
    for p in changes:
        print('Archivo:', p)
        print('Respaldo:', p.with_suffix('.py.bak_clinical_1'))


if __name__ == '__main__':
    main()
