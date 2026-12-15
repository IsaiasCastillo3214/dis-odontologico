import { defineConfig, loadEnv } from 'vite';
import react from '@vitejs/plugin-react';
import tailwindcss from '@tailwindcss/vite';
export default defineConfig(({ mode }) => {
    const env = loadEnv(mode, process.cwd(), 'VITE_');
    const backendOrigin = env.VITE_API_PROXY_TARGET || 'http://127.0.0.1:8000';
    const trustedLocalFrontend = new Set([
        'http://127.0.0.1:5173',
        'http://localhost:5173',
    ]);
    return {
        plugins: [react(), tailwindcss()],
        server: {
            host: '0.0.0.0',
            port: 5173,
            strictPort: true,
            proxy: {
                '/api': {
                    target: backendOrigin,
                    changeOrigin: true,
                    // Solo para desarrollo local: Django valida Origin contra Host.
                    // El navegador ve :5173, pero Django recibe la petición en :8000.
                    // Se exige igualmente la cookie de sesión y X-CSRFToken.
                    configure(proxy) {
                        proxy.on('proxyReq', (proxyReq, req) => {
                            const origin = req.headers.origin;
                            if (origin && trustedLocalFrontend.has(origin)) {
                                proxyReq.setHeader('origin', new URL(backendOrigin).origin);
                            }
                        });
                    },
                },
            },
        },
    };
});
