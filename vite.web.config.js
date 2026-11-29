import { defineConfig } from 'vite'
import vue from '@vitejs/plugin-vue'

// 新版前端构建配置（与旧 src/ 完全隔离）
// 旧前端 = 762KB 无源码压缩包；这里是可维护的 Vue 3 源码工程
export default defineConfig({
  root: 'web',
  base: './',
  plugins: [vue()],
  build: {
    outDir: '../dist-web',
    emptyOutDir: true,
    chunkSizeWarningLimit: 900,
  },
  server: {
    port: 5180,
    proxy: {
      '/api': { target: 'https://mmsnpj.online', changeOrigin: true, secure: false },
    },
  },
})
