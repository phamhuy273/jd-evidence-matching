import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";
import { after, before, test } from "node:test";
import { fileURLToPath } from "node:url";
import { createElement } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { createServer } from "vite";

let server, EviAvatar, Evi3DStage, resolveAvatarState;

before(async () => {
  server = await createServer({
    configFile: fileURLToPath(new URL("../vite.config.js", import.meta.url)),
    server: { middlewareMode: true, hmr: false, watch: null },
    appType: "custom",
  });
  ({ EviAvatar, resolveAvatarState } = await server.ssrLoadModule("/evi/shared/EviAvatar.jsx"));
  ({ Evi3DStage } = await server.ssrLoadModule("/evi/shared/Evi3DStage.jsx"));
});

after(async () => {
  await server?.close();
});

test("E8-U1: EviAvatar renders toolbar, room, and hero WebP variants with aria-live status", () => {
  for (const variant of ["toolbar", "room", "hero"]) {
    const html = renderToStaticMarkup(createElement(EviAvatar, { variant, state: "greeting" }));
    assert.match(html, new RegExp(`data-variant="${variant}"`));
    assert.match(html, /aria-live="polite"/);
    assert.doesNotMatch(html, /evi-original\.png/);
  }
});

test("E8-U2: resolveAvatarState maps real voice, offline, tool, and session states accurately", () => {
  assert.equal(resolveAvatarState(null, { offline: true }), "disconnected");
  assert.equal(resolveAvatarState({ activeTurn: { status: "RUNNING", kind: "PREPARE" } }), "researching");
  assert.equal(resolveAvatarState({ activeTurn: { status: "QUEUED", kind: "ANSWER" } }), "thinking");
  assert.equal(resolveAvatarState({ status: "ACTIVE" }, { voiceState: "LISTENING" }), "listening");
  assert.equal(resolveAvatarState({ status: "ACTIVE" }, { voiceState: "TRANSCRIBING" }), "transcribing");
  assert.equal(resolveAvatarState({ status: "ACTIVE" }, { voiceState: "SPEAKING" }), "speaking");
  assert.equal(resolveAvatarState({ status: "COMPLETED" }), "completed");
});

test("E8-U3: Audio bars reflect real audioLevel only in listening/speaking states", () => {
  const listeningHtml = renderToStaticMarkup(
    createElement(EviAvatar, { variant: "room", state: "listening", audioLevel: 0.62 })
  );
  assert.match(listeningHtml, /evi-avatar-wave/);
  assert.match(listeningHtml, /is-lit/);

  const idleHtml = renderToStaticMarkup(createElement(EviAvatar, { variant: "room", state: "idle", audioLevel: 0.9 }));
  assert.doesNotMatch(idleHtml, /evi-avatar-wave/);
});

test("E8-U4: Production source files reference optimized WebP assets instead of 4.9MB evi-original.png", () => {
  const srcRoot = fileURLToPath(new URL("../src", import.meta.url));
  const queue = [srcRoot];
  while (queue.length) {
    const dir = queue.pop();
    for (const entry of fs.readdirSync(dir, { withFileTypes: true })) {
      const full = path.join(dir, entry.name);
      if (entry.isDirectory()) queue.push(full);
      else if (/\.(js|jsx|css)$/.test(entry.name)) {
        const content = fs.readFileSync(full, "utf8");
        assert.doesNotMatch(content, /evi-original\.png/, `${full} must not import unoptimized PNG directly`);
      }
    }
  }
});

test("E8-U5: Evi3DStage renders SSR WebP fallback cleanly and accepts GLB modelUrl", () => {
  const html = renderToStaticMarkup(
    createElement(Evi3DStage, { state: "greeting", audioLevel: 0.4, modelUrl: "/assets/evi/evi.glb", showHint: true })
  );
  assert.match(html, /evi-3d-stage/);
  assert.match(html, /data-evi-3d="fallback"/);
  assert.match(html, /Kéo xoay 360°/);
  assert.match(html, /<img/);
});
