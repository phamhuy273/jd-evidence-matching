
import assert from "node:assert/strict";
import { randomUUID } from "node:crypto";
import { setTimeout as wait } from "node:timers/promises";

const base = process.env.RECRUITMENT_TEST_URL || "http://127.0.0.1:8084";
const employerCredentials = {
  email: process.env.RECRUITMENT_QA_EMPLOYER_EMAIL,
  password: process.env.RECRUITMENT_QA_EMPLOYER_PASSWORD,
};
const otherEmployerCredentials = {
  email: process.env.RECRUITMENT_QA_OTHER_EMAIL,
  password: process.env.RECRUITMENT_QA_OTHER_PASSWORD,
};
assert.ok(employerCredentials.email && employerCredentials.password, "Supply a QA employer account.");
assert.ok(otherEmployerCredentials.email && otherEmployerCredentials.password, "Supply a QA employer from another organization.");

class Session {
  cookie = "";
  csrf = "";

  async request(path, { method = "GET", body, status = 200, headers = {}, withoutCsrf = false, binary = false } = {}) {
    if (!["GET", "HEAD"].includes(method) && !withoutCsrf) {
      if (!this.csrf) this.csrf = (await this.request("auth/csrf")).token;
      headers = { ...headers, "X-CSRF-TOKEN": this.csrf };
    }
    if (body !== undefined && !(body instanceof FormData)) {
      body = JSON.stringify(body);
      headers = { ...headers, "Content-Type": "application/json" };
    }
    if (this.cookie) headers = { ...headers, Cookie: this.cookie };
    const response = await fetch(base + "/api/v1/" + path, { method, body, headers });
    for (const cookie of response.headers.getSetCookie()) {
      if (cookie.startsWith("JSESSIONID=")) this.cookie = cookie.split(";")[0];
    }
    if (binary && response.ok) {
      assert.equal(response.status, status, method + " " + path);
      return Buffer.from(await response.arrayBuffer());
    }
    const json = await response.json();
    assert.ok([status].flat().includes(response.status),
      method + " " + path + " returned " + response.status + " instead of " + status
      + (response.ok ? "" : " · " + json.message));
    return json.data;
  }

  async login(credentials, role) {
    const account = await this.request("auth/login", { method: "POST", body: credentials });
    assert.equal(account.role, role);
    this.csrf = "";
    return account;
  }
}

const publicVisitor = new Session();
const employer = new Session();
const otherEmployer = new Session();
const student = new Session();
const otherStudent = new Session();
const suffix = randomUUID().slice(0, 8);
const studentPassword = "Demo-Student-" + randomUUID();
const email = "student-" + suffix + "@example.test";

async function register(session, emailAddress, name) {
  const credentials = { email: emailAddress, password: studentPassword };
  await session.request("auth/register", { method: "POST", status: 201, body: { ...credentials, name, role: "EMPLOYER" } });
  await session.login(credentials, "STUDENT");
}

async function modify(session, path, body, status = 200, method = "POST") {
  return session.request(path, { method, body, status });
}

assert.equal((await fetch(base)).status, 200);
await publicVisitor.request("jobs", { status: 401 });
await publicVisitor.request("auth/login", { method: "POST", withoutCsrf: true, body: employerCredentials, status: 403 });
await employer.login(employerCredentials, "EMPLOYER");
await otherEmployer.login(otherEmployerCredentials, "EMPLOYER");
await register(student, email, "Sinh viên kiểm thử");
await register(otherStudent, "other-" + email, "Sinh viên thứ hai");
await student.request("jobs", { status: 403 });
await student.request("enterprise/jobs/" + randomUUID() + "/candidates", { status: 403 });
await otherStudent.request("auth/logout", { method: "POST", body: {} });
otherStudent.csrf = "";
await otherStudent.request("student/profile", { status: 401 });
await otherStudent.login({ email: "other-" + email, password: studentPassword }, "STUDENT");

