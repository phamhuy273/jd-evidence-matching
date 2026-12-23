import { api } from "../../api/matching.js";
import workletUrl from "../shared/audioWorklet.js?url";
import {speechGate} from "./speechGate.js";

export function audioRoom({ url, session, card, event, fail }) {
  const ctx = new AudioContext();
  const meter = ctx.createAnalyser();
  meter.fftSize = 512;
  meter.connect(ctx.destination);
  const samples = new Float32Array(meter.fftSize);
  const playing = new Set();
  const gate=speechGate();
  let stream, node, socket, next=0, ready=false, stopped=false, finishing=false;
  let talking=false, muted=false, push=false, held=false, streaming=false;
  let timer, meterTimer, finishTimer;
  let speechTimer, replyTimer, waitForReply=false;
  function resetTurnTimers() {
    waitForReply=false;
    clearTimeout(speechTimer);
    clearTimeout(replyTimer);
    speechTimer=replyTimer=undefined;
  }
  const rms = a => Math.sqrt(a.reduce((s,x)=>s+x*x,0)/a.length);

  let localReply, localTimeout, finishAfterSpeech;
  function stopLocal() {
    if (!localReply) return;
    localReply=null;
    clearTimeout(localTimeout);
    window.speechSynthesis.cancel();
  }
  function speakCheckedCaption(msg) {
    const synth=window.speechSynthesis;
    if(!msg.text || !synth || !window.SpeechSynthesisUtterance || synth.speaking || synth.pending) return false;
    const lang=msg.lang?.startsWith("en")?"en":"vi";
    const voice=synth.getVoices().find(v=>v.localService && v.lang.toLowerCase().split("-")[0]===lang);
    if(!voice) return false;
    const utterance=new SpeechSynthesisUtterance(msg.text);
    utterance.voice=voice;
    utterance.lang=voice.lang;
    localReply=utterance;
    const done=()=>{
      if(localReply!==utterance) return;
      localReply=null;
      clearTimeout(localTimeout);
      if (finishAfterSpeech) {
        const finish=finishAfterSpeech;
        finishAfterSpeech=undefined;
        finish();
      } else if(!stopped && !finishing) event({type:"listening"});
    };
    utterance.onend=done;
    utterance.onerror=()=>{done();if(!stopped) event(msg);};
    localTimeout=setTimeout(()=>{done();synth.cancel();},12000);
    event({type:"speaking"});
    try { synth.speak(utterance); return true; }
    catch { done(); return false; }
  }
  function clear() {
    stopLocal();
    for (const src of playing) { src.onended=null; src.stop(); src.disconnect(); }
    playing.clear();
    next=0;
    event({type:"level",value:0});
  }
  function release() {
    stream?.getTracks().forEach(track=>track.stop());
    if (node) { node.port.onmessage=null; node.disconnect(); }
  }
  function close() {
    resetTurnTimers();
    stopped=true;
    clearTimeout(timer);
    clearTimeout(finishTimer);
    clearInterval(meterTimer);
    release();
    clear();
    if (socket && socket.readyState<2) socket.close();
    if (ctx.state!=="closed") ctx.close().catch(()=>{});
  }
  function abort(text) {
    if (stopped) return;
    close();
    fail(text);
  }
  function play(buffer) {
    if (!buffer.byteLength) return;
    talking=false;
    resetTurnTimers();
    const pcm=new Int16Array(buffer);
    const clip=ctx.createBuffer(1,pcm.length,24000);
    clip.copyToChannel(Float32Array.from(pcm,x=>x/32768),0);
    const src=ctx.createBufferSource();
    src.buffer=clip;
    src.connect(meter);
    if (!playing.size) {
      gate.reset();
      event({type:"speaking"});
    }
    playing.add(src);
    next=Math.max(next,ctx.currentTime+.025);
    src.start(next);
    next+=clip.duration;
    src.onended=()=>{
      playing.delete(src);
      src.disconnect();
      if(!playing.size && !talking) event({type:"listening"});
    };
  }
  function speechStart() {
    if (muted || finishing || talking || (push && !held)) return;
    resetTurnTimers();
    clear();
    talking=true;
    event({type:"answering"});
    speechTimer=setTimeout(()=>{
      held=false;
      pauseAudio();
      waitForReply=true;
      event({type:"speechLimit"});
    },60000);
  }
  function speechEnd() {
    gate.reset();
    if (!talking || finishing) return;
    talking=false;
    clearTimeout(speechTimer);
    event({type:"thinking"});
    replyTimer=setTimeout(()=>{
      replyTimer=undefined;
      waitForReply=false;
      event({type:"replyTimeout"});
    },26000);
  }
  function pauseAudio() {
    gate.reset();
    if (streaming && socket?.readyState===1 && !finishing) socket.send("pauseAudio");
    streaming=false;
    speechEnd();
  }
  function capture(buffer) {
    if (!ready || stopped || finishing || muted || localReply || socket.readyState!==1) return;
    if (push ? !held : waitForReply) return;
    if (socket.bufferedAmount>64000) return abort("Mạng chậm. Hãy kết nối lại.");
    const level=rms(new Int16Array(buffer))/32768;
    if (!playing.size) {
      event({type:"level",value:Math.min(1,level*6)});
    }
    // Gemini needs the quiet frames after speech, including steady background noise.
    const frames=gate.feed(buffer,level,playing.size>0 && !push);
    if(!frames.length) return;
    if(push && !talking) speechStart();
    for(const frame of frames) socket.send(frame);
    streaming=true;
  }
  async function start() {
    try {
      await ctx.resume();
      if(stopped) return;
      stream=await navigator.mediaDevices.getUserMedia({audio:{echoCancellation:true,noiseSuppression:true,autoGainControl:true,channelCount:1}});
      if(stopped) return release();
      await ctx.audioWorklet.addModule(workletUrl);
      if(stopped) return;
      node=new AudioWorkletNode(ctx,"evi-pcm-capture",{numberOfOutputs:0});
      ctx.createMediaStreamSource(stream).connect(node);
      node.port.onmessage=e=>capture(e.data);
      const {ticket}=await api("student/practice-sessions/"+session.sessionId+"/native-ticket",{version:session.version,cardId:card.id});
      if(stopped) return;
      socket=new WebSocket(url);
      socket.binaryType="arraybuffer";
      timer=setTimeout(()=>abort("Hết thời gian kết nối Evi."),30000);
      socket.onopen=()=>socket.send("auto:"+ticket);
      socket.onclose=()=>{ if(!finishing) abort("Đã ngắt kết nối Evi. Bạn có thể tiếp tục phiên."); };
      socket.onmessage=({data})=>{
        if(stopped) return;
        if(typeof data!=="string") return play(data);
        const msg=JSON.parse(data);
        if(msg.type==="ready") { clearTimeout(timer); ready=true; }
        if(msg.type==="reconnect") {
          resetTurnTimers(); gate.reset(); ready=false; clear(); talking=streaming=held=false;
          clearTimeout(timer);
          timer=setTimeout(()=>abort("Hết thời gian kết nối lại Evi."),30000);
        }
        if(msg.type==="captionOnly") {
          resetTurnTimers(); talking=false; gate.reset();
          if(speakCheckedCaption(msg)) return;
          event({type:"listening"});
        }
        if(msg.type==="speechStart") return speechStart();
        if(msg.type==="speechEnd") return speechEnd();
        if(msg.type==="tool" && !replyTimer) msg.background=true;
        if(msg.type==="interrupt") clear();
        if(msg.type==="error") return abort(msg.reason==="access"?"Phiên không hợp lệ hoặc đang mở ở tab khác.":"Gemini Live đang gián đoạn. Hãy kết nối lại hoặc dùng nhập chữ.");
        if(msg.type==="finished") {
          resetTurnTimers();
          finishing=true; release(); clearTimeout(finishTimer);
          const finish=()=>{if(!stopped){close();event(msg);}};
          if (localReply) finishAfterSpeech=finish;
          else finishTimer=setTimeout(finish,Math.max(0,(next-ctx.currentTime)*1000+80));
          return;
        }
        event(msg);
      };
      meterTimer=setInterval(()=>{
        if(!playing.size) return;
        meter.getFloatTimeDomainData(samples);
        event({type:"level",value:Math.min(1,rms(samples)*6)});
      },55);
    } catch(e) {
      abort(e.name==="NotAllowedError"?"Hãy cấp quyền micro cho trang này.":e.message);
    }
  }
  return { start,close,
    mute(value){ muted=value; waitForReply=false; if(value) pauseAudio(); stream?.getAudioTracks().forEach(t=>t.enabled=!value); },
    push(value){ pauseAudio(); push=value; held=false; waitForReply=false; },
    hold(value){
      if (!push || value===held || !ready || finishing || muted) return;
      if(value) stopLocal();
      held=value;
      if(!value) pauseAudio();
    },
    finish(){
      resetTurnTimers();
      if(!ready || socket.readyState!==1) {close();event({type:"finished"});return;}
      finishing=true; clear(); release(); socket.send("finish");
      finishTimer=setTimeout(()=>abort("Chưa xác nhận lưu hội thoại. Vui lòng thử kết thúc lại."),7000);
    }
  };
}
