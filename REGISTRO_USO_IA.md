# Registro de uso de IA

Este registro conserva las contribuciones documentadas. Está incompleto para el
equipo: cada integrante debe revisar y añadir sus propias actividades. La
información heredada de otros documentos se identifica como reportada, no como
verificada en esta actualización.

| Fecha | Responsable | Herramienta | Uso y resultado | Verificación y límites |
| --- | --- | --- | --- | --- |
| 28/11/2026 | Núñez, según su entrega | ChatGPT, modelo indicado como GPT-6.2 en `backend/README_NUNEZ.md` | Adaptadores de documentos, modelos, repositorio, migración y pruebas iniciales | Dato trasladado de la entrega; no se verificó independientemente en esta actualización. |
| 01/12/2026 | Valencia | Asistente de IA usando Copilot SDK en VS Code | Auditoría de interfaz, ajuste del evaluador T26, corrección del esquema numérico de `nivel_fidelidad`, smoke tests reales y trazabilidad por proveedor. | 81 pruebas backend y `compileall` pasaron; build y lint frontend pasaron. Una repetición por cada caso sintético completó sin el error de enum anterior, pero su informe se generó antes de instrumentar. Una prueba directa posterior registró Gemini `gemini-3.5-flash-lite` como exitoso; respondió 9 palabras ante una petición de 10. Groq no fue probado. Esta prueba no cuenta para las repeticiones de T26. El evaluador cargó las credenciales localmente; no se inspeccionaron ni publicaron sus valores. Revisión humana pendiente. |