const deadline = new Date(Date.now() + 14 * 86400_000).toISOString().slice(0, 10);
const jdSpecification = {
  title: "Backend Intern " + suffix,
  level: "INTERN",
  location: "TP.HCM",
  workMode: "HYBRID",
  deadline,
  content: `Tham gia xây dựng hệ thống backend cho ứng dụng quản lý công việc. Sử dụng Java và Spring Boot để xây dựng các dịch vụ. Thiết kế REST API để tiếp nhận yêu cầu và trả dữ liệu theo tài liệu giao tiếp. Tham gia kiểm tra mã nguồn, viết kiểm thử, sửa lỗi và tài liệu hóa các API đã xây dựng. Phối hợp với nhóm phát triển giao diện để chuẩn hóa dữ liệu đầu vào. Ứng viên có thể trình bày một dự án học tập dùng Spring Boot và Java. Chương trình thực tập có hướng dẫn và đánh giá theo từng giai đoạn. Nhóm hỗ trợ đọc tài liệu và hiểu cách triển khai một dịch vụ trong môi trường phát triển.`,
};

const job = await modify(employer, "jobs", jdSpecification);
const path = "jobs/" + job.id;
const opening = "openings/" + job.id;
await otherEmployer.request(path, { status: 404 });
await otherEmployer.request("enterprise/jobs/" + job.id + "/candidates", { status: 404 });
assert.ok(!(await otherEmployer.request("jobs")).some((entry) => entry.id === job.id));
console.log("PASS M1 · Sessions, CSRF, role escalation rejected, separation between employer organizations");

await student.request(opening, { status: 404 });
await modify(employer, path + "/publish", { version: job.version }, 409);
let extracted = await modify(employer, path + "/skills/extract", {}, [200, 500, 503]);
if (!extracted) {
  assert.equal((await employer.request(path)).status, "MANUAL_REVIEW_REQUIRED");
  assert.equal(process.env.RECRUITMENT_TEST_ALLOW_MANUAL, "1", "Gemini did not respond. Check configured model/quota.");
  extracted = await employer.request(path);
  console.log("PARTIAL M2 · Gemini unavailable. Continuing with manually reviewed skills.");
} else {
  assert.ok(extracted.skills.length, "Live extraction must produce a suggestion.");
  console.log("PASS M2 · Live JD extraction returned " + extracted.skills.length + " skills");
}
const skills = [
  { skill_name: "Java", category: "LANGUAGE", importance: "MANDATORY", original_context: "Java" },
  { skill_name: "Spring Boot", category: "FRAMEWORK", importance: "MANDATORY", original_context: "Spring Boot" },
];
const approved = await modify(employer, path + "/skills", { revision: extracted.revision, skills }, 200, "PUT");
assert.equal(approved.status, "APPROVED");
await student.request(opening, { status: 404 });
let published = await modify(employer, path + "/publish", { version: approved.version });
assert.equal(published.publicationStatus, "PUBLISHED");
assert.equal((await student.request(opening)).title, job.title);
assert.ok((await student.request("openings?" + new URLSearchParams({ q: suffix, level: "INTERN", skill: "Java", location: "TP.HCM" })))
  .some((entry) => entry.id === job.id));
await modify(employer, path, jdSpecification, 409, "PUT");
await modify(employer, path + "/skills", { revision: published.revision, skills }, 409, "PUT");
const paused = await modify(employer, path + "/pause", { version: published.version });
await student.request(opening, { status: 404 });
published = await modify(employer, path + "/resume", { version: paused.version });
assert.equal(published.publicationStatus, "PUBLISHED");
console.log("PASS M2 · Draft hidden, approved still hidden, publish/filter/pause/resume and edit lock");

const repo = process.env.RECRUITMENT_QA_REPO || "https://github.com/spring-guides/gs-rest-service";
const profile = await student.request("student/profile");
await modify(student, "student/profile", { ...profile, repositories: ["https://example.test/some/repo"] }, 400, "PUT");
const updated = await modify(student, "student/profile",
  { name: profile.name, email: profile.email, version: profile.version, repositories: [repo, repo + "/"] }, 200, "PUT");
