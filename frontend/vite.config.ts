import { defineConfig } from 'vite';
import { resolve } from 'path';
import fs from 'fs';

const candidatePaths = [
  resolve(__dirname, '../../UI_Componentes/src/index.ts'),
  resolve(__dirname, '../UI_Componentes/src/index.ts'),
  resolve(__dirname, 'UI_Componentes/src/index.ts')
];
const localUiPath = candidatePaths.find(p => fs.existsSync(p));
const hasLocalUi = Boolean(localUiPath);
const localUiDir = localUiPath ? resolve(localUiPath, '..') : '';

export default defineConfig({
  resolve: {
    // Uma única cópia do Leaflet: o kit (UI_Componentes) tem o próprio node_modules, e camadas criadas pelo app
    // em um mapa criado pelo kit falhavam em instanceof (ex.: linhas nunca eram recortadas/desenhadas).
    dedupe: ['leaflet'],
    alias: {
      leaflet: resolve(__dirname, 'node_modules/leaflet'),
      ...(hasLocalUi ? {
        'ui-components-kit$': localUiPath,
        'ui-components-kit': localUiDir,
        '@thibezer/ui-components-kit/style.css': resolve(localUiDir, 'tokens/index.css'),
        '@thibezer/ui-components-kit$': localUiPath,
        '@thibezer/ui-components-kit': localUiDir
      } : {})
    }
  },
  server: {
    port: 5173,
    proxy: {
      '/api': 'http://127.0.0.1:8000',
      '/nuvem': 'http://127.0.0.1:8000',
      '/ui-kit': 'http://127.0.0.1:8000',
      '/ws': {
        target: 'ws://127.0.0.1:8000',
        ws: true
      }
    }
  },
  build: {
    rollupOptions: {
      input: {
        main: resolve(__dirname, 'index.html'),
        principal: resolve(__dirname, 'principal.html'),
        config: resolve(__dirname, 'config_mapa.html')
      },
      output: {
        manualChunks(id) {
          if (id.includes('node_modules/leaflet')) {
            return 'leaflet-vendor';
          }
          if (id.includes('node_modules/@fluentui')) {
            return 'fluent-vendor';
          }
          if (id.includes('node_modules/lucide')) {
            return 'icons-vendor';
          }
        }
      }
    }
  }
});
