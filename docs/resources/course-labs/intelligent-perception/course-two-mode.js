(function(){
"use strict";
const buttons=Array.from(document.querySelectorAll(".mode-tab"));
const panels=Array.from(document.querySelectorAll(".mode-panel"));
function activate(mode,writeHash){
  buttons.forEach(function(button){
    const active=button.dataset.mode===mode;
    button.classList.toggle("active",active);
    button.setAttribute("aria-selected",active?"true":"false");
  });
  panels.forEach(function(panel){
    const active=panel.id===(mode==="explore"?"mode-explore":"mode-download");
    panel.hidden=!active;
    panel.classList.toggle("active",active);
  });
  if(writeHash)history.replaceState(null,"",mode==="download"?"#download":"#explore");
}
buttons.forEach(function(button){
  button.addEventListener("click",function(){activate(button.dataset.mode,true);});
});
activate(location.hash==="#download"?"download":"explore",false);
const frame=document.getElementById("experiment-frame");
if(frame){
  let observer=null;
  function resizeFrame(){
    try{
      const doc=frame.contentDocument;
      if(!doc||!doc.body)return;
      const banner=doc.getElementById("mvai-dev-banner");
      if(banner)banner.style.display="none";
      const height=Math.max(doc.body.scrollHeight,doc.documentElement.scrollHeight,900);
      frame.style.height=Math.min(height+28,12000)+"px";
      if(!observer&&frame.contentWindow&&frame.contentWindow.ResizeObserver){
        observer=new frame.contentWindow.ResizeObserver(resizeFrame);
        observer.observe(doc.body);
        observer.observe(doc.documentElement);
      }
    }catch(_error){}
  }
  frame.addEventListener("load",resizeFrame);
  try{if(frame.contentDocument&&frame.contentDocument.readyState==="complete")resizeFrame();}catch(_error){}
}
})();