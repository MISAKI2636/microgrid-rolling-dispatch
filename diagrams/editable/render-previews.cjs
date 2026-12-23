const path = require('path');
const sharp = require('sharp');
(async () => {
  for (const stem of ['figure-2-editable', 'figure-16-editable']) {
    await sharp(path.join(__dirname, stem + '.svg')).png().toFile(path.join(__dirname, stem + '.png'));
    const m = await sharp(path.join(__dirname, stem + '.png')).metadata();
    console.log(JSON.stringify({file: stem + '.png', width: m.width, height: m.height}));
  }
})();
