import { fileURLToPath, URL } from 'node:url';
import { defineConfig, type Plugin } from 'vite';
import react from '@vitejs/plugin-react';

// 部署前缀。本地开发和默认构建在根路径；GitHub Pages 挂在仓库名子路径下，
// CI 构建时设 VITE_BASE=/earth-deep-time/。运行时代码用 import.meta.env.BASE_URL 读同一个值。
const base = process.env.VITE_BASE ?? '/';

// GitHub Pages 默认对站点跑 Jekyll 处理，会跳过下划线开头的文件；
// 放一个空的 .nojekyll 关掉这层处理，原样伺服静态文件。
function nojekyll(): Plugin {
  return {
    name: 'emit-nojekyll',
    apply: 'build',
    generateBundle() {
      this.emitFile({ type: 'asset', fileName: '.nojekyll', source: '' });
    },
  };
}

// 网页资产由科学管线生成到 datasets/web/（入库，三个数据源的许可都允许再分发）。
// 把它设成 publicDir：开发时由 vite 直接提供，构建时整目录拷进 dist/。
// 目录还不存在时 vite 会跳过。
export default defineConfig({
  plugins: [react(), nojekyll()],
  base,
  publicDir: fileURLToPath(new URL('../../datasets/web', import.meta.url)),
  server: {
    port: 5173,
    strictPort: false,
  },
  build: {
    // 占位数据是动态 import，关着的时候会被摇掉，不进 dist。
    chunkSizeWarningLimit: 1200,
  },
});
