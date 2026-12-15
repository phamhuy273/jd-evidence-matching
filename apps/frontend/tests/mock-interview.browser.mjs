// Run with node and playwright-core installed, Chrome uses a generated audio stream.
import { createServer } from "vite";
import { createRequire } from "node:module";
const { chromium } = createRequire(import.meta.url)("playwright-core");
import { fileURLToPath } from "node:url";
import assert from "node:assert/strict";
const server = await createServer({ configFile:fileURLToPath(new URL("../vite.config.js",import.meta.url)),server:{host:"127.0.0.1",hmr:false},
  optimizeDeps:{include:["react","react-dom/client","react/jsx-dev-runtime","react/jsx-runtime","three"]},
  plugins:[{name:"mount-room",resolveId(id){if(id==="/mount.jsx") return id;},
    load(id){if(id==="/mount.jsx") return 'import React from "react"; import {createRoot} from "react-dom/client"; export {React,createRoot}';}}] });
await server.listen();
let browser;
try {
  browser = await chromium.launch({channel:"chrome",headless:true,args:["--mute-audio"]});
  const page = await browser.newPage({viewport:{width:390,height:844}});
  page.setDefaultTimeout(12000);
  page.on("pageerror", e => console.error(e.stack));
  page.on("console",m=>{if(m.type()==="error") console.log(m.text().slice(0,280));});
  const answers = [], reads = [];
  let n = 1, pending = false;
  await page.route("**/api/v1/**", async route => {
    const url = route.request().url();
    let data = {token:"csrf",ticket:"ticket"};
    if (url.endsWith("/speech")) {
      reads.push(route.request().postDataJSON().cardId);
      const wav = Buffer.alloc(8044);
      wav.write("RIFF"); wav.writeUInt32LE(8036,4); wav.write("WAVEfmt ",8);
      wav.writeUInt32LE(16,16); wav.writeUInt16LE(1,20); wav.writeUInt16LE(1,22);
      wav.writeUInt32LE(8000,24); wav.writeUInt32LE(16000,28); wav.writeUInt16LE(2,32);
      wav.writeUInt16LE(16,34); wav.write("data",36); wav.writeUInt32LE(8000,40);
      return route.fulfill({body:wav,contentType:"audio/wav"});
    }
    if (url.includes("/sources/")) {
      const key = decodeURIComponent(url.split("/sources/").pop());
      data = {
        sourceKey: key,
        filePath: key === "src-3" ? "src/AiEngineClient.java" : "src/EnterpriseController.java",
        lineStart: 10,
        lineEnd: 16,
        origin: "INITIAL_HIT",
        commitSha: "abcdef1234567890",
        snippet: key === "src-3" ? "public Mono<JsonNode> enterpriseRequest() { return null; }" : "public JsonNode evaluate() { return null; }",
      };
    }
    if (url.endsWith("/turns")) {
      answers.push(route.request().postDataJSON());
      pending = true;
    }
    if (url.includes("/practice-sessions/s?")) {
      data = {sessionId:"s",durationMinutes:15,createdAt:new Date(Date.now()-90000).toISOString(),status:"ACTIVE",practiceMode:"MOCK",version:n,
        activeTurn:pending ? {status:"RUNNING"} : null,
        cards:[{id:"q"+n,question:"Câu hỏi "+n,skillName:"Java"}]};
      if (pending) { pending=false; n++; }
    }
    await route.fulfill({json:{data}});
  });
  await page.routeWebSocket("**/evi-live", ws => ws.onMessage(m => {
    if(m==="ticket") ws.send(JSON.stringify({type:"ready"}));
    if(m==="finish") {
      ws.send(JSON.stringify({type:"final",text:"Câu trả lời"}));
      ws.send(JSON.stringify({type:"finished"}));
    }
  }));
  const native=process.argv.includes("--native");
  const noisy=native && process.argv.includes("--noisy");
  const events=[];
  let frames=0;
  await page.routeWebSocket("**/live",ws=>ws.onMessage(m=>{
    if(typeof m==="string") events.push(m);
    if(m==="auto:ticket"){
      ws.send(JSON.stringify({type:"ready",value:"warm",refs:[],allRefs:["src-1","src-3"]}));
      ws.send(JSON.stringify({type:"caption",role:"evi",text:"Chào bạn"}));
      ws.send(Buffer.alloc(96000));
    }
    if(typeof m!=="string"){
      frames++;
      if(frames===3) {
        ws.send(JSON.stringify({type:"speechStart"}));
        ws.send(JSON.stringify({type:"interrupt"}));
        ws.send(JSON.stringify({type:"caption",role:"student",text:"Java Spring"}));
      }
      if(!noisy && frames===75) {
        ws.send(JSON.stringify({type:"speechEnd"}));
        ws.send(JSON.stringify({type:"phase",value:"deep",refs:["src-3"]}));
      }
    }
    if(m==="finish") ws.send(JSON.stringify({type:"finished"}));
  }));
  await page.goto(server.resolvedUrls.local[0]+"@vite/client");
  await page.evaluate(async ({native,noisy}) => {
    if(noisy){
      const schedule=window.setTimeout.bind(window);
      window.setTimeout=(fn,ms,...args)=>schedule(fn,ms===60000?400:ms===18000?500:ms,...args);
    }
    document.body.innerHTML = '<div id="root"></div>';
    window.streams=[];
    navigator.mediaDevices.getUserMedia = async () => {
      const ctx = new AudioContext();
      const src = ctx.createOscillator(), dest = ctx.createMediaStreamDestination();
      src.connect(dest); src.start(); src.stop(ctx.currentTime+(noisy?30:1.3));
      window.streams.push(dest.stream);
      return dest.stream;
    };
    const {PracticeRoom} = await import("/evi/student/PracticeRoom.jsx");
    const {React:{createElement},createRoot} = await import("/mount.jsx");
    createRoot(document.querySelector("#root")).render(createElement(PracticeRoom,{
      sessionId:"s",initialCapabilities:{voiceEnabled:true,realtimeEnabled:true,liveTranscribeEnabled:true,
        nativeUrl:native?"ws://127.0.0.1:8012/live":""}
    }));
  },{native,noisy});
  const start = page.getByText("Bắt đầu phỏng vấn");
  await start.waitFor();
  assert.ok(await start.isDisabled());
  assert.equal(await page.evaluate(()=>streams.length),0);
  await page.getByRole("checkbox").first().check();
  const timer=page.locator(".mock-room time");
  await page.waitForTimeout(1250);
  assert.equal(await timer.textContent(),"Còn 15:00");
  await start.click();
  await page.getByText(/^Còn 14:5\d$/).waitFor();
  if(native){
    await page.getByText("Java Spring").waitFor();
    const codeBtn = page.getByRole("button",{name:"Mã nguồn",exact:true});
    assert.ok(await codeBtn.isEnabled(), "Mã nguồn button must stay enabled in warm phase");
    await codeBtn.click();
    await page.locator(".ev-toolbar-file", { hasText: "EnterpriseController.java" }).waitFor();
    if(noisy){
      await page.getByText(/Đã gửi câu trả lời sau 60/).waitFor();
      await page.getByText(/Evi phản hồi chậm/).waitFor();
      assert.ok(await page.getByText("Nhập chữ",{exact:true}).isEnabled());
      assert.deepEqual(events,["auto:ticket","pauseAudio"]);
    } else {
      await page.getByText("Evi đang suy nghĩ…").waitFor();
      await page.locator(".ev-toolbar-file", { hasText: "AiEngineClient.java" }).waitFor();
      assert.deepEqual(events,["auto:ticket"]);
      assert.ok(frames>=75);
    }
    assert.equal(await page.getByText("Nói liên tục").getAttribute("aria-pressed"),"true");
    await page.getByRole("button",{name:"Tắt micro",exact:true}).click();
    assert.equal(await page.evaluate(()=>streams[0].getAudioTracks()[0].enabled),false);
    await page.getByRole("button",{name:"Bật micro",exact:true}).click();
    assert.equal(await page.evaluate(()=>streams[0].getAudioTracks()[0].enabled),true);
    assert.equal(events.filter(e=>e==="auto:ticket").length,1);
    await page.getByText("Nhấn giữ để nói").click();
    const ptt=page.getByText("Giữ để nói",{exact:true});
    await ptt.focus();
    const beforeTap=events.length;
    await page.keyboard.down("Space");
    await page.waitForTimeout(250);
    await page.keyboard.up("Space");
    await page.waitForTimeout(100);
    assert.equal(events.length,beforeTap);
    if(noisy){
      await page.keyboard.down("Space");
      await page.waitForTimeout(650);
      await page.keyboard.up("Space");
      await page.waitForTimeout(100);
      assert.equal(events.at(-1),"pauseAudio");
    }
    await page.getByText("Kết thúc và xem tổng kết").click();
    await page.waitForTimeout(400);
    assert.equal(events.at(-1),"finish");
    assert.ok(!events.includes("start") && !events.includes("end"));
    assert.equal(await page.evaluate(()=>streams.every(s=>!s.active)),true);
    assert.equal(reads.length,0);
    console.log("PASS native streaming, captions, silence, PTT, finish, no TTS");
  }else{
  await page.getByText("Câu hỏi 2").waitFor();
  await page.getByText("Dừng để sửa").click();
  await page.waitForTimeout(3300);
  assert.deepEqual(reads,["q1","q2"]);
  assert.equal(answers.length,1);
  assert.equal(answers[0].inputMode,"VOICE");
  assert.equal(answers[0].cardId,"q1");
  assert.equal(await page.evaluate(()=>streams.length===2 && streams.every(s=>!s.active)),true);
  assert.equal(await page.evaluate(()=>document.querySelector(".mock-room").scrollWidth<=innerWidth),true);
  await page.getByLabel("Sửa câu trả lời").fill("Bản đã sửa");
  await page.getByText("Gửi câu trả lời").click();
  await page.getByText("Câu hỏi 3").waitFor();
  await page.getByText("Đến lượt bạn nói", {exact:true}).waitFor();
  await page.getByText("Thu hồi quyền micro").click();
  await start.waitFor();
  assert.ok(await start.isDisabled());
  assert.equal(answers[1].answer,"Bản đã sửa");
  assert.equal(await page.evaluate(()=>streams.every(s=>!s.active)),true);
  console.log("PASS consent, playback, silence, submission, next question, pause, mic release and mobile width");
  }
} finally { await browser?.close(); await server.close(); }
