# Notas de la versión Odontograma Interactivo 1.0

**Backend:** `apps.odontogram` nuevo con modelos `DentalChart` y `DentalChartEvent`, reglas de dominio, API REST bajo `/api/v1/clinical/patients/<id>/odontogram/` y pruebas automatizadas.

**Frontend:** archivo nuevo `src/components/OdontogramWorkspace.tsx`, ampliación de `types.ts`, `lib/api.ts`, nueva pestaña en Ficha Clínica y estilos de odontograma añadidos al CSS existente. Paquete frontend 0.6.0.

**Integridad:** se entregan carpetas completas para combinar. No elimina tablas, migraciones ni endpoints anteriores.

**Verificaciones realizadas en el entorno de preparación:** compilación sintáctica Python, análisis sintáctico TypeScript, pruebas de dominio independientes (FDI, superficies, rectificaciones), idempotencia del instalador y estructura del ZIP. La ejecución real de las pruebas Django y `npm run build` queda pendiente en el PC del proyecto; npm no pudo descargar dependencias en este entorno.
