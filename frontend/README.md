# DIS Odontológico · Agenda 3.0

Frontend React + TypeScript + Vite + Tailwind CSS, compatible con la Agenda 2.0. Conserva las pantallas de **Dashboard, Agenda día/semana/mes/listado, Pacientes** y añade **Atenciones del día**.

## Agenda 3.0

- Vista operacional con tablero: **Por llegar → Recepción y espera → En atención → Cerradas**.
- Estados: `SCHEDULED`, `CONFIRMED`, `ARRIVED`, `WAITING`, `IN_PROGRESS`, `COMPLETED`, `NO_SHOW`, `CANCELLED`.
- Métricas por estado, filtros por profesional y paciente, navegación de fechas y detalle de cada cita.
- Acciones contextualizadas según rol: Recepción registra llegada/espera/ausencia; Odontólogo inicia/finaliza **sus citas**; ADMIN/superusuario supervisa las transiciones.
- Consulta del historial de transiciones en el detalle de la cita.
- El servidor valida todos los permisos, estados y fechas, incluso si se manipula el frontend.

## Compatibilidad

**Requiere instalar simultáneamente los archivos modificados del backend**, ejecutar `python manage.py makemigrations bookings` y `python manage.py migrate` antes de abrir Agenda 3.0. NO basta con reemplazar el frontend.

Se reutilizan los endpoints existentes de Django y se agregan:

```http
POST /api/v1/bookings/{uuid}/transition/     {"status":"ARRIVED"}
GET  /api/v1/bookings/{uuid}/history/
```

La disponibilidad y la exclusión de PostgreSQL mantienen ocupados los horarios con estados `SCHEDULED`, `CONFIRMED`, `ARRIVED`, `WAITING`, `IN_PROGRESS`, `COMPLETED`; `NO_SHOW` y `CANCELLED` no bloquean nuevos intervalos. Una reserva **completada** sigue reservando su horario para preservar el historial, sin admitir reprogramación.

La atención sólo puede marcarse a partir del día de su cita (hora local `America/Santiago`). La inasistencia sólo puede registrarse a partir de la hora prevista. Por eso la cita de prueba del **11/01/2027** no permitirá registrar llegada antes de esa fecha. Es deliberado, para evitar estados ficticios en producción.

## Instalación

Consulta `LEEME_INSTALACION.md` en el ZIP para las instrucciones completas de respaldo, copiado, migración, tests y arranque en Windows 11.

## Importante para seguridad y privacidad

No incluir diagnósticos, antecedentes clínicos, RUT u otra información sensible en las notas administrativas ni en las observaciones de transición. El historial guarda actor/fecha/estado, no reemplaza la futura ficha clínica ni su auditoría especializada.

## Validación

Se completó validación estática y de sintaxis de Python y archivos TSX/TS. No se pudo instalar dependencias npm ni ejecutar Django/las migraciones en el entorno de creación. Debes correr `python manage.py test apps.bookings` y `npm run build` en tu equipo antes de marcar el ticket como completado.
