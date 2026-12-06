const test=require('node:test'),assert=require('node:assert/strict'),fs=require('node:fs'),vm=require('node:vm');const html=fs.readFileSync('index.html','utf8'),catalogs=JSON.parse(html.match(/<script id="locale-catalogs" type="application\/json">([\s\S]*?)<\/script>/)[1]);
test('fixed 1200 by 630 social image is declared',()=>{assert.match(html,/og:image" content="https:\/\/chameleonjp-lab.github.io\/koroshine\/assets\/social-preview.png/);assert.match(html,/twitter:card" content="summary_large_image/);const b=fs.readFileSync('assets/social-preview.png');assert.equal(b.readUInt32BE(16),1200);assert.equal(b.readUInt32BE(20),630)});
const source=html.match(/  function share\(kind\)\{[\s\S]*?\n  \}/)[0];
const prepare=html.match(/  function prepareShareImage\(\)\{[\s\S]*?\n  \}/)[0];
for(const [lang,c] of Object.entries(catalogs))test(lang+': home and finalized result preserve official tags',()=>{
  let home;
  const details={querySelector:()=>({})}, link={};
  const texts={resultTitle:'RESULT',resultReason:'END',resultFloor:'40',resultScore:'12345',resultComment:'Note'};
  const x=vm.createContext({Math,URLSearchParams,game:{score:12345,floor:40},MAX_FLOOR:40,PUBLIC_URL:'https://chameleonjp-lab.github.io/koroshine/',
    window:{KoroI18n:{language:lang},openGameShareX:t=>home=t},t:(k,p={})=>c[k].replace(/\{(\w+)\}/g,(_,n)=>p[n]),
    $:id=>({textContent:texts[id]}),resultImageGeneration:0,resultImageLabels:{en:['save','open','attach','preparing','failure']},
    clearShareImage(){},shareImageActions:details,shareImageStatus:{},shareImageSave:{},shareImageLink:link,
    document:{fonts:{status:'loading',ready:{then(){}}}}});
  vm.runInContext(source+'\n'+prepare,x);x.share('home');x.prepareShareImage();
  const result=new URL(link.href).searchParams.get('text');
  for(const text of [home,result]) {
    assert.equal(text.split('#コロシャイン').length-1,1);assert.equal(text.split('#ゲーム制作').length-1,1);
    assert.equal(text.split(x.PUBLIC_URL).length-1,1);
    assert.ok([...text.replace(x.PUBLIC_URL,'x'.repeat(23))].reduce((n,c)=>n+(c.codePointAt(0)<=4351?1:2),0)<=280);
  }
  assert.ok(result.includes('12345'));assert.ok(result.includes(c.reachedFloor+': 40'));assert.ok(result.includes('END'));
});
test('social title description and canonical URL match the current game',()=>{assert.match(html,/<meta property="og:title" content="コロシャイン"/);assert.match(html,/<meta property="og:url" content="https:\/\/chameleonjp-lab.github.io\/koroshine\/"/);assert.match(html,/<meta property="og:description" content="[^\"]+"/);});
test('hidden retry actions cannot be forced visible by generic button flex styling',()=>assert.match(html,/#pendingRetryHome\[hidden\],#submissionRetryBtn\[hidden\]\{display:none\}/));

test('GitHub Pages is the only canonical and runtime share destination',()=>{const home="https://chameleonjp-lab.github.io/koroshine/";const tag=(k,v)=>html.match(new RegExp('<(?:meta|link)[^>]+(?:property|name|rel)="'+k+'"[^>]+(?:content|href)="([^\"]+)"','g'))?.join('');for(const k of ['canonical','og:url']){const found=tag(k);assert.ok(found?.includes(home),k);assert.equal(found.split(home).length,2,k)};for(const k of ['og:image','twitter:image']){const found=tag(k);assert.ok(found?.includes(home+"assets/social-preview.png"),k);assert.equal(found.split(home).length,2,k)};assert.match(html,new RegExp('\\bPUBLIC_URL\\s*=\\s*[\'\"]'+home));assert.ok(!html.includes("https://chameleonjp.codeberg.page/koroshine/"));});
