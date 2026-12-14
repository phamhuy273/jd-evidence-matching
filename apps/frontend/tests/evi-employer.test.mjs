import assert from "node:assert/strict";
import { after, before, test } from "node:test";
import { fileURLToPath } from "node:url";
import { createElement } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { createServer } from "vite";

let server, PresenterView, PrepareInterview, InterviewGuide, ToolTimeline;

before(async () => {
  server = await createServer({
    configFile: fileURLToPath(new URL("../vite.config.js", import.meta.url)),
    server: { middlewareMode: true, hmr: false, watch: null },
    appType: "custom",
  });
  ({ PresenterView } = await server.ssrLoadModule("/evi/employer/PresenterView.jsx"));
  ({ PrepareInterview } = await server.ssrLoadModule("/evi/employer/PrepareInterview.jsx"));
  ({ InterviewGuide } = await server.ssrLoadModule("/evi/employer/InterviewGuide.jsx"));
  ({ ToolTimeline } = await server.ssrLoadModule("/evi/shared/ToolTimeline.jsx"));
});

after(async () => {
  await server?.close();
});

test("E4-U1: PresenterView never exposes private HR notes, listening points, or scores", () => {
  const html = renderToStaticMarkup(
    createElement(PresenterView, {
      sessionId: "sess-1",
      cards: [
        {
          id: "c-1",
          skillName: "REST API",
          question: "Trong GreetingController, tham số name dùng thế nào?",
          purpose: "Kiểm tra @RequestParam",
          evidenceLevel: "intent_match",
          sourceKeys: ["src-1"],
          limitations: "",
          minutes: 3,
          listeningPoints: ["SECRET_LISTENING_POINT_ALPHA"],
          followUpHint: "SECRET_FOLLOW_UP_HINT_BETA",
          interviewerNote: "SECRET_INTERVIEWER_NOTE_GAMMA",
        },
      ],
      onExit: () => {},
    })
  );

  assert.ok(html.includes("Trong GreetingController, tham số name dùng thế nào?"));
  assert.ok(html.includes("Chế độ trình chiếu"));
  assert.ok(!html.includes("SECRET_LISTENING_POINT_ALPHA"));
  assert.ok(!html.includes("SECRET_FOLLOW_UP_HINT_BETA"));
  assert.ok(!html.includes("SECRET_INTERVIEWER_NOTE_GAMMA"));
  assert.ok(!html.includes("listeningPoints"));
  assert.ok(!html.includes("followUpHint"));
  assert.ok(!html.includes("interviewerNote"));
  assert.ok(!html.includes("totalScore"));
});

test("E4-U2: PrepareInterview warns and requires confirmation when repositories are incomplete", () => {
  const html = renderToStaticMarkup(
    createElement(PrepareInterview, {
      candidate: {
        id: "eval-1",
        candidate_name: "Nguyễn Văn A",
        indexed_repositories: 1,
        total_repositories: 2,
        skills_assessment: [
          { skill_name: "Java", importance: "MANDATORY", evidence_level: "intent_match" },
          { skill_name: "JWT", importance: "PREFERRED", evidence_level: "none" },
        ],
      },
      onSessionReady: () => {},
      onBack: () => {},
    })
  );

  assert.ok(html.includes("Chuẩn bị phỏng vấn với Evi"));
  assert.ok(html.includes("1/2"));
  assert.ok(html.includes("Tôi xác nhận chuẩn bị câu hỏi trên phần kho hiện sẵn sàng"));
  assert.ok(html.includes("Bắt đầu chuẩn bị với Evi"));
});

test("E4-U3: ToolTimeline renders real sequence, status, and clickable source keys", () => {
  const html = renderToStaticMarkup(
    createElement(ToolTimeline, {
      events: [
        {
          seq: 1,
          tool: "read_evidence",
          status: "OK",
          resultCount: 2,
          elapsedMs: 14,
          sourceKeys: ["src-1", "src-2"],
        },
      ],
    })
  );

  assert.ok(html.includes("#1"));
  assert.ok(html.includes("Đọc bằng chứng ban đầu"));
  assert.ok(html.includes("src-1"));
  assert.ok(html.includes("14 ms"));
});

test("E4-U4: InterviewGuide source module does not reference student endpoints", async () => {
  const fs = await import("node:fs/promises");
  const code = await fs.readFile(new URL("../src/evi/employer/InterviewGuide.jsx", import.meta.url), "utf8");
  assert.ok(!code.includes("/student/"));
  assert.ok(typeof InterviewGuide === "function");
});
