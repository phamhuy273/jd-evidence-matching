import {useEffect,useRef,useState} from "react";
import {audioRoom} from "./nativeAudio.js";
import {Evi3DStage} from "../shared/Evi3DStage.jsx";
import {EviThinking} from "../shared/EviThinking.jsx";
import {EvidenceViewer} from "../shared/EvidenceViewer.jsx";
import {getStudentSource} from "../../api/evi.js";
import "./mockInterview.css";

const stages={warm:"Khởi động",deep:"Phân tích mã nguồn",gap:"Câu hỏi tình huống",wrap:"Kết thúc"};
const labels={idle:"Xin chào, mình là Evi",preparing:"Đang kết nối…",speaking:"Evi đang nói",
  listening:"Evi đang nghe",answering:"Bạn đang nói",thinking:"Evi đang suy nghĩ…",
  researching:"Evi đang tra cứu mã nguồn…",paused:"Đã tạm dừng",ending:"Đang tổng kết…"};

const icons={
  mic:"M9 5a3 3 0 0 1 6 0v6a3 3 0 0 1-6 0z M5 10v1a7 7 0 0 0 14 0v-1 M12 18v4 M9 22h6",
  off:"M3 3l18 18 M9 5a3 3 0 0 1 6 0v6 M9 9v2a3 3 0 0 0 4 2.8 M5 10v1a7 7 0 0 0 11.8 5 M19 10v1l-.3 2 M12 18v4 M9 22h6",
  code:"M7 7l-5 5 5 5 M17 7l5 5-5 5 M14 4l-4 16",
  pause:"M6 5h4v14H6z M14 5h4v14h-4z",
  end:"M3 16h18 M4 16v-4c0-6 16-6 16 0v4 M9 16v-4h6v4"
};
function joinCaption(existing, chunk) {
  if (!existing) return chunk || "";
  if (!chunk) return existing;
  const prev = existing[existing.length - 1];
  const nxt = chunk[0];
  if (/\s/.test(prev) || /\s/.test(nxt)) return existing + chunk;
  const needSpace =
    (/[?!,;…]/.test(prev) && !/[.,?!:;…)\]'\"”’]/.test(nxt)) ||
    (prev === "." && /^\p{Lu}/u.test(nxt)) ||
    (prev === ":" && /^\p{L}/u.test(nxt)) ||
    (/[)\]"”’]/.test(prev) && /^[\p{L}\p{N}(]/u.test(nxt));
  return needSpace ? `${existing} ${chunk}` : existing + chunk;
}

function collectSessionRefs(session, card) {
  const ordered = [
    ...(card?.sourceKeys || []),
    ...(card?.practiceKeys || []),
    ...(session?.cards || []).flatMap(c => [...(c?.sourceKeys || []), ...(c?.practiceKeys || [])]),
  ];
  return Array.from(new Set(ordered.filter(Boolean)));
}

function VoiceIcon({name}){
  return <svg viewBox="0 0 24 24" width="22" height="22" fill="none" stroke="currentColor"
    strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><path d={icons[name]}/></svg>;
}

