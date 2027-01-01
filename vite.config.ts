import { defineConfig } from 'vitest/config'
import react from '@vitejs/plugin-react'
import tailwind from '@tailwindcss/vite'

const apiPort = Number(process.env.VYAPARFLOW_API_PORT ?? 8000)
const uiPort = Number(process.env.VYAPARFLOW_UI_PORT ?? 5173)

export default defineConfig({
  plugins: [react(), tailwind()],
  server: {
    port: uiPort,
    strictPort: true,
    fs: {
      deny: [
        '.env', '.env.*', '*.{crt,pem,key,p12,pfx,cer,der}', '.npmrc', '.yarnrc.yml', '**/.git/**',
        '**/.cache/**', '**/.venv/**', '**/.aws/**', '**/.vercel/**', '**/.neon/**',
        '*.{db,db-*,sqlite,sqlite-*,sqlite3,sqlite3-*,dump,log,wav,webm,ogg,mp3,m4a,flac,opus,aac}',
      ],
    },
    watch: { ignored: ['**/.cache/**'] },
    proxy: { '/api': { target: 'http://127.0.0.1:' + apiPort, ws: true } },
  },
  test: { include: ['src/**/*.test.ts'] },
})
