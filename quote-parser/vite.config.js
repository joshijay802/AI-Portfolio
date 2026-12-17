import { defineConfig, loadEnv } from 'vite';
import react from '@vitejs/plugin-react';

// The browser calls /api/chat. Vite's server adds the API key and forwards the request to OpenAI,
// so the key stays in the Node process and never reaches the page.
// ponytail: this proxy exists only under `npm run dev` and `npm run preview`; a hosted copy needs its own small server.
export default defineConfig(({ mode }) => {
  const env = loadEnv(mode, process.cwd(), '');
  const proxy = {
    '/api/chat': {
      target: 'https://api.openai.com',
      changeOrigin: true,
      rewrite: () => '/v1/chat/completions',
      headers: { Authorization: `Bearer ${env.OPENAI_API_KEY ?? ''}` },
    },
  };
  return {
    plugins: [react()],
    server: { port: 3000, proxy },
    preview: { port: 3000, proxy },
  };
});
