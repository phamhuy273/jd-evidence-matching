import assert from "node:assert/strict";
import { after, before, test } from "node:test";
import { fileURLToPath } from "node:url";
import { createElement } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { createServer } from "vite";

let server, RepositoryStatus, eligible;
before(async () => {
  server = await createServer({
    configFile: fileURLToPath(new URL("../vite.config.js", import.meta.url)),
    server: { middlewareMode: true, hmr: false, watch: null },
    appType: "custom",
  });
  ({ eligible } = await server.ssrLoadModule("/candidates/InboxControls.jsx"));
  ({ RepositoryStatus } = await server.ssrLoadModule("/candidates/RepositoryStatus.jsx"));
});
after(async () => { await server?.close(); });

function candidate(...statuses) {
  return {id:"1", name:"QA", status:"SUBMITTED", source:"STUDENT",
    repositories: statuses.map((status,id) => ({id, status, url:"https://github.com/org/project"}))};
}
const render = item => renderToStaticMarkup(createElement(RepositoryStatus,{ candidates:[item], canEvaluate:true }));

test("batch only admits complete idle applications", () => {
  const ready = candidate("COMPLETED", "COMPLETED");
  assert.equal(eligible(ready), true);
  for (const status of ["QUEUED", "RUNNING"]) assert.equal(eligible({...ready,run:{status}}),false);
  for (const status of ["FAILED","PENDING","CANCELLED","PROCESSING"]) {
    assert.equal(eligible(candidate("COMPLETED",status)),false);
  }
  assert.equal(eligible({...ready,status:"WITHDRAWN"}),false);
  assert.equal(eligible(candidate()),false);
});

test("partial evaluation is visibly separate from a full match", () => {
  const html = render(candidate("COMPLETED","FAILED"));
  assert.match(html,/Đối sánh một phần/);
  assert.doesNotMatch(html,/type="checkbox"/);
});
test("withdrawn application offers no hiring action or retry", () => {
  const html = render({...candidate(), status:"WITHDRAWN"});
  assert.doesNotMatch(html,/Chuyển sang|Từ chối|Thử lại|Hủy lượt/);
});
test("running evaluation offers cancellation", () => {
  const html = render({...candidate("COMPLETED"),run:{status:"RUNNING",progress:25}});
  assert.match(html,/Hủy lượt/);
  assert.match(html,/25%/);
});
