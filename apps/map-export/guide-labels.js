// Ground coordinates always use the plate transform. Type stays in screen pixels.
const anchors = __SCREEN_LABELS__;
const caption = document.createElement("p");
caption.id = "profile-caption";
const scaleNote = document.createElement("strong");
caption.append(scaleNote, " ", guide.profile_note);
id("plot").after(caption);
scrub.setAttribute("aria-describedby", "profile-caption help");

function describeScale() {
  const vertical = yGraph({elevation_m:0}) - yGraph({elevation_m:1000});
  const horizontal = xGraph({distance_m:1000}) - xGraph({distance_m:0});
  const factor = Number((vertical / horizontal).toFixed(1));
  const message = factor === 1 ? "Height and distance use nearly the same scale." :
    factor > 1 ? `Vertical exaggeration ${factor}× makes slopes look steeper.` :
    `Vertical compression to ${factor}× makes slopes look gentler.`;
  if (scaleNote.textContent !== message) scaleNote.textContent = message;
}

const namesLayer = document.createElement("div");
namesLayer.id="map-labels";
namesLayer.setAttribute("aria-hidden","true");
map.insertBefore(namesLayer,marker);
const measurement = document.createElement("canvas").getContext("2d");
const keyPanel = map.querySelector("details");
keyPanel.addEventListener("toggle",labelMap);
id("help").textContent = "Select the trail or drag the profile. With the profile focused, use ← and → to move 20 m. On the map use + and − to zoom, arrows to pan and 0 to reset. ";
const reference = document.createElement("a");
reference.href = "full.png";
reference.textContent = "Full map";
id("help").append(reference);
const summary = document.createElement("span");
summary.style.width="100%";
summary.textContent="Zoom in for contours and minor roads. Numbers take priority at stops.";
keyPanel.querySelector(".legend").append(summary);

function labelMap(){
  const compact = scale < .065;
  const src = compact ? "locator.png" : "context.png";
  if (image.getAttribute("src")!==src) image.src=src;
  const W=map.clientWidth,H=map.clientHeight;
  const bounds=map.getBoundingClientRect();
  const ruler = map.querySelector(".scale");
  const nearRuler = stops.map(px).filter(([x])=>x >= 0 && x < ruler.offsetWidth+36);
  const pad = ruler.offsetHeight + 36;
  const moveUp = view==="route" && nearRuler.some(([,y])=>y>H-pad) &&
    nearRuler.every(([,y])=>y>pad);
  ruler.style.bottom = moveUp ? "auto" : "12px";
  ruler.style.top = moveUp ? "12px" : "auto";
  const taken = [ruler,keyPanel].map(el=>{
    const r=el.getBoundingClientRect();
    return [r.left-bounds.left-6,r.top-bounds.top-6,r.right-bounds.left+6,r.bottom-bounds.top+6];
  });
  const fragment = document.createDocumentFragment();
  const route=profile.map(px);
  const font=' "Avenir Next",system-ui,sans-serif';
  const stopFont="700 "+(W<500?13:15)+"px"+font;
  const diameter=Math.max(22,Math.round(180*scale));
  marker.style.width=marker.style.height=(stops.includes(pos)?diameter+10:16)+"px";
  marker.style.margin=(stops.includes(pos)?-(diameter+10)/2:-8)+"px";
  function draw(x,y,role,text,face,angle=0,size=0){
    const el=document.createElement("span");
    el.className=role;
    el.textContent=text;
    Object.assign(el.style,{left:x+"px",top:y+"px",font:face,
      transform:"translate(-50%,-50%) rotate("+angle+"deg)"});
    if(size) el.style.height=el.style.width=size+"px";
    fragment.append(el);
  }
  function available(x,y,dx,dy){
    return x-dx>4 && x+dx<W-4 && y-dy>4 && y+dy<H-4 &&
      !taken.some(([a,b,c,d])=>x+dx>a&&x-dx<c&&y+dy>b&&y-dy<d);
  }
  function reserve(x,y,dx,dy){
    taken.push([x-dx,y-dy,x+dx,y+dy]);
  }
  function label(x,y,name,role,face,gap,angle=0){
    measurement.font=face;
    const t=angle*Math.PI/180;
    const width=measurement.measureText(name).width/2+3;
    const height=Number.parseFloat(face.match(/[\d.]+(?=px)/)[0])*.65+2;
    const dx=Math.abs(width*Math.cos(t))+Math.abs(height*Math.sin(t));
    const dy=Math.abs(width*Math.sin(t))+Math.abs(height*Math.cos(t));
    const u=gap+dx,v=gap+dy;
    const candidates=gap?[[u,0],[-u,0],[0,v],[0,-v],[u,v*.46],[-u,v*.46],[u,-v*.46],[-u,-v*.46],[u,v],[-u,v],[u,-v],[-u,-v]]:[[0,0]];
    for(const [a,b] of candidates){
      const X=x+a,Y=y+b;
      if(!available(X,Y,dx,dy)) continue;
      if(route.some(([cx,cy])=>Math.abs(cx-X)<dx+4 && Math.abs(cy-Y)<dy+4)) continue;
      draw(X,Y,role,name,face,angle);
      reserve(X,Y,dx+2,dy+2);
      return true;
    }
    return false;
  }
  const visible=[];
  stops.forEach((p,i)=>{
    const [x,y]=px(p);
    if(!available(x,y,diameter/2,diameter/2))return;
    draw(x,y,"stop-symbol",i+1,"bold "+Math.max(13,diameter*.56)+"px"+font,0,diameter);
    reserve(x,y,diameter/2+5,diameter/2+5);
    visible.push([x,y,p]);
  });
  for(const [x,y,p] of visible){
    label(x,y,p.name,"stop-label",stopFont,diameter/2+8);
  }
  for(const {u,v,role,text,angle} of anchors){
    const x=left+u*w*scale/4800, y=topPx+v*h*scale/3000;
    if(!available(x,y,6,6))continue;
    if(role==="lake" && scale>.05){
      label(x,y,text,role,"italic 17px Georgia",0,angle);
    } else if(!compact && (role==="villages" || role==="summits")){
      const peak=role==="summits";
      if(label(x,y,text,role,"600 13px"+font,10)){
        draw(x,y,"place-mark",peak?"▲":"◉","bold 13px"+font);
        reserve(x,y,7,7);
      }
    } else if((role==="contours" && scale>=.17) ||
              (["streams","roads"].includes(role) && scale>=.115)){
      label(x,y,text,role,role==="streams"?"italic 14px Georgia":"600 12px"+font,0,angle);
    }
  }
  namesLayer.replaceChildren(fragment);
}
