"""Añade el include para gestión de horarios sin reemplazar config/urls.py.

Se ejecuta desde backend con `python ..\\INSTALAR_RUTAS.py` si está en la raíz del ZIP.
Recomendado: copia este script a la raíz del repo y ejecuta desde allí.
"""
from pathlib import Path
import sys


def main():
    root = Path(__file__).resolve().parent
    location = root / 'backend' / 'config' / 'urls.py'
    if not location.is_file():
        # Si se ejecutó el script desde un directorio distinto pero se encuentra el backend actual.
        location = Path.cwd() / 'config' / 'urls.py'
    if not location.is_file():
        location = Path.cwd() / 'backend' / 'config' / 'urls.py'
    if not location.is_file():
        raise SystemExit('No se encontró backend/config/urls.py. Copia INSTALAR_RUTAS.py a la raíz del repositorio y vuelve a ejecutar.')
    source = location.read_text(encoding='utf-8')
    if 'apps.appointments.schedule_management_urls' in source:
        print('La ruta ya está instalada. Sin cambios.')
        return
    if 'urlpatterns' not in source:
        raise SystemExit('No se encontró urlpatterns en el archivo; no se realizaron cambios.')
    backup = location.with_suffix('.py.bak_schedule_4')
    if backup.exists():
        raise SystemExit(f'Ya existe copia de seguridad: {backup}. Revisa antes de reintentar.')
    backup.write_text(source, encoding='utf-8')
    snippet = '''\n\n# DIS Horarios 4.0 - API independiente.\nfrom django.urls import include as _dis_schedule_include, path as _dis_schedule_path\nurlpatterns += [\n    _dis_schedule_path("api/v1/", _dis_schedule_include("apps.appointments.schedule_management_urls")),\n]\n'''
    location.write_text(source.rstrip() + snippet, encoding='utf-8')
    try:
        compile(location.read_text(encoding='utf-8'), str(location), 'exec')
    except Exception:
        location.write_text(source, encoding='utf-8')
        raise
    print(f'Rutas instaladas en {location}')
    print(f'Respaldo: {backup}')


if __name__ == '__main__':
    main()
