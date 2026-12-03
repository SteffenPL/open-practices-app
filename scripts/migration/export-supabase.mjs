// Read-only private migration snapshot. Reads credentials from .env.local.
// Run: node scripts/migration/export-supabase.mjs
import { chmodSync, existsSync, mkdirSync, readFileSync, writeFileSync } from 'node:fs'
import { homedir } from 'node:os'
import path from 'node:path'
import { spawnSync } from 'node:child_process'
import { fileURLToPath } from 'node:url'

const repo = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '../..')
const backupDir = path.join(homedir(), 'open-practices-migration')
mkdirSync(backupDir, { recursive: true, mode: 0o700 })
chmodSync(backupDir, 0o700)
function parseEnv(text) {
  return Object.fromEntries(text.split(/\r?\n/).flatMap((line) => {
    const match = line.match(/^\s*(?:export\s+)?([A-Za-z_][A-Za-z0-9_]*)=(.*)\s*$/)
    if (!match) return []
    let value = match[2].trim()
    if ((value.startsWith('"') && value.endsWith('"')) || (value.startsWith("'") && value.endsWith("'"))) value = value.slice(1, -1)
    return [[match[1], value]]
  }))
}
const env = parseEnv(readFileSync(path.join(repo, '.env.local'), 'utf8'))
const token = env.SUPABASE_ACCESS_TOKEN
const appUrl = env.VITE_SUPABASE_URL
if (!token || !appUrl) throw new Error('.env.local must define SUPABASE_ACCESS_TOKEN and VITE_SUPABASE_URL')
const projectRef = new URL(appUrl).hostname.split('.')[0]
const dbRef = env.SUPABASE_DB_URL ? new URL(env.SUPABASE_DB_URL).hostname.match(/^db\.([^.]+)\./)?.[1] : null
if (dbRef && dbRef !== projectRef) console.warn('Database URL project differs from app URL; exporting the app URL project.')
async function sql(query) {
  const response = await fetch(`https://api.supabase.com/v1/projects/${projectRef}/database/query`, {
    method: 'POST', headers: { Authorization: `Bearer ${token}`, 'Content-Type': 'application/json' },
    body: JSON.stringify({ query }),
  })
  if (!response.ok) throw new Error(`Supabase query failed (HTTP ${response.status})`)
  return response.json()
}

// Discover table names, then read all rows in one SQL statement for one MVCC snapshot.
const catalog = await sql("select t.table_schema,t.table_name,jsonb_object_agg(c.column_name,jsonb_build_object('data_type',c.data_type,'udt_name',c.udt_name) order by c.ordinal_position) as columns from information_schema.tables t join information_schema.columns c using(table_schema,table_name) where t.table_type='BASE TABLE' and t.table_schema in ('public','auth','storage') group by t.table_schema,t.table_name order by t.table_schema,t.table_name")
const selected = catalog.filter(({ table_schema: schema, table_name: name }) =>
  schema === 'public' || (schema === 'auth' && ['users', 'identities'].includes(name)) ||
  (schema === 'storage' && ['buckets', 'objects'].includes(name)))
const expressions = selected.map(({ table_schema: schema, table_name: name }) => {
  const value = schema === 'auth' && name === 'users'
    ? "jsonb_build_object('id',t.id,'email',t.email,'created_at',t.created_at,'updated_at',t.updated_at,'last_sign_in_at',t.last_sign_in_at,'confirmed_at',t.confirmed_at,'raw_user_meta_data',t.raw_user_meta_data,'raw_app_meta_data',t.raw_app_meta_data)"
    : schema === 'auth' && name === 'identities'
      ? "jsonb_build_object('id',t.id,'user_id',t.user_id,'provider',t.provider,'provider_id',t.provider_id,'identity_data',t.identity_data,'created_at',t.created_at,'updated_at',t.updated_at,'last_sign_in_at',t.last_sign_in_at)"
      : 'to_jsonb(t)'
  return `'${schema}.${name}',coalesce((select jsonb_agg(${value}) from ${schema}.${name} t),'[]'::jsonb)`
})
const result = await sql(`select jsonb_build_object(${expressions.join(',')}) as snapshot`)
const tables = result?.[0]?.snapshot
if (!tables || typeof tables !== 'object') throw new Error('Single-query snapshot returned an unexpected result')
const capturedAt = new Date().toISOString()
const googleIdentities = (tables['auth.identities'] ?? [])
  .filter((i) => i.provider === 'google' && i.provider_id && i.user_id)
  .map((i) => ({ subject: i.provider_id, owner_id: i.user_id }))
const storageObjects = (tables['storage.objects'] ?? []).map((r) => ({ bucket_id: r.bucket_id, name: r.name, owner: r.owner ?? null, created_at: r.created_at ?? null, updated_at: r.updated_at ?? null, metadata: r.metadata ?? null }))
const rowCounts = Object.fromEntries(Object.entries(tables).map(([name, rows]) => [name, rows.length]))
// Guard against exporting an empty/wrong project or a partial source result.
// Lower counts require an explicit review before any fresh export is accepted.
const auditedMinimums = {
  'auth.users': 2, 'auth.identities': 2, 'public.profiles': 2,
  'public.practices': 4, 'public.elements': 3, 'public.options': 4,
  'public.tools': 57, 'public.tool_revisions': 114,
  'public.practice_tool_setups': 1, 'public.practice_tool_mentions': 1,
  'public.my_skills_configs': 1, 'public.my_skills_setups': 1,
}
for (const [name, min] of Object.entries(auditedMinimums)) {
  if ((rowCounts[name] ?? 0) < min) throw new Error(`Source count for ${name} is below the audited minimum; refusing export`)
}
const bucketCounts = Object.fromEntries((tables['storage.buckets'] ?? []).map((b) => [b.id, storageObjects.filter((o) => o.bucket_id === b.id).length]))
const tableColumns = Object.fromEntries(selected.map((table) => [`${table.table_schema}.${table.table_name}`, table.columns]))
const snapshot = { capturedAt, projectRef, tables, tableColumns, googleIdentities, inventory: { rowCounts, storageBuckets: tables['storage.buckets'] ?? [], storageObjectCounts: bucketCounts, firebaseReferences: [] } }
const stamp = capturedAt.replace(/[-:]/g, '').replace(/\.\d+Z$/, 'Z')
const jsonPath = path.join(backupDir, `supabase-source-${stamp}.json`)
const sqlitePath = path.join(backupDir, `supabase-source-${stamp}.sqlite`)
const appPath = process.env.MIGRATION_APP_DB_PATH || path.join(backupDir, 'app.sqlite')
if ([jsonPath, sqlitePath, appPath].some(existsSync)) throw new Error('Output artifact already exists; refusing to overwrite it')
writeFileSync(jsonPath, JSON.stringify(snapshot, null, 2), { mode: 0o600 })
const materialized = spawnSync('python3', [path.join(path.dirname(fileURLToPath(import.meta.url)), 'materialize.py'), jsonPath, sqlitePath, appPath], { encoding: 'utf8' })
if (materialized.status !== 0) throw new Error('SQLite materialization failed')
console.log(`Consistent read-only snapshot complete: ${Object.keys(tables).length} tables at ${backupDir}`)
console.log(`Runtime database: ${appPath}`)
console.log(`Rows: ${Object.entries(rowCounts).map(([name, count]) => `${name}=${count}`).join(', ')}`)
