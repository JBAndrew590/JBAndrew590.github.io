// Isometric process diagram. All geometry uses the same 2:1 projection.
(() => {
  const svg = document.querySelector('#stack')
  const NS = 'http://www.w3.org/2000/svg'
  function el(parent,tag,attrs){
    const node=document.createElementNS(NS,tag)
    for (const [k,v] of Object.entries(attrs)) node.setAttribute(k,v)
    parent.append(node)
    return node
  }
  const path=(p,d,attrs)=>el(p,'path',{d,...attrs})
  const dot=(p,cx,cy,r,fill,attrs={})=>el(p,'circle',{cx,cy,r,fill,...attrs})
  let seed=590
  const rand=()=> (seed=seed*16807%2147483647)/2147483647
  const floor=el(svg,'g',{mask:'url(#fade)'})
  for(let i=-19;i<20;i++){
    for(const s of [1,-1]) {
      path(floor,'M-150 '+(350+i*33-230*s)+'l960 '+480*s,{stroke:'#488cff','stroke-opacity':'.152','stroke-width':'.85'})
    }
    for(let j=-16;j<16;j++) {
      dot(floor,310+(i-j)*33,350+(i+j)*16.5,1.15,'#72b6ff',{opacity:.23+rand()*.3})
    }
  }
  // Circuit lines fan out from each side of the ingestion layer.
  for (const side of [-1,1]) {
    const circuit=el(floor,'g',{transform:'translate(310 355) scale('+side+' 1)'})
    for(const dir of [-1,1]){
      const bus=el(circuit,'g',{transform:'scale(1 '+dir+')'})
      for (let i=-5;i<=6;i++){
        let a=174+8*i,b=90+17*i,c=44+rand()*85
        let d='M'+(55+8*i)+' '+(30+17*i)+' L'+a+' '+b+'h'+c+'l130 65'
        path(bus,d,{stroke:'#1d59ed','stroke-width':i%3===0?2:1,fill:'none',opacity:i%3===0?.76:.36})
        if(i%3===0) {
          path(bus,d,{stroke:'#79ebff','stroke-width':1.7,fill:'none','stroke-dasharray':'15 380',class:'pulse','style':'animation-delay:'+(-rand()*3)+'s'})
          dot(bus,a+c,b,6,'#2479ff',{opacity:'.38',filter:'url(#blur)'})
          dot(bus,a+c,b,2.4,'#99edff')
        }
      }
    }
  }
  const stack=el(svg,'g',{transform:'translate(310 0)'})
  const iso=(x,y)=>[x-y,(x+y)*.50]
  const diamond='M-9 -91 Q0 -95 9 -91 L178 -6 Q190 0 178 6 L9 91 Q0 96 -9 91 L-178 6 Q-190 0 -178 -6Z'
  const edge='M-184 0 Q-184 3 -178 6 L-9 91 Q0 96 9 91 L178 6 Q184 3 184 0'
  for(const y of [358,259,160]) {
    const g=el(stack,'g',{transform:'translate(0 '+y+')'})
    const top=y===160
    path(g,diamond,{transform:'translate(0 28)',fill:'#024bff',filter:'url(#soft)',opacity:'.9'})
    path(g,edge+'v24 Q184 27 178 30 L9 115 Q0 120 -9 115 L-178 30 Q-184 27 -184 24Z',{fill:'url(#side)',stroke:'#326cff','stroke-width':1.2})
    for(let i=-1;i<=1;i+=2){
      for(let x=9;x<178;x+=3.2){
        let h=94-x/2
        path(g,'M'+x*i+' '+(h+1)+'v21',{stroke:'#8bcfff',opacity:.06+rand()*.19,'stroke-width':.8})
      }
      for(let j=0;j<3;j++)dot(g,i*(149+7*j),31-3.5*j,1.6,'#c2ffff')
    }
    path(g,edge,{transform:'translate(0 21)',stroke:'#73eaff','stroke-width':1.3,fill:'none',opacity:.78})
    path(g,edge,{transform:'translate(0 23)',stroke:'#2b5bff','stroke-width':4,filter:'url(#blur)',fill:'none'})
    path(g,diamond,{fill:top?'url(#glass)':'url(#inner)',stroke:'#629aff','stroke-width':1.5})
    path(g,diamond,{transform:'scale(.93)',stroke:'#a1e5ff',opacity:.6,'stroke-width':.8,fill:'none'})
    for(let i=-8;i<=8;i++){
      const a=i*10
      for(const s of [1,-1]){
        const [x1,y1]=iso(a,-82), [x2,y2]=iso(a,82)
        path(g,'M'+x1*s+' '+y1+' L'+x2*s+' '+y2,{stroke:'#8dc4ff','stroke-width':.55,opacity:.26})
      }
      for(let j=-8;j<=8;j++) {
        if(rand()<.65){
          const [x,z]=iso(a,j*10)
          dot(g,x,z,rand()<.08?1.6:.78,'#b5f6ff',{opacity:top?.58:.75})
        }
      }
    }
    path(g,edge,{stroke:'#bcf5ff',fill:'none','stroke-width':1.65})
    path(g,edge,{stroke:'#4acdff',fill:'none','stroke-width':4,filter:'url(#blur)'})
    if (!top) {
      for(let k=0;k<54;k++) {
        const x=rand()*310-155,z=79-Math.abs(x)*.5-rand()*9
        path(g,'M'+x+' '+z+'v-81',{stroke:'url(#vertical)',opacity:.16+rand()*.6,'stroke-width':rand()*1.75})
        dot(g,x,z-rand()*64,rand()*1.5,'#88faff')
      }
    } else {
      // Raised central data store and illuminated internal traces.
      path(g,diamond,{transform:'scale(.58)',fill:'#0e42d0','fill-opacity':.63,stroke:'#86d4ff','stroke-width':1.9})
      path(g,diamond,{transform:'scale(.47)',fill:'#1545d2',stroke:'#557bff','stroke-width':1.4})
      const cyl = el(g,'g',{transform:'translate(0 -3)'})
      for (const dy of [15,0,-15]) {
        const disc=el(cyl,'g',{transform:'translate(0 '+dy+')'})
        path(disc,'M-36 0V10A36 15 0 0 0 36 10V0Z',{fill:'url(#drum)',stroke:'#beeeff','stroke-width':1.5})
        el(disc,'ellipse',{cx:0,cy:0,rx:36,ry:15,fill:dy===-15?'#caefff':'#1358ed',stroke:'#e9fcff','stroke-width':1.65})
        dot(disc,19,17,1.4,'#fff')
      }
    }
  }
  for(const [i,name,x,y,tx,ty] of [['03','Reports',456,134,522,77],['02','Ledger',166,235,18,292],['01','Deliveries',455,381,515,424]]){
    const g=el(svg,'g',{class:'layerLabel'})
    const side=tx>x?1:-1
    path(g,'M'+x+' '+y+'L'+(side===-1?tx+95:tx-side*20)+' '+ty+'H'+(side===-1?tx+80:tx-side*4),{fill:'none',stroke:'#85bcff',opacity:.84,'stroke-width':1.2})
    dot(g,x,y,8,'#60c2ff',{opacity:.22})
    dot(g,x,y,3,'#dcfaff')
    const text=el(g,'text',{x:tx,y:ty+4,fill:'#d9eaff','font-family':'Mono, monospace','font-size':'13'})
    text.textContent=name.toUpperCase()
    el(g,'text',{x:tx,y:ty-13,fill:'#6ea5ff','font-family':'Mono, monospace','font-size':'11'}).textContent='/ '+i
  }
})()

