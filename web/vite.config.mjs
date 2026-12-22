import { defineConfig } from 'vite';
export default defineConfig({
  base: './',
  server: { proxy: { '/api/v2': 'http://127.0.0.1:8000' } },
  build: {
    rollupOptions: {
      output: { manualChunks(id) {
        if (id.includes('/node_modules/zrender/')) return 'zrender';
        if (id.includes('/node_modules/echarts/')) return 'echarts';
      } },
    },
  },
});
