# Registro de uso de IA

Este registro conserva las contribuciones documentadas. Está incompleto para el
equipo: cada integrante debe revisar y añadir sus propias actividades. La
información heredada de otros documentos se identifica como reportada, no como
verificada en esta actualización.

| Fecha | Responsable | Herramienta | Uso y resultado | Verificación y límites |
| --- | --- | --- | --- | --- |
| 28/11/2026 | Núñez, según su entrega | ChatGPT, modelo indicado como GPT-6.2 en `backend/README_NUNEZ.md` | Adaptadores de documentos, modelos, repositorio, migración y pruebas iniciales | Dato trasladado de la entrega; no se verificó independientemente en esta actualización. |
| 01/12/2026 | Valencia | Asistente de IA usando Copilot SDK en VS Code | Auditoría de interfaz, ajuste del evaluador T26, corrección del esquema numérico de `nivel_fidelidad`, smoke test real y trazabilidad por proveedor para futuras corridas. | 81 pruebas backend y `compileall` pasaron; build y lint frontend pasaron. Con una repetición por cada caso sintético, ambos casos completaron y no se observó el error de enum anterior. El informe de esa corrida no identifica el proveedor porque se generó antes de instrumentar. No hubo otra llamada real. T26 sigue incompleta. El evaluador cargó las credenciales de forma local; no se inspeccionaron ni publicaron sus valores. Revisión humana pendiente. |
