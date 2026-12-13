// Serve the same signed-in, empty feed used by the editor layout check.
import { createServer } from 'vite'

const hasDesktop = process.platform !== 'linux' || Boolean(process.env.DISPLAY || process.env.WAYLAND_DISPLAY)

const server = await createServer({
  server: { host: '127.0.0.1', open: hasDesktop ? '/#/feed' : false },
  plugins: [{
    name: 'editor-preview',
    configureServer(vite) {
      vite.middlewares.use((req, res, next) => {
        const path = req.url?.split('?')[0]
        if (!path?.startsWith('/auth/') && !path?.startsWith('/api/')) return next()

        if (req.method === 'GET' && path === '/api/preview') return next()

        let data
        if (req.method === 'GET' && path === '/auth/session') {
          data = { signedIn: true, loginAvailable: true, profileId: '01892bdd-e208-4621-95ed-455459573954', displayName: 'Test writer' }
        } else if (req.method === 'GET' && path === '/api/profiles/search') {
          const query = new URL(req.url, 'http://localhost').searchParams.get('q')?.trim().toLowerCase()
          const writer = { id: '01892bdd-e208-4621-95ed-455459573954', display_name: 'Test writer' }
          data = { items: query && writer.display_name.toLowerCase().includes(query) ? [writer] : [] }
        } else if (req.method === 'GET' && path === '/api/practices') {
          data = { items: [], has_more: false }
        } else {
          res.statusCode = 501
          data = { error: 'This local editor preview supports drafting only.' }
        }
        res.setHeader('Content-Type', 'application/json')
        res.end(JSON.stringify(data))
      })
    },
  }],
})
await server.listen()
server.printUrls()