export function NativeInterview({url,session,card,voice,busy,offline,clock,error,onStart,onFinish,onManual}){
  const room=useRef(null);
  const epoch=useRef(0);
  const latest=useRef(onFinish);
  latest.current=onFinish;
  const [state,setState]=useState("idle");
  const [level,setLevel]=useState(0);
  const [phase,setPhase]=useState("warm");
  const [lines,setLines]=useState([]);
  const [accepted,setAccepted]=useState(false);
  const [push,setPush]=useState(false);
  const [muted,setMuted]=useState(false);
  const [problem,setProblem]=useState("");
  const [notice,setNotice]=useState("");
  const [activeRefs,setActiveRefs]=useState(()=>Array.from(new Set((card?.sourceKeys||[]).filter(Boolean))));
  const [allRefs,setAllRefs]=useState(()=>collectSessionRefs(session,card));
  const [source,setSource]=useState(false);
  useEffect(()=>{
    const next=collectSessionRefs(session,card);
    if(next.length) setAllRefs(prev=>Array.from(new Set([...prev,...next])));
  },[session,card]);
  const [ready,setReady]=useState(false);
  const stopped=["idle","paused"].includes(state);
  const locked=busy || offline || state==="ending";
  function stop(){
    setNotice("");
    epoch.current++;
    const active=room.current;
    room.current=null;
    active?.close();
    setReady(false);
    setLevel(0);
    setState("paused");
  }
  useEffect(()=>{
    function hide(){ if(document.hidden) stop(); }
    document.addEventListener("visibilitychange",hide);
    window.addEventListener("pagehide",stop);
    return ()=>{
      document.removeEventListener("visibilitychange",hide);
      window.removeEventListener("pagehide",stop);
      epoch.current++;
      room.current?.close();
    };
  },[]);
  useEffect(()=>{if(offline || error) stop();},[offline,error]);
  async function begin(){
    const id=++epoch.current;
    setProblem(""); setMuted(false); setState("preparing");
    try {
      const ok=voice.micConsented || await voice.grantConsent();
      if(id!==epoch.current) return;
      if(!ok) return stop();
      const active=audioRoom({url,session,card,
        fail:message=>{if(id===epoch.current){stop();setProblem(message);}},
        event:msg=>{
          if(id!==epoch.current) return;
          switch(msg.type){
            case "ready":
              onStart(msg.elapsedMs);
              setReady(true);
              setPhase(msg.value);
              if(msg.allRefs?.length) setAllRefs(prev=>Array.from(new Set([...msg.allRefs,...prev])));
              if(msg.refs?.length){
                setActiveRefs(msg.refs);
                setAllRefs(prev=>Array.from(new Set([...msg.refs,...prev])));
              }
              setState("listening");
              break;
            case "phase":
              setPhase(msg.value);
              if(msg.refs?.length){
                setActiveRefs(msg.refs);
                setAllRefs(prev=>Array.from(new Set([...msg.refs,...prev])));
              }
              break;
            case "level":setLevel(msg.value);break;
            case "caption":setLines(prev=>{
              const last=prev.at(-1);
              return last?.role===msg.role && !last.done
                ? [...prev.slice(0,-1),{...last,text:joinCaption(last.text,msg.text)}]
                : [...prev.slice(-1),{role:msg.role,text:msg.text,done:false}];
            });break;
            case "turn":setLines(prev=>prev.length?prev.map((l,i)=>i===prev.length-1?{...l,done:true}:l):prev);break;
            case "tool":
              if(msg.refs?.length){
                setActiveRefs(msg.refs);
                setAllRefs(prev=>Array.from(new Set([...msg.refs,...prev])));
              }
              if(!msg.background) setState("researching");
              break;
            case "captionOnly":setNotice("Lượt này Evi hiển thị bằng chữ. Bạn có thể trả lời bằng giọng nói.");break;
            case "speechLimit":

              setNotice("Đã gửi câu trả lời sau 60 giây. Đang chờ Evi phản hồi.");
              break;
            case "replyTimeout":
              setState("listening");
              setNotice("Evi phản hồi chậm. Bạn có thể nói tiếp hoặc chọn Nhập chữ.");
              break;
            case "answering":setNotice("");setState("answering");break;
            case "reconnect":setReady(false);setState("preparing");break;
            case "finished":stop();setState("ending");latest.current();break;
            case "speaking":setNotice("");setState("speaking");break;
            case "listening":case "thinking":setState(msg.type);break;
          }
        }});
      room.current=active;
      active.push(push);
      await active.start();
    } catch(e){stop();setProblem(e.message);}
  }
  const ending=state==="ending";
  const viewerKeys=Array.from(new Set([...activeRefs,...allRefs].filter(Boolean)));
  const focusRef=activeRefs[0]||viewerKeys[0]||null;
  const micLabel=push?"Giữ để nói":muted?"Bật micro":"Tắt micro";
  const holdEvents=push?{
    onPointerDown:e=>{e.currentTarget.setPointerCapture(e.pointerId);room.current?.hold(true);},
    onLostPointerCapture:()=>room.current?.hold(false),
    onKeyDown:e=>{if([" ","Enter"].includes(e.key)&&!e.repeat)room.current?.hold(true);},
    onKeyUp:e=>{if([" ","Enter"].includes(e.key))room.current?.hold(false);},
    onBlur:()=>room.current?.hold(false)
  }:{onClick:()=>{room.current?.mute(!muted);setMuted(!muted);setNotice("");}};
  return <section className="mock-room native-room" aria-label="Phỏng vấn trực tiếp cùng Evi">
    <header><strong>Evi <span>{stages[phase]}</span></strong><time>{clock}</time>
      <button disabled={locked} onClick={()=>{stop();onManual();}}>Nhập chữ</button></header>
    <main>
      <div className="room-evi">
        <div className="mock-stage" data-state={state}><Evi3DStage size={330} state={state==="answering"?"listening":state} audioLevel={level}/></div>
        <div className="mock-status" role="status">{muted && ready && !ending?"Micro đang tắt":labels[state]}</div>
        {["thinking","researching"].includes(state) && <EviThinking/>}
        {state==="preparing" && <EviThinking note="Đang mở micro và kết nối với Evi, tối đa 30 giây."/>}
        {ending && <EviThinking note="Bản tổng kết sẽ tự mở khi hoàn tất."/>}
        {!stopped && !ending && <>
          {!["thinking","researching","preparing"].includes(state) && <div className="mock-meter" aria-hidden="true">{Array.from({length:19},(_,i)=>
            <i key={i} style={{height:4+(muted?0:level)*(36-Math.abs(i-9)*3)*(i%2 ? .65 : 1)}}/>)}</div>}
          <div className="native-dock" role="group" aria-label="Điều khiển phỏng vấn">
            <button type="button" aria-expanded={source} onClick={()=>setSource(!source)}>
              <VoiceIcon name="code"/>{source?"Ẩn mã":"Mã nguồn"}
            </button>
            <button className="native-mic" disabled={!ready||locked} data-muted={muted}
              data-active={state==="answering"&&!muted} {...holdEvents}>
              <span><VoiceIcon name={muted?"off":"mic"}/></span>{micLabel}
            </button>
            <button disabled={locked} onClick={stop}><VoiceIcon name="pause"/>Tạm dừng</button>
          </div>
          <div className="native-mode" role="group" aria-label="Chế độ micro">
            {["Nói liên tục","Nhấn giữ để nói"].map((name,i)=>
              <button key={name} disabled={!ready||locked||muted} aria-pressed={push===Boolean(i)}
                onClick={()=>{if(push!==Boolean(i)){setNotice("");room.current?.push(Boolean(i));setPush(Boolean(i));}}}>{name}</button>)}
          </div>
        </>}
      </div>
      <div className="room-side">
      {stopped ? <div className="mock-consent">
        <h2>Phỏng vấn trực tiếp</h2>
        <p>Micro tự mở khi bắt đầu. Chạm vào biểu tượng micro để tắt hoặc bật lại bất cứ lúc nào.</p>
        <label><input type="checkbox" checked={accepted} onChange={e=>setAccepted(e.target.checked)}/>
          Tôi đồng ý truyền âm thanh, thông tin JD và trích đoạn mã nguồn tới Gemini. Hệ thống lưu bản chép lời hai chiều và nội dung cần ôn để tổng kết, cá nhân hóa buổi sau. Ứng dụng không lưu âm thanh gốc.</label>
        <button className="primary" disabled={!accepted||locked} onClick={begin}>{state==="paused"?"Tiếp tục phỏng vấn":"Bắt đầu phỏng vấn"}</button>
      </div> : ending ? <p className="native-ending">Evi đang tổng hợp câu trả lời của bạn.</p> : <>
        <div className="native-lines">{lines.length
          ? lines.map((l,i)=><p className="mock-transcript" data-role={l.role} key={i}><strong>{l.role==="student"?"Bạn":"Evi"}</strong>{l.text}</p>)
          : <p className="native-empty">Lời thoại của bạn và Evi sẽ hiện ở đây.</p>}</div>
        {notice && <p className="room-notice" role="status">{notice}</p>}
      </>}
      {!ending && source && <EvidenceViewer sessionId={session.sessionId} sourceKeys={viewerKeys} preferredSourceKey={focusRef} fetchSource={getStudentSource} emptyText="Phiên này chưa có đoạn mã nguồn nào được lập chỉ mục để hiển thị."/>}
      </div>
      {(problem||error||voice.voiceError||offline) && <p role="alert">{offline?"Mất kết nối mạng":problem||error||voice.voiceError}</p>}
    </main>
    {!ending && <footer>
      {voice.micConsented && <button disabled={locked} onClick={()=>{stop();setAccepted(false);voice.revokeConsent();}}>Thu hồi quyền micro</button>}
      <button disabled={locked} onClick={()=>{setState("ending");if(room.current)room.current.finish();else onFinish();}}><VoiceIcon name="end"/>Kết thúc và xem tổng kết</button>
    </footer>}
  </section>;
}
