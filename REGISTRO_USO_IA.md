# Registro de uso de IA

Este registro conserva las contribuciones documentadas. Está incompleto para el
equipo: cada integrante debe revisar y añadir sus propias actividades. La
información heredada de otros documentos se identifica como reportada, no como
verificada en esta actualización.

| Fecha | Responsable | Herramienta | Uso y resultado | Verificación y límites |
| --- | --- | --- | --- | --- |
| 28/11/2026 | Núñez, según su entrega | ChatGPT, modelo indicado como GPT-6.2 en `backend/README_NUNEZ.md` | Adaptadores de documentos, modelos, repositorio, migración y pruebas iniciales | Dato trasladado de la entrega; no se verificó independientemente en esta actualización. |
| 01/12/2026 | Valencia | Asistente de IA usando Copilot SDK en VS Code | Auditoría de interfaz, ajuste del evaluador T26, corrección del esquema numérico de `nivel_fidelidad`, trazabilidad por proveedor, evaluación completa con casos sintéticos y pruebas de integración backend para T19. | 86 pruebas backend pasaron; `compileall`, build y lint frontend también pasaron. Las pruebas nuevas cubren el endpoint SSE con pipeline/LLM simulados, CORS local, token de acceso, rate limit y validación de entrada; no se llamaron proveedores LLM durante este trabajo de integración. Las tres repeticiones por caso de T26 completaron. Gemini devolvió HTTP 429 en 13 intentos y Groq completó los respaldos; el informe conserva proveedor, modelo, esquema y estado, sin CV ni respuestas crudas. El puntaje ATS sigue pendiente de T11. Una prueba directa aparte respondió 9 de 10 palabras con Gemini `gemini-3.5-flash-lite`. Las credenciales se cargaron localmente; sus valores no se inspeccionaron ni publicaron. Revisión humana pendiente. |
