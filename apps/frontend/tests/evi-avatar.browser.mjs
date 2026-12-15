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
  for (const reducedMotion of ["reduce","no-preference"]) {
    await page.emulateMedia({reducedMotion});
    await page.goto(server.resolvedUrls.local[0]+"@vite/client");
    await page.evaluate(async()=>{
      await import("/styles/matching.css");
      await import("/styles/landing.css");
      const {EviAvatar}=await import("/evi/shared/EviAvatar.jsx");
      const {React,createRoot}=await import("/mount.jsx");
      const host=document.createElement("div");
      document.body.replaceChildren(host);
      createRoot(host).render(React.createElement(EviAvatar,{state:"greeting",variant:"hero"}));
    });
    const frame=page.locator(".evi-avatar-frame");
    await frame.waitFor();
    if (reducedMotion === "no-preference") {
      await frame.locator('[data-evi-3d="ready"] canvas').waitFor();
    } else {
      await frame.locator("img").waitFor();
    }

    const size=await frame.locator("canvas,img").last().boundingBox();
    console.log(reducedMotion, size, await frame.locator("[data-evi-3d]").getAttribute("data-evi-3d"));
    assert.ok(size && size.width>100 && size.height>100);
    if (reducedMotion === "no-preference") {
      await frame.locator("canvas").evaluate(c=>c.getContext("webgl2").getExtension("WEBGL_lose_context").loseContext());
      await frame.locator('[data-evi-3d="fallback"] img').waitFor();
    }
    await frame.locator("img").evaluate(img=>img.decode());
  }
} finally { await browser?.close(); await server.close(); }
