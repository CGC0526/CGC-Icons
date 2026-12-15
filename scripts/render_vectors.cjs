/** Render trusted local SVG masters into a separate staging directory. */
const fs = require('node:fs/promises');
const path = require('node:path');
const {chromium} = require('playwright');
const masters = path.join(__dirname, '../docs/artwork/retina');
const recipes = {
  'app-uber': ['app-uber', 384, 384, '#080808', 'invert(1)'],
  'app-midjourney': ['app-midjourney', 386, 386, '#fff'],
  'app-hulu': ['app-hulu', 387, 130, '#081b18'],
  'app-caldotcom': ['cal-black', 464, 464],
  'app-n8n': ['n8n', 448, 180],
  'app-invoke-ai': ['docs_public_favicon', 464, 464],
  'app-grab': ['grab', 390, 142, '#fcfdfc'],
};

function contour() {
  const curve = Array.from({length:181}, (_, i) => {
    const t = i / 180, u = 1 - t;
    return [4 * .2176 * u * t**3 + .3306 * t**4, 4 * .2176 * t * u**3 + .3306 * u**4];
  });
  const opposite = [...curve].reverse();
  const points = [...curve, ...opposite.map(([x,y]) => [1-x,y]),
                  ...curve.map(([x,y]) => [1-x,1-y]), ...opposite.map(([x,y]) => [x,1-y])];
  return 'polygon(' + points.map(([x,y]) => (x*100).toFixed(5)+'% '+(y*100).toFixed(5)+'%').join(',') + ')';
}

async function render(output) {
  await fs.mkdir(output);
  const browser = await chromium.launch({executablePath: process.env.CGC_BROWSER});
  try {
    const page = await browser.newPage();
    for (const file of await fs.readdir(masters)) {
      if (file.startsWith('flag-shape-') && file.endsWith('.svg')) {
        const id = file.slice(0,-4);
        recipes[id] = [id,288,288];
      }
    }
    for (const [id,[name,width,height,bg,filter]] of Object.entries(recipes)) {
      const side = id.startsWith('flag-') ? 288 : 512;
      const svg = await fs.readFile(path.join(masters,name+'.svg'));
      const clip = bg || width === 464 ? contour() : 'none';
      const shadow = id === 'app-grab' ? 'inset 0 0 0 4px #dae4dd' : 'none';
      await page.setViewportSize({width:side,height:side});
      await page.setContent(`<style>
        body,div{margin:0;display:grid;place-items:center}
        body{height:100vh}
        div{width:${Math.min(side,464)}px;aspect-ratio:1;background:${bg || 'transparent'};clip-path:${clip};box-shadow:${shadow}}
        img{width:${width}px;height:${height}px;object-fit:contain;filter:${filter || 'none'}}
        </style><div><img src="data:image/svg+xml;base64,${svg.toString('base64')}"></div>`);
      await page.locator('img').evaluate(img => img.decode());
      await page.screenshot({omitBackground:true,path:path.join(output,id+'.png')});
    }
  } finally {
    await browser.close();
  }
}

render(process.argv[2]).catch(error => {console.error(error); process.exitCode = 1;});