// Static, deterministic light paths behind the illustrated order receipt.
;(() => {
  const waves=document.getElementById('waves')
  const ns='http://www.w3.org/2000/svg'
  function trace(d,color,width,opacity){
    const path=document.createElementNS(ns,'path')
    path.setAttribute('d',d)
    path.setAttribute('stroke','url(#'+color+')')
    path.setAttribute('stroke-width',width)
    path.setAttribute('opacity',opacity)
    waves.append(path)
  }
  for(let i=0;i<=80;i++){
    const t=i/80
    const opacity=.16+.47*Math.pow(1-t,5)
    const d='M0 '+(400-100*t)+' C260 '+(422+190*t)+' 309 '+(645-228*t)+' 556 '+(355+12*t)+' S852 '+(135+195*t)+' 1000 '+(198-120*t)
    trace(d,'tide',i===0?1.8:.7,opacity)
    if(i===0||i===12||i===26)trace(d,'tide',7,.065)
  }
  for(let i=0;i<=59;i++){
    const t=i/59
    trace('M20 '+(617+65*t)+' C220 '+(622-105*t)+' 307 '+(245-110*t)+' 566 '+(379+74*t)+' S870 '+(310-132*t)+' 1010 '+(187-31*t),'undertow',.82,.14+.21*t)
  }
})()
