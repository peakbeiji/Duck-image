const test = require('node:test');
const assert = require('node:assert/strict');
const {selectImages, collectDrop} = require('../static/js/translation-files.js');
const file = (name, size=100) => ({name, size});
const entry = name => ({name, isFile:true, file:resolve=>resolve(file(name))});
function directory(name, batches) {
  return {name,isDirectory:true,createReader() {
    let i=0;
    return {readEntries:resolve=>resolve(batches[i++] || [])};
  }};
}
test('folder picker includes subfolders and more than ten images without reading blobs', ()=> {
  const input = Array.from({length:25}, (_,i)=>({...file(`img${i}.png`),webkitRelativePath:`商品/子目录/img${i}.png`}));
  const result = selectImages(input);
  assert.equal(result.accepted.length,25);
  assert.equal(result.accepted[2].name,'商品/子目录/img2.png');
  assert.equal(result.accepted[2].file,input[2]);
});
test('skip non-images, oversized, empty, duplicate paths but retain same names in separate folders', ()=> {
  const {accepted,skipped}=selectImages([
    {file:file('a.PNG'),path:'one/a.PNG'}, {file:file('a.PNG'),path:'two/a.PNG'},
    {file:file('a.PNG'),path:'one/a.PNG'},file('notes.txt'),file('big.jpg',16*1024*1024),file('empty.png',0)
  ]);
  assert.equal(accepted.length,2);assert.equal(skipped.length,4);
});
test('dragged folder drains every directory batch and recursively collects nested images', async()=> {
  const root=directory('folder',[
    Array.from({length:100},(_,i)=>entry(`img${i}.png`)),
    [directory('nested',[[entry('other.jpg')]]),entry('last.webp')]
  ]);
  const result=await collectDrop({items:[{kind:'file',webkitGetAsEntry:()=>root}],files:[]});
  assert.equal(result.length,102);
  assert.equal(result[100].path,'folder/nested/other.jpg');
  assert.equal(result[101].path,'folder/last.webp');
});
test('ordinary multi-file drag supports browsers without directory entries', async()=> {
  const a=file('a.png'), b=file('b.webp');
  const result=await collectDrop({items:[{kind:'file',getAsFile:()=>a},{kind:'file',getAsFile:()=>b}],files:[]});
  assert.deepEqual(result,[a,b]);
});
test('failed directory enumeration is surfaced instead of silently translating an incomplete selection', async()=> {
  const root={name:'broken',isDirectory:true,createReader:()=>({readEntries:(resolve,reject)=>reject(new Error('read failed'))})};
  await assert.rejects(collectDrop({items:[{kind:'file',webkitGetAsEntry:()=>root}],files:[]}),/read failed/);
});
