### Incorporar agendas por profesional y retención de cupos por cinco minutos

**Estado:** En validación
**Prioridad:** Alta
**Módulos:** `apps.appointments`, `apps.bookings`, `apps.agenda_resources`, pantallas de Administración y Agenda.

Se integró la creación y edición de jornadas en el perfil del odontólogo, reutilizando `ProfessionalSchedule`. El profesional dispone de una vista de solo lectura; los cambios siguen restringidos a administración.

Se agregó configuración opcional de sillones por sucursal, con turnos de asignación y validación de solapamientos. Al reservar, el backend comprueba disponibilidad del odontólogo y del sillón, y guarda la ocupación con restricción de exclusión en PostgreSQL.

La selección de hora genera un bloqueo temporal de cinco minutos (`SlotHold`). Su confirmación, vencimiento o liberación se valida en Django dentro de transacciones para impedir dobles reservas entre recepcionistas concurrentes. En la interfaz se agregó un calendario con días sin jornada, horarios ocupados y cupos libres.

**Validación:** sintaxis y prueba del instalador incremental realizadas. Pendientes migraciones, suite Django, compilación React y checklist funcional en el entorno local.

**Commit:** `feat: integrar jornadas profesionales sillones opcionales y retencion temporal de citas`
