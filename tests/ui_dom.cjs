// Tiny DOM harness for the framework-free page; exercises the actual inline script.
const fs = require('fs'), vm = require('vm');
class Element {
  constructor(tag='div') { this.tag=tag; this.children=[]; this.attributes={}; this.dataset={}; this.className=''; this.textContent=''; }
  append(...items) { this.children.push(...items); }
  replaceChildren(...items) { this.children=[...items]; }
  setAttribute(k,v) { this.attributes[k]=v; }
  querySelector(q) { return this.querySelectorAll(q)[0]; }
  querySelectorAll(q) { const match=e=>q[0]==='.' ? e.className.split(' ').includes(q.slice(1)) : e.tag===q; const out=[]; for(const child of this.children){if(match(child))out.push(child);out.push(...child.querySelectorAll(q));}return out; }
}
const nodes={chain:new Element(),overall:new Element(),details:new Element(),summary:new Element(),error:new Element()};
const document={querySelector:s=>nodes[s.slice(1)],createElement:tag=>new Element(tag)};
const html=fs.readFileSync(require('path').join(__dirname,'../ui/index.html'),'utf8');
const script=html.split('<script>')[1].split('</script>')[0].replace('poll();setInterval(poll,2000);','');
const data=JSON.parse(fs.readFileSync(0,'utf8'));
vm.runInNewContext(script+'\nselected="pretrain"; render(globalThis.fixture);', {document,fixture:data,Date,JSON,Math,Number,String,Error,fetch:()=>{},setInterval:()=>{}});
const buttons=nodes.chain.querySelectorAll('button');
const actual=data.stages.stages.map((stage,i)=>({name:stage.name,selected:stage.selected,state:buttons[i].dataset.state,label:buttons[i].attributes['aria-label']}));
const fields=nodes.details.querySelectorAll('dt').map(e=>e.textContent);
const codes=nodes.details.querySelectorAll('code').map(e=>e.textContent);
const circles=data.stages.stages.map((stage,i)=>{const box=nodes.chain.children[i],bar=box.querySelector('progress');return {name:stage.name,text:box.querySelector('.status').textContent,progress:bar&&!bar.hidden?[bar.value,bar.max]:null,eta:box.querySelector('.eta')?.textContent??null}});
const notes=nodes.details.querySelectorAll('p').map(e=>e.textContent);
// The common progress bar under the chain (P7) and the selected stage's glossary block.
const obar=nodes.overall.querySelector('progress'),oline=nodes.overall.querySelector('.overall-line');
const overall={hidden:nodes.overall.hidden??null,bar:obar?[obar.value,obar.max]:null,label:obar?.attributes['aria-label']??null,line:oline?.textContent??null};
const heading=nodes.details.querySelector('h2')?.textContent??null,glossaryBox=nodes.details.querySelector('details'),glossary=glossaryBox?{summary:glossaryBox.querySelector('summary').textContent,text:glossaryBox.querySelector('p').textContent,open:Boolean(glossaryBox.open)}:null;
const titles=buttons.map(b=>b.title??null);
const controls=nodes.details.querySelectorAll('button').map(e=>({text:e.textContent,title:e.title}));
buttons[0].onclick();
const clicked={heading:nodes.details.querySelector('h2').textContent,commands:nodes.details.querySelectorAll('code').map(e=>e.textContent)};
process.stdout.write(JSON.stringify({buttons:buttons.length,selected:actual.filter(s=>s.selected).length,actual,fields,codes,clicked,side:nodes.chain.children.find(c=>c.querySelector('button')?.textContent==='05a')?.className,summary:nodes.summary.textContent,circles,notes,controls,overall,heading,glossary,titles}));
