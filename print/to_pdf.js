// kampo_herbs.html -> kampo_herbs.pdf（A4）
// 使い方: node to_pdf.js [確認用にスクショするページ番号(カンマ区切り)] [出力先]
const { chromium } = require('playwright');
const path = require('path');

(async () => {
  const browser = await chromium.launch();
  const page = await browser.newPage();
  await page.goto('file://' + path.join(__dirname, 'kampo_herbs.html'));
  await page.pdf({
    path: path.join(__dirname, 'kampo_herbs.pdf'),
    format: 'A4',
    printBackground: true,
    preferCSSPageSize: true,
  });
  // 文字のはみ出しチェック
  const over = await page.$$eval('.txt', els =>
    els.filter(e => e.scrollHeight > e.clientHeight + 1).map(e => e.querySelector('h2').textContent));
  console.log('overflow:', over);
  if (process.argv[2]) {
    const pages = await page.$$('.page');
    for (const i of process.argv[2].split(',').map(Number)) {
      await pages[i].screenshot({ path: path.join(process.argv[3] || '.', `page${i}.png`) });
    }
  }
  await browser.close();
})();
