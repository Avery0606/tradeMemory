// 在此目录执行 npm install 和 npm run build，双击 index.html 离线预览。
import { createRequire } from 'node:module'
import { delimiter, dirname, resolve } from 'node:path'
import { readFile, writeFile } from 'node:fs/promises'

const require = createRequire(import.meta.url)
const { build } = require('esbuild')

const result = await build({
  entryPoints: ['app.js'],
  nodePaths: process.env.NODE_PATH?.split(delimiter),
  bundle: true,
  minify: true,
  write: false
})
const template = await readFile('template.html', 'utf8')
const logo = await readFile('../../docs/media/icon.png', 'base64')
const license = await readFile(resolve(dirname(require.resolve('three')), '../LICENSE'), 'utf8')
const script = result.outputFiles[0].text
const views = await Promise.all(Array.from({length:24}, async (_,i)=>{
  const file = 'view-' + String(i).padStart(2,'0') + '.webp'
  return 'data:image/webp;base64,' + await readFile(file,'base64')
}))
await writeFile('index.html', template
  .replace('view-00.webp', views[0])
  .replace('>[]</script>', () => '>' + JSON.stringify(views.slice(1)) + '</script>')
  .replace('../../docs/media/icon.png', 'data:image/png;base64,' + logo)
  .replace('<script type="module" src="app.js"></script>', () =>
    `<script>/* ${license} */${script}</script>`))
