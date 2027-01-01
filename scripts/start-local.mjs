import { spawn } from 'node:child_process'
import { once } from 'node:events'
import { fileURLToPath } from 'node:url'

const root = fileURLToPath(new URL('../', import.meta.url))
const python = process.platform === 'win32' ? '.venv/Scripts/python.exe' : '.venv/bin/python'
const children = new Set()
function start(command, args) {
  const child = spawn(command, args, { cwd: root, stdio: ['ignore', 'inherit', 'inherit'] })
  children.add(child)
  child.once('exit', () => children.delete(child))
  return once(child, 'exit')
}

const prepare = `
from alembic import command
from alembic.config import Config
from sqlalchemy.engine import make_url
from backend.config import settings

if settings.app_env != "local":
    raise SystemExit("Set APP_ENV=local for this launcher.")
for connection in (settings.database_url, settings.migration_database_url):
    if connection:
        url = make_url(connection.get_secret_value())
        if url.get_backend_name() != "sqlite" and url.host not in ("127.0.0.1", "localhost", "::1"):
            raise SystemExit("The local launcher requires a loopback PostgreSQL or SQLite database.")
command.upgrade(Config("alembic.ini"), "head")
`

let stopping = false
function stop() {
  stopping = true
  for (const child of children) child.kill()
}
process.once('SIGINT', stop)
process.once('SIGTERM', stop)

try {
  const [migration] = await start(python, ['-c', prepare])
  if (migration === 0 && !stopping) {
    const [code] = await Promise.race([
      start(python, ['-m', 'uvicorn', 'backend.main:app', '--host', '127.0.0.1',
        '--port', process.env.VYAPARFLOW_API_PORT ?? '8000', '--no-access-log']),
      start(process.execPath, ['node_modules/vite/bin/vite.js', '--host', '127.0.0.1']),
    ])
    if (!stopping) process.exitCode = code ?? 1
  } else if (!stopping) {
    process.exitCode = migration ?? 1
  }
} finally {
  stop()
}
