import assert from "node:assert/strict";
import { setTimeout as delay } from "node:timers/promises";

const base = process.env.SMOKE_WEB_URL || "http://localhost:8080";
const repo = "https://github.com/spring-guides/gs-rest-service";
const candidate = "Web smoke test " + new Date().toISOString();

let sessionCookie = "";
let csrfToken = "";

async function request(path, { json, form, method, status = 200 } = {}) {
  const verb = method || (json || form ? "POST" : "GET");
  const headers = json ? { "Content-Type": "application/json" } : {};
  if (!["GET", "HEAD"].includes(verb)) {
    if (!csrfToken) csrfToken = (await request("/api/v1/auth/csrf")).token;
    headers["X-CSRF-TOKEN"] = csrfToken;
  }
  if (sessionCookie) headers.Cookie = sessionCookie;
  const response = await fetch(new URL(path, base), {
    method: verb,
    headers,
    body: form || (json && JSON.stringify(json)),
    signal: AbortSignal.timeout(75_000),
  });
  const cookie = response.headers.getSetCookie().find((value) => value.startsWith("JSESSIONID="));
  if (cookie) sessionCookie = cookie.split(";")[0];
  const payload = await response.json();
  assert.equal(response.status, status, path + ": " + JSON.stringify(payload));
  return payload.data ?? payload;
}

function pdfWithRepoLink(url) {
  const objects = [
    "<< /Type /Catalog /Pages 2 0 R >>",
    "<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
    "<< /Type /Page /Parent 2 0 R /MediaBox [0 0 300 300] /Annots [4 0 R] >>",
    "<< /Type /Annot /Subtype /Link /Rect [10 10 250 30] /A << /S /URI /URI (" + url + ") >> >>",
  ];
  let pdf = "%PDF-1.4\n";
  const offsets = objects.map((object, index) => {
    const offset = Buffer.byteLength(pdf);
    pdf += (index + 1) + " 0 obj\n" + object + "\nendobj\n";
    return offset;
  });
  const xref = Buffer.byteLength(pdf);
  pdf += "xref\n0 5\n0000000000 65535 f \n";
  pdf += offsets.map((offset) => String(offset).padStart(10, "0") + " 00000 n \n").join("");
  pdf += "trailer\n<< /Size 5 /Root 1 0 R >>\nstartxref\n" + xref + "\n%%EOF\n";
  return new Blob([pdf], { type: "application/pdf" });
}

async function waitForTask(taskId) {
  const deadline = Date.now() + 180_000;
  let progress = 0;
  while (Date.now() < deadline) {
    const state = await request("/api/v1/matching/tasks/" + taskId + "/status");
    assert.ok(state.progress_percent >= progress && state.progress_percent <= 100);
    progress = state.progress_percent;
    if (state.progress_status !== "PROCESSING") return state;
    await delay(1200);
  }
  assert.fail("Timed out waiting for task " + taskId);
}

const assets = new Set();
for (const path of ["/", "/landing.html", "/workspace.html"]) {
  const response = await fetch(new URL(path, base), { signal: AbortSignal.timeout(10_000) });
  assert.equal(response.status, 200, path);
  assert.match(response.headers.get("content-type") || "", /text\/html/);
  const html = await response.text();
  assert.match(html, /id="root"/);
  const script = html.match(/<script type="module"[^>]*src="([^"]+)"/);
  assert.ok(script, "React entry missing on " + path);
  assets.add(script[1]);
}
for (const asset of assets) {
  const response = await fetch(new URL(asset, base), { signal: AbortSignal.timeout(10_000) });
  assert.equal(response.status, 200, asset);
  assert.match(response.headers.get("content-type") || "", /javascript/);
  await response.body.cancel();
}
assert.equal((await request("/actuator/health")).status, "UP");
console.log("PASS frontend pages, JavaScript assets and backend health");

const auth = { email: process.env.SMOKE_EMPLOYER_EMAIL, password: process.env.SMOKE_EMPLOYER_PASSWORD };
assert.ok(auth.email && auth.password, "Set SMOKE_EMPLOYER_EMAIL and SMOKE_EMPLOYER_PASSWORD.");
assert.equal((await request("/api/v1/auth/login", { json: auth })).role, "EMPLOYER");
csrfToken = "";