assert.deepEqual(updated.repositories, [repo.toLowerCase()]);
assert.deepEqual((await student.request("student/profile")).repositories, updated.repositories);

function pdfBuffer(textLines) {
  const stream = "BT /F1 12 Tf 40 720 Td " + textLines.map((line, index) => (index ? "0 -24 Td " : "") + "(" + line + ") Tj").join(" ") + " ET";
  const objects = [
    "<< /Type /Catalog /Pages 2 0 R >>",
    "<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
    "<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Resources << /Font << /F1 4 0 R >> >> /Contents 5 0 R >>",
    "<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
    "<< /Length " + stream.length + " >>\nstream\n" + stream + "\nendstream",
  ];
  let pdf = "%PDF-1.4\n";
  const offsets = objects.map((object, index) => {
    const offset = pdf.length;
    pdf += (index + 1) + " 0 obj\n" + object + "\nendobj\n";
    return offset;
  });
  const xref = pdf.length;
  pdf += "xref\n0 6\n0000000000 65535 f \n" + offsets.map((offset) => String(offset).padStart(10, "0") + " 00000 n \n").join("");
  return Buffer.from(pdf + "trailer\n<< /Size 6 /Root 1 0 R >>\nstartxref\n" + xref + "\n%%EOF\n");
}

const badPdf = new FormData();
badPdf.append("file", new Blob(["not a pdf"]), "broken.pdf");
await modify(student, "student/cvs", badPdf, 400);
const bytes = pdfBuffer(["Recruitment QA Student", repo]);
const cvForm = new FormData();
cvForm.append("file", new Blob([bytes], { type: "application/pdf" }), "recruitment-qa.pdf");
const { cv, extracted: parsed } = await modify(student, "student/cvs", cvForm, 201);
assert.ok(parsed.github_repos.some((item) => item.url.toLowerCase() === repo.toLowerCase()));
assert.deepEqual(await student.request("student/cvs/" + cv.id, { binary: true }), bytes);
await otherStudent.request("student/cvs/" + cv.id, { status: 404 });
await employer.request("student/cvs/" + cv.id, { status: 403 });
const previewInput = { revision: published.revision, cvId: cv.id, repositories: [repo] };
const preview = await modify(student, opening + "/application-preview", previewInput);
assert.match(preview.repositories[0].sha, /^[a-f0-9]{40}$/);
await modify(otherStudent, opening + "/application-preview", previewInput, 404);
const otherProfile = await otherStudent.request("student/profile");
await modify(otherStudent, "student/profile", {
  name: otherProfile.name, email: otherProfile.email, version: otherProfile.version, repositories: [repo],
}, 200, "PUT");
const otherPreview = await modify(otherStudent, opening + "/application-preview", { ...previewInput, cvId: null });
console.log("PASS M3 · Real PDF parsed, private CV, profile reload, real GitHub SHA pinned " + preview.repositories[0].sha);

const key = "qa-" + randomUUID();
const submit = (session, input = preview, idempotency = key, status = [200, 201]) =>
  session.request(opening + "/applications", {
    method: "POST", body: { previewId: input.previewId }, status, headers: { "Idempotency-Key": idempotency },
  });
await submit(otherStudent, preview, "other-" + key, 409);

const before = performance.now();
const [application, replay] = await Promise.all([submit(student), submit(student)]);
assert.equal(application.applicationId, replay.applicationId);
assert.equal(application.repositories.length, 1);
assert.equal(application.repositories[0].sha, preview.repositories[0].sha);
await submit(student, preview, "another-" + key, 409);
const applicationId = application.applicationId;
await otherStudent.request("student/applications/" + applicationId, { status: 404 });

