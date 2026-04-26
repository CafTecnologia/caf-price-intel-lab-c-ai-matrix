# AI Market Matrix

App local para convertir archivos de compra o contratacion en una matriz normalizada de 15 columnas, exportable a Excel y lista para integrarse con Odoo 19 Community.

## Que queda listo

- Backend FastAPI con SQLite local.
- Parser de `.xlsx`, `.xls`, `.csv`, `.docx`, `.pdf`, `.txt`.
- Proyectos persistentes: cada corrida queda guardada y se puede reabrir.
- Configuracion IA persistente en SQLite.
- Botones de `Guardar configuracion` y `Probar conexion`.
- Proveedores listos: `openai`, `deepseek`, `gemini`, `claude`.
- Modo `demo` para probar sin llaves.
- Exportacion `.xlsx`.
- Addon Odoo 19 Community: `odoo_ai_market_matrix`.

## Ejecutar en Windows

```powershell
cd C:\Users\Cande\gestion-proyectos\prueba\ai-market-matrix
Copy-Item .env.example .env
.\run.ps1
```

Abre:

```text
http://127.0.0.1:8000
```

## Configuracion en la app

La configuracion principal ya se hace desde la interfaz:

- pestañas por proveedor
- API key
- modelo actual sugerido
- base URL
- prueba de conexion
- guardar
- marcar como proveedor por defecto para proyectos nuevos

La configuracion queda guardada en SQLite y se reutiliza en las nuevas corridas.

## Defaults de modelos actuales

- OpenAI: `gpt-5.2`, `gpt-5-mini`, `gpt-5-nano`
- DeepSeek: `deepseek-reasoner`, `deepseek-chat`
- Gemini: `gemini-3.1-pro-preview`, `gemini-3-flash-preview`, `gemini-3.1-flash-lite-preview`, `gemini-2.5-pro`, `gemini-2.5-flash`, `gemini-2.5-flash-lite`
- Claude: `claude-opus-4-1-20250805`, `claude-opus-4-20250514`, `claude-sonnet-4-20250514`

## Variables de entorno opcionales

La UI ya resuelve casi todo, pero puedes sembrar defaults desde `.env`:

```env
AI_PROVIDER=demo
OPENAI_API_KEY=
OPENAI_MODEL=gpt-5.2
DEEPSEEK_API_KEY=
DEEPSEEK_MODEL=deepseek-reasoner
GEMINI_API_KEY=
GEMINI_MODEL=gemini-2.5-pro
CLAUDE_API_KEY=
CLAUDE_MODEL=claude-sonnet-4-20250514
```

## Pruebas

```powershell
cd C:\Users\Cande\gestion-proyectos\prueba\ai-market-matrix
.\.venv\Scripts\pytest.exe
```

## API principal

- `GET /api/health`
- `GET /api/config`
- `POST /api/config`
- `POST /api/config/test`
- `GET /api/providers`
- `POST /api/projects`
- `GET /api/projects`
- `GET /api/projects/{id}`
- `GET /api/projects/{id}/export.xlsx`

Compatibilidad anterior:

- `POST /api/jobs`
- `GET /api/jobs`
- `GET /api/jobs/{id}`
- `GET /api/jobs/{id}/export.xlsx`

## Odoo 19 Community

Copia `odoo_ai_market_matrix` al directorio de addons de Odoo, actualiza apps e instala el modulo.

El modulo sigue pudiendo llamar al servicio local/API en:

```text
http://127.0.0.1:8000/api/jobs
```

Si prefieres, tambien puedes migrarlo a `/api/projects`.

## Nota comercial

El benchmarking real depende del proveedor IA y de si su cuenta/modelo tiene acceso a busqueda web o herramientas equivalentes. La app obliga la estructura de salida y deja rastro cuando faltan fuentes, costos o techo de referencia.

En particular, DeepSeek en esta version de la app no tiene una herramienta de busqueda web conectada. Por eso puede funcionar bien para reconstruccion y lectura tecnica del documento, pero quedarse corto en columnas de fuentes, costos y margen cuando el benchmark depende de fuentes externas.

Gemini si puede trabajar con grounding en Google Search en esta app cuando activas la opcion de busqueda web en configuracion. La integracion usa la herramienta oficial `google_search` de la API de Gemini.
