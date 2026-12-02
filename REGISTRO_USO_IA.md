# Registro de uso de IA

Este registro conserva las contribuciones documentadas. Está incompleto para el
equipo: cada integrante debe revisar y añadir sus propias actividades. La
información heredada de otros documentos se identifica como reportada, no como
verificada en esta actualización.

| Fecha | Responsable | Herramienta | Uso y resultado | Verificación y límites |
| --- | --- | --- | --- | --- |
| 28/11/2026 | Núñez, según su entrega | ChatGPT, modelo indicado como GPT-6.2 en `backend/README_NUNEZ.md` | Adaptadores de documentos, modelos, repositorio, migración y pruebas iniciales | Dato trasladado de la entrega; no se verificó independientemente en esta actualización. |
| 01/12/2026 | Valencia | Asistente de IA usando Copilot SDK en VS Code | Auditoría de interfaz, ajuste del evaluador T26 para limitar repeticiones y corrección del esquema numérico de `nivel_fidelidad` para Gemini. | 80 pruebas backend y `compileall` pasaron; build y lint frontend pasaron. Se ejecutó una corrida por cada caso sintético; Gemini rechazó el enum numérico y el flujo de respaldo completó las evaluaciones. El esquema actualizado se validó localmente con el SDK, pero falta una nueva llamada real. El evaluador cargó las credenciales de forma local; no se inspeccionaron ni publicaron sus valores. Revisión humana pendiente. |