const inbox = "enterprise/jobs/" + job.id + "/candidates";
const intake = (await employer.request(inbox)).filter((entry) => entry.id === applicationId);
assert.equal(intake.length, 1);
assert.equal(intake[0].source, "STUDENT");
assert.equal(intake[0].email, email);
assert.equal(intake[0].has_cv, true);
await otherEmployer.request("enterprise/applications/" + applicationId + "/cv", { status: 404 });
assert.deepEqual(await employer.request("enterprise/applications/" + applicationId + "/cv", { binary: true }), bytes);
assert.deepEqual((await employer.request("enterprise/jobs/" + job.id + "/results")).ranking, []);
console.log("PASS M4 · Single durable intake visible to employer after " + Math.round(performance.now() - before) + "ms. No automatic evaluation.");

const closed = await modify(employer, path + "/close", { version: published.version });
assert.equal(closed.publicationStatus, "CLOSED");
await student.request(opening, { status: 404 });
await submit(otherStudent, otherPreview, "closed-" + key, 404);
assert.equal((await student.request("student/applications/" + applicationId)).title, job.title);

const started = performance.now();
const maxWait = Number(process.env.RECRUITMENT_TEST_INDEX_WAIT_MS || 240_000);
let indexed;
while (performance.now() - started < maxWait) {
  indexed = (await employer.request(inbox)).find((entry) => entry.id === applicationId)?.repositories[0];
  if (indexed?.status === "COMPLETED" || indexed?.status === "FAILED") break;
  await wait(2500);
}
assert.equal(indexed?.status, "COMPLETED", indexed?.error || "Index worker did not finish within the test window.");
assert.equal(indexed.commit_hash, preview.repositories[0].sha);
console.log("PASS M4 · GitHub snapshot indexed by Celery/Ollama, same SHA, ready after " + Math.round(performance.now() - started) + "ms.");

const results = "enterprise/jobs/" + job.id + "/results";
const evaluate = inbox + "/" + applicationId + "/evaluate";
const [task, duplicate] = await Promise.all([1, 2].map(() =>
  modify(employer, evaluate, { revision: published.revision }, 202)));
assert.equal(duplicate.task_id, task.task_id, "Concurrent clicks must share one active evaluation");
const progress = "matching/tasks/" + task.task_id + "/status";
await otherEmployer.request(progress, { status: 404 });
const timeout = Date.now() + 180_000;
let state;
do {
  state = await employer.request(progress);
  if (state.progress_status !== "PROCESSING") break;
  await wait(1000);
} while (Date.now() < timeout);
assert.equal(state.progress_status, "COMPLETED", state.error);
const { ranking } = await employer.request(results);
assert.equal(ranking.length, 1);
assert.equal(ranking[0].candidate_id, applicationId);
const citations = ranking[0].skills_assessment.flatMap(skill => skill.evidence);
assert.ok(citations.length > 0);
for (const hit of citations) {
  const url = new URL(hit.source_url);
  assert.equal(url.origin, "https://github.com");
  assert.ok(url.pathname.toLowerCase().startsWith(new URL(repo).pathname.toLowerCase() + "/blob/" + indexed.commit_hash + "/"));
  assert.ok(hit.code_snippet && hit.start_line > 0 && hit.end_line >= hit.start_line);
  assert.equal(url.hash, "#L" + hit.start_line + "-L" + hit.end_line);
}
console.log("PASS · Manual evaluation of student application, verified " + citations.length + " GitHub citations.");
const after = await modify(student, "student/applications/" + applicationId + "/withdraw", {});
assert.equal(after.status, "WITHDRAWN");
assert.deepEqual((await employer.request(results)).ranking, []);
await employer.request("enterprise/applications/" + applicationId + "/cv", { status: 404 });
const withdrawn = (await employer.request(inbox)).find((entry) => entry.id === applicationId);
assert.equal(withdrawn.repositories.length, 0);
assert.equal(withdrawn.email, null);
assert.equal(withdrawn.status, "WITHDRAWN");
console.log("PASS M4 · Withdrawal removes employer CV and repository access.");
