"""Registro aditivo de Diagnósticos y Tratamientos 1.0.

Ejecutar desde la raíz del repositorio, una vez copiada la carpeta backend/apps/treatment.
No elimina ni reemplaza rutas, no aplica migraciones y crea respaldos de configuración.
"""
from pathlib import Path

ROOT = Path(__file__).resolve().parent
BACKEND = ROOT / 'backend'
URLS = BACKEND / 'config' / 'urls.py'
SETTINGS = [BACKEND / 'config' / 'settings.py', BACKEND / 'config' / 'settings' / 'base.py']
APP = 'apps.treatment.apps.TreatmentConfig'
ROUTE = 'apps.treatment.urls'


def main():
    if not URLS.is_file():
        raise SystemExit('Falta backend/config/urls.py. Copie este archivo a la raíz de dis-odontologico.')
    if not (BACKEND / 'apps' / 'treatment' / 'models.py').is_file():
        raise SystemExit('Falta backend/apps/treatment/models.py. Copie primero la carpeta backend del ZIP.')
    settings = next((p for p in SETTINGS if p.is_file() and 'INSTALLED_APPS' in p.read_text(encoding='utf-8')), None)
    if settings is None:
        raise SystemExit('No se encontró la configuración Django con INSTALLED_APPS.')
    current = {p: p.read_text(encoding='utf-8') for p in (settings, URLS)}
    changes = {}
    if APP not in current[settings]:
        changes[settings] = current[settings].rstrip() + (
            '\n\n# Diagnósticos y Planes de Tratamiento 1.0 (configuración aditiva).\n'
            f'INSTALLED_APPS += ["{APP}"]\n'
        )
    if ROUTE not in current[URLS]:
        changes[URLS] = current[URLS].rstrip() + (
            '\n\n# Diagnósticos y planes: rutas clínicas propias, sin alterar las anteriores.\n'
            'from django.urls import include as _treatment_include, path as _treatment_path\n'
            f'urlpatterns += [_treatment_path("api/v1/clinical/", _treatment_include("{ROUTE}"))]\n'
        )
    if not changes:
        print('Diagnósticos y Tratamientos 1.0 ya registrados. Sin cambios.')
        return
    for path, content in changes.items():
        compile(content, str(path), 'exec')
        backup = path.with_suffix('.py.bak_treatment_1')
        if backup.exists():
            raise SystemExit(f'Ya existe el respaldo {backup}. Instalación detenida sin cambios.')
    try:
        for path in changes:
            path.with_suffix('.py.bak_treatment_1').write_text(current[path], encoding='utf-8')
        for path, content in changes.items():
            path.write_text(content, encoding='utf-8')
    except Exception:
        for path in changes:
            path.write_text(current[path], encoding='utf-8')
        raise
    print('Módulo registrado. Siguiente: python manage.py makemigrations treatment && python manage.py migrate')
    for path in changes:
        print('Configuración:', path)
        print('Respaldo:', path.with_suffix('.py.bak_treatment_1'))


if __name__ == '__main__':
    main()
