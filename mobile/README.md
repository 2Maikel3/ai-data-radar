# Radar móvil (solo lectura)

Web privada para consultar el radar desde el móvil. Lee de Supabase con
inicio de sesión (un único usuario, el de la tabla `app_owner`); no hay registro.
No incluye Preguntar ni Resumir (necesitan Ollama, que solo corre en tu Mac).

```bash
cd mobile
cp .env.example .env.local   # rellena URL y clave publicable de Supabase
npm install
npm run dev                  # http://localhost:3100
npm test
```

Secciones: Feed, Buscar (texto completo, no semántica), Tendencias, Alertas,
Digest (diario y semanal) y Biblioteca (solo lectura).

La seguridad la imponen las políticas RLS de Supabase (ver
`database/cloud/migrations/`); la clave publicable sin sesión no lee nada.
Digests y coincidencias de alertas los sube el sync diario
(`jobs/sync/cloud_extras.py`). Antes de usar la web hay que aplicar la migración
`20261212_mobile_web_data.sql`, crear el usuario en Supabase Auth, insertarlo en
`app_owner` y desactivar los registros nuevos.