const wrongFile = new FormData();
wrongFile.append("file", new Blob(["test"]), "cv.txt");
await request("/api/v1/cv/extract", { form: wrongFile, status: 400 });
await request("/api/v1/jobs", {
  json: { title: "", content: "x", level: "FRESHER", confirmDuplicate: true },
  status: 400,
});
console.log("PASS invalid JD and non-PDF upload rejected");

const cv = new FormData();
cv.append("file", pdfWithRepoLink(repo), "smoke-cv.pdf");
const parsed = await request("/api/v1/cv/extract", { form: cv });
assert.ok(parsed.github_repos.some((item) => item.url === repo && item.source === "annotation"));
console.log("PASS PDF hyperlink extracted through Spring Boot and FastAPI");

const jdText = (
  "We are hiring a backend software engineer to design, build, test, and maintain scalable web services " +
  "for our customer platform. You will build HTTP REST APIs in Java using Spring Boot and write automated " +
  "integration tests with JUnit and Spring MockMvc. You will collaborate with product managers, review pull " +
  "requests, maintain clean API contracts, troubleshoot production issues, document service endpoints, and " +
  "continuously improve reliability across our core backend microservices in an agile engineering team. " +
  "Candidates should enjoy writing clean, verifiable, maintainable backend source code with clear tests " +
  "and structured error handling for real-world customer workflows every day. The role also involves " +
  "investigating support reports, documenting technical decisions, and explaining changes to teammates."
);
assert.ok(jdText.trim().split(/\s+/).length >= 100, "Smoke test JD must meet the product's 100-word minimum");
const created = await request("/api/v1/jobs", {
  json: { title: "Java Backend Smoke " + Date.now(), content: jdText, level: "FRESHER", confirmDuplicate: true },
});
const extracted = await request(`/api/v1/jobs/${created.id}/skills/extract`, { json: {} });
assert.ok(extracted.skills.length > 0);
const approved = await request(`/api/v1/jobs/${created.id}/skills`, {
  method: "PUT",
  json: { revision: extracted.revision, skills: extracted.skills },
});
assert.equal(approved.status, "APPROVED");
console.log("PASS enterprise JD extraction & approval: " + approved.skills.length + " skills");

const submitted = await request(`/api/v1/enterprise/jobs/${created.id}/candidates`, {
  json: { name: candidate, repositories: [{ url: repo, ref: "HEAD" }] },
  status: 202,
});
assert.ok(submitted.id);

const deadline = Date.now() + 180_000;
let indexed = false;
while (Date.now() < deadline) {
  const list = await request(`/api/v1/enterprise/jobs/${created.id}/candidates`);
  const found = list.find((c) => c.id === submitted.id);
  const state = found?.repositories?.[0]?.status;
  if (state === "COMPLETED") {
    indexed = true;
    break;
  }
  assert.notEqual(state, "FAILED", found?.repositories?.[0]?.error || "Index failed");
  await delay(1500);
}
assert.ok(indexed, "Repository indexing did not finish within 180 seconds");

const task = await request(`/api/v1/enterprise/jobs/${created.id}/candidates/${submitted.id}/evaluate`, {
  json: { revision: approved.revision },
  status: 202,
});
const result = await waitForTask(task.task_id);
assert.equal(result.progress_status, "COMPLETED", result.error);

const { ranking } = await request(`/api/v1/enterprise/jobs/${created.id}/results`);
assert.equal(ranking.length, 1);
assert.equal(ranking[0].candidate_name, candidate);
const assessments = ranking[0].skills_assessment;
assert.equal(assessments.length, approved.skills.length);
const citations = assessments.flatMap((skill) => skill.evidence);
assert.ok(citations.length > 0, "The smoke repo must return at least one source citation");
for (const skill of assessments) {
  for (const hit of skill.evidence) {
    assert.ok(hit.code_snippet && hit.start_line > 0 && hit.end_line >= hit.start_line);
    const link = new URL(hit.source_url);
    assert.equal(link.origin, "https://github.com");
    assert.match(link.pathname, /^\/spring-guides\/gs-rest-service\/blob\/[0-9a-f]{40}\//);
    assert.equal(link.hash, "#L" + hit.start_line + "-L" + hit.end_line);
  }
}
console.log("PASS enterprise smoke evaluation: " + assessments.length + " assessed skills, " + citations.length + " cited source spans");
