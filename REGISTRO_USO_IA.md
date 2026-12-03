# Registro de uso de IA

Este registro conserva las contribuciones documentadas. Está incompleto para el
equipo: cada integrante debe revisar y añadir sus propias actividades. La
información heredada de otros documentos se identifica como reportada, no como
verificada en esta actualización.

| Fecha | Responsable | Herramienta | Uso y resultado | Verificación y límites |
| --- | --- | --- | --- | --- |
| 28/11/2026 | Núñez, según su entrega | ChatGPT, modelo indicado como GPT-6.2 en `backend/README_NUNEZ.md` | Adaptadores de documentos, modelos, repositorio, migración y pruebas iniciales | Dato trasladado de la entrega; no se verificó independientemente en esta actualización. |
| 01/12/2026 | Valencia | Asistente de IA usando Copilot SDK en VS Code | Auditoría de interfaz, ajuste del evaluador T26, corrección del esquema numérico de `nivel_fidelidad`, trazabilidad por proveedor y evaluación completa con casos sintéticos. | 81 pruebas backend y `compileall` pasaron; build y lint frontend pasaron. Las tres repeticiones por caso completaron. Gemini devolvió HTTP 429 en 13 intentos y Groq completó los respaldos; el informe conserva proveedor, modelo, esquema y estado, sin CV ni respuestas crudas. El puntaje ATS sigue pendiente de T11. Una prueba directa aparte respondió 9 de 10 palabras con Gemini `gemini-3.5-flash-lite`. Las credenciales se cargaron localmente; sus valores no se inspeccionaron ni publicaron. Revisión humana pendiente. |
| 02/12/2026 | Valencia | Asistente de IA usando Copilot SDK en VS Code | Integración en Valencia de las entregas Cruz T05 (creación administrativa de invitaciones) y T11 (comparador determinista), ampliación de pruebas de integración y actualización documental. | 94 pruebas backend pasaron en Python 3.14. Se cubren SSE con pipeline/LLM simulados, CORS local, token, rate limit, validación, endpoint administrativo y comparador integrado al pipeline; se añadió una protección contra coincidencias de términos dentro de otras palabras. No se hicieron llamadas a proveedores LLM. El puntaje T11 es preliminar (60 % obligatorios y 25 % deseables); el 15 % de nivel/formación queda pendiente. |
