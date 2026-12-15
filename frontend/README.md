# DIS Odontológico · Frontend fase 1 · Agenda 2.0

Frontend React 19 + TypeScript + Vite + Tailwind CSS 4 para el backend Django REST Framework existente.

## Funcionalidades entregadas

- Login real con sesión Django, cookies y token CSRF.
- Panel principal: indicadores y citas obtenidas **directamente de la API**.
- Selector de clínica y sucursal limitado a `GET /api/v1/my-organizations/`.
- **Agenda 2.0:** vistas de día, semana, mes y listado general, con navegación por períodos.
- Vista semanal: citas de lunes a domingo, agrupadas por día y acceso directo a cada reserva.
- Vista mensual: calendario completo, indicadores de citas y detalle al seleccionar día o reserva.
- Listado general: búsqueda por paciente o profesional, filtros de estado y fechas, paginación de 20 resultados.
- Filtro por odontólogo y opción para mostrar u ocultar reservas canceladas.
- Vista diaria: línea horaria por profesional y disponibilidad real por bloques de 30 minutos.
- Crear, confirmar, reprogramar y cancelar reservas.
- Listar, buscar, crear y editar pacientes en la sucursal (sin editar asociaciones de sucursales).
- Componentes responsivos y controles de estados de carga, errores y ausencia de datos.
- Fechas y horas de las reservas interpretadas con zona horaria **America/Santiago**.

## Instalación en tu proyecto

1. Haz un respaldo de la carpeta `C:\Annularity\dis-odontologico\frontend` que ya tienes.
2. Copia la **carpeta `frontend` del ZIP** a `C:\Annularity\dis-odontologico\`, fusionando o reemplazando los archivos del frontend. No reemplaces `backend`, `.env` principal, `compose.yaml`, ni tu base de datos.
3. Desde PowerShell:

```powershell
cd C:\Annularity\dis-odontologico\frontend
npm install
npm run dev
```

4. Asegúrate de que Django esté ejecutándose en otra consola:

```powershell
cd C:\Annularity\dis-odontologico\backend
.\.venv\Scripts\Activate.ps1
python manage.py runserver
```

5. Abre `http://127.0.0.1:5173/` e inicia sesión con un usuario del DIS.

La primera página de inicio de sesión no utiliza datos de demostración: se conecta realmente a Django.

### Docker Compose

Si ejecutas **frontend y backend dentro de Docker Compose**, crea `frontend/.env.local` con:

```env
VITE_API_PROXY_TARGET=http://backend:8000
```

y ejecuta `docker compose up --build`. Para frontend en Windows y backend en Windows, deja el valor por defecto `http://127.0.0.1:8000`.

## Notas de integración

- Autenticación: `/api/v1/auth/csrf/`, `/api/v1/auth/login/`, `/api/v1/auth/me/`, `/api/v1/auth/logout/`.
- Clínicas: `/api/v1/my-organizations/`.
- Profesionales: `/api/v1/professionals/?branch=...`.
- Pacientes: `/api/v1/patients/` (GET/POST/PATCH).
- Reservas: `/api/v1/bookings/` (GET/POST/PATCH, acciones `confirm` y `cancel`).
- Disponibilidad: `/api/v1/availability/`.
- Vite redirige `/api` a Django en **el servidor de desarrollo**, evitando CORS entre los puertos 5173 y 8000. Para solicitudes locales permitidas desde `127.0.0.1:5173` o `localhost:5173`, el proxy adapta `Origin` a Django sin deshabilitar la validación del token CSRF. Este comportamiento no debe utilizarse como sustituto de una configuración segura de producción.
- En producción debes servir ambos bajo un mismo origen seguro o configurar proxy, HTTPS y CSRF según tu arquitectura. El proxy de desarrollo **no es una configuración de producción**.
- Los módulos Caja, Laboratorio, Reportes y Administración se muestran como futuros, sin aparentar funcionalidad que aún no existe.
- El nuevo estado «En atención / Finalizada» se incorporará cuando se implemente Agenda etapa 5 en el backend.

## Prueba rápida con datos actuales

1. Ingresa con el usuario de recepción que tiene acceso a Clínica Dental Demo.
2. Elige Sucursal Central.
3. Ve a **Agenda clínica** y selecciona la fecha **11/01/2027**.
4. Cambia entre **Día**, **Semana**, **Mes** y **Listado**. El listado también permite ver citas de fechas anteriores y futuras.
5. En **Día**, elige el profesional Juan Ruiz y verifica los horarios libres.
6. Abre **Nueva reserva** y elige un paciente habilitado de Sucursal Central.
7. Crea, confirma, reprograma y cancela una cita de prueba. Verifica su estado en las cuatro vistas.

## Alcance y escalabilidad

Las vistas semanal, mensual y de listado general funcionan **sin cambios en Django**: obtienen las reservas accesibles de la sucursal mediante `GET /api/v1/bookings/?branch=...` y las agrupan en el navegador. El cliente usa la paginación existente (100 registros por página, hasta 100 páginas) y mantiene caché mientras se navega entre fechas. Después de crear, confirmar, reprogramar o cancelar, actualiza los datos del servidor.

En producción con más de 10.000 citas en una sucursal, se recomienda incorporar filtros `start_date` y `end_date` en el backend, paginación por servidor y estadísticas agregadas. Esta entrega está orientada al uso inicial del proyecto.

**Nota de validación:** se comprobó la sintaxis de todos los archivos TypeScript y TSX. No fue posible descargar dependencias ni ejecutar `npm run build` en el entorno de preparación (registro de npm sin acceso). La compilación final y las pruebas conectadas se deben efectuar en el equipo con el backend Django encendido.

## Commit sugerido

```bash
git add frontend
git commit -m "feat: modernizar agenda con vistas diaria, semanal, mensual y listado"
git push
```

## Nota de privacidad

No registres información clínica sensible en las notas administrativas de reservas. El servidor Django mantiene la verificación de acceso por organización y sucursal.
