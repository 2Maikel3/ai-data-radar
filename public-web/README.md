# Radar público (solo lectura)

Versión abierta, sin cuentas ni IA: Lo último, Tendencias y Resumen semanal.
Lee con la clave anónima de Supabase únicamente las tablas `public_documents`,
`public_trends` y `public_digests` (las rellena el sync diario, ver
`jobs/sync/public_extras.py`). Muestra título, enlace y un extracto breve; nunca
texto completo ni nada personal (biblioteca, notas, alertas).

```bash
cd public-web
cp .env.example .env.local   # URL y clave publicable de Supabase
npm install && npm run dev   # http://localhost:3200
npm test
```

Las páginas se regeneran como máximo cada hora (`revalidate = 3600`), así que la
base recibe unas pocas consultas por hora aunque haya mucho tráfico. Para
apagarla: quitar las políticas `public_read` de esas tres tablas.
