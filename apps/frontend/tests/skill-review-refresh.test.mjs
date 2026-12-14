import assert from "node:assert/strict";
import { after, before, test } from "node:test";
import { fileURLToPath } from "node:url";
import { createElement } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { createServer } from "vite";
import { jobs } from "../src/api/recruiting.js";

let server, SkillReview;
before(async () => {
  server = await createServer({
    configFile: fileURLToPath(new URL("../vite.config.js", import.meta.url)),
    server: { middlewareMode: true, ws: false, watch: null },
    appType: "custom",
  });
  ({ SkillReview } = await server.ssrLoadModule("/jobs/SkillReview.jsx"));
});
after(async () => { await server?.close(); });

test("approved job can request a fresh review when the form has no unsaved edits", () => {
  const job = { id: "jd", status: "APPROVED", skills: [] };
  for (const dirty of [false, true]) {
    const markup = renderToStaticMarkup(createElement(SkillReview, { job, dirty }));
    const button = markup.match(/<button[^>]*>Phân tích lại để duyệt<\/button>/u)?.[0];
    assert.ok(button);
    assert.equal(button.includes("disabled"), dirty);
  }
});

test("only an explicit refresh adds the query parameter to the extraction request", async (t) => {
  const calls = [];
  t.mock.method(globalThis, "fetch", async (url, options) => {
    calls.push([url, options.method]);
    return Response.json({ data: url.endsWith("/csrf") ? { token: "test-token" } : { skills: [] } });
  });
  await jobs.extract("jd");
  await jobs.extract("jd", true);
  assert.deepEqual(calls, [
    ["/api/v1/auth/csrf", "GET"],
    ["/api/v1/jobs/jd/skills/extract", "POST"],
    ["/api/v1/jobs/jd/skills/extract?refresh=true", "POST"],
  ]);
});
