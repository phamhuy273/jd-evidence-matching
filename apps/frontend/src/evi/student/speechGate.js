// Each worklet frame contains 40 ms. Only gate the onset; Gemini detects the end.
export function speechGate() {
  let pending=[], voiced=0, quiet=0, loud=0, open=false, overlap=false;
  function reset(){
    pending=[];
    voiced=quiet=loud=0;
    open=overlap=false;
  }
  function feed(frame,level,playing){
    if(open) return [frame];
    if(playing && !overlap){reset();overlap=true;}
    if(overlap && loud<5){
      if(level<.09){reset();return [];}
      loud++;
    }
    if(level>=.009){
      voiced++;
      quiet=0;
    }else if(++quiet>=6){
      reset();
      return [];
    }
    pending.push(frame);
    if(voiced<10) return [];
    open=true;
    const frames=pending;
    pending=[];
    return frames;
  }
  return {feed,reset};
}
