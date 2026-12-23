import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";
import { after, before, test } from "node:test";
import { fileURLToPath } from "node:url";
import { createElement } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { createServer } from "vite";

let server, PracticeSetup, PracticeRoom, PracticeSummary, LearningPathView;

before(async () => {
  server = await createServer({
    configFile: fileURLToPath(new URL("../vite.config.js", import.meta.url)),
    server: { middlewareMode: true, hmr: false, watch: null },
    appType: "custom",
  });
  ({ PracticeSetup } = await server.ssrLoadModule("/evi/student/PracticeSetup.jsx"));
  ({ PracticeRoom } = await server.ssrLoadModule("/evi/student/PracticeRoom.jsx"));
  ({ PracticeSummary } = await server.ssrLoadModule("/evi/student/PracticeSummary.jsx"));
  ({ LearningPathView } = await server.ssrLoadModule("/evi/student/LearningPath.jsx"));
});

test("Learning history shows dated previous assessment and verified transfer in both summaries", () => {
  const progress = {previous_status:"Cần hiểu thêm",previous_date:"2026-12-08",transferred:true,review_in_days:14};
  for (const summary of [
    {concepts:[{skillName:"Java",conceptId:"x",level:"UNDERSTOOD",...progress}]},
    {items:[{skill_name:"Java",status_label:"Đã hiểu",...progress}]}
  ]) {
    const html = renderToStaticMarkup(createElement(PracticeSummary,{summary,events:[]}));
    assert.match(html,/Lần đánh giá gần nhất/);
    assert.match(html,/08\/12\/2026/);
    assert.match(html,/Đã vận dụng trên ví dụ khác/);
    assert.match(html,/14 ngày/);
  }
});

after(async () => {
  await server?.close();
});

test("E5-U1: PracticeSetup renders only mock interviews and requires confirmation on partial repos", () => {
  const html = renderToStaticMarkup(
    createElement(PracticeSetup, {
      application: {
        applicationId: "app-1",
        title: "Java Backend",
        company: "Code Evidence QA",
        repositories: [
          { url: "https://github.com/org/repo-a", sha: "331517b6", status: "COMPLETED" },
          { url: "https://github.com/org/repo-b", sha: "f6670a91", status: "PENDING" },
        ],
      },
      onSessionReady: () => {},
      onBack: () => {},
    })
  );

  assert.doesNotMatch(html, /Có hướng dẫn/);
  assert.match(html, /Phỏng vấn thử/);
  assert.match(html, /Kho sẵn sàng:.*1\/2/);
  assert.match(html, /Tôi xác nhận bắt đầu luyện tập/);
  assert.match(html, /disabled=""/);
});

test("E5-U2: PracticeRoom shows one active question, hides all intermediate feedback, and never leaks HR fields", () => {
  const baseSession = {
    sessionId: "sv-sess-1",
    applicationId: "app-1",
    status: "ACTIVE",
    practiceMode: "MOCK",
    durationMinutes: 10,
    language: "vi",
    version: 2,
    skills: [{ skillKey: "sk-1", skillName: "Java" }],
    cards: [
      {
        id: "c-old",
        skillKey: "sk-1",
        skillName: "Java",
        question: "OLD_CARD_SHOULD_NOT_RENDER",
        evidenceLevel: "intent_match",
        sourceKeys: ["src-1"],
        minutes: 3,
      },
      {
        id: "c-cur",
        skillKey: "sk-1",
        skillName: "Java",
        question: "ACTIVE_QUESTION_ONLY_THIS_ONE",
        purpose: "Giải thích @RequestParam",
        evidenceLevel: "intent_match",
        sourceKeys: ["src-1"],
        minutes: 4,
        interviewerNote: "LEAK_HR_NOTE",
        listeningPoints: ["LEAK_LISTEN"],
        followUpHint: "LEAK_FOLLOWUP",
      },
    ],
    latestFeedback: {
      clear_points: ["Bạn đã nêu đúng defaultValue=\"World\""],
      code_verified: ["GreetingController.java dòng 16 xác nhận @RequestParam"],
      gaps: ["Chưa nhắc trường hợp chuỗi rỗng"],
      practice_tip: "Bổ sung ví dụ kiểm thử với RestTestClient",
      source_keys: ["src-1"],
    },
    events: [],
  };

  const guidedHtml = renderToStaticMarkup(
    createElement(PracticeRoom, {
      applicationId: "app-1",
      initialSession: baseSession,
      onBack: () => {},
      onRestart: () => {},
      onDeleted: () => {},
    })
  );

  assert.match(guidedHtml, /ACTIVE_QUESTION_ONLY_THIS_ONE/);
  assert.doesNotMatch(guidedHtml, /OLD_CARD_SHOULD_NOT_RENDER/);
  assert.doesNotMatch(guidedHtml, /Đã giải thích rõ/);
  assert.doesNotMatch(guidedHtml, /Mã nguồn xác nhận/);
  assert.doesNotMatch(guidedHtml, /Gợi ý bổ sung/);
  assert.doesNotMatch(guidedHtml, /LEAK_HR_NOTE/);
  assert.doesNotMatch(guidedHtml, /LEAK_LISTEN/);
  assert.doesNotMatch(guidedHtml, /LEAK_FOLLOWUP/);
  assert.doesNotMatch(guidedHtml, /totalScore|evaluationId|organizationId/);

  const mockHtml = renderToStaticMarkup(
    createElement(PracticeRoom, {
      applicationId: "app-1",
      initialSession: { ...baseSession, practiceMode: "MOCK" },
      onBack: () => {},
      onRestart: () => {},
      onDeleted: () => {},
    })
  );

  assert.doesNotMatch(mockHtml, /Đã giải thích rõ/);
  assert.match(mockHtml, /kết thúc buổi phỏng vấn/);
});

test("Completed sessions show only the report, even with a leftover active card", () => {
  for (const summary of [
    { headline: "Chưa có dữ liệu trả lời để tổng kết mức độ hiểu.",
      unverified_notes: ["Bạn chưa gửi câu trả lời nào được đánh giá trước khi kết thúc phiên."] },
    { items: [{skill_name:"Spring Boot",status_label:"Cần hiểu thêm",source_keys:["src-8"]}] },
    null,
  ]) {
    const html = renderToStaticMarkup(createElement(PracticeRoom, {
      initialCapabilities: {nativeUrl:"ws://localhost/live"},
      initialSession: {sessionId:"example",status:"COMPLETED",practiceMode:"MOCK",summary,
        cards:[{question:"Câu hỏi cũ",sourceKeys:["src-1"]}],events:[{seq:1}]},
    }));
    assert.match(html,/practice-report/);
    assert.doesNotMatch(html,/Câu hỏi cũ|evi-practice-grid|evi-mobile-tabs|evi-topbar/);
    if (summary?.items) { assert.match(html,/Xem mã/); assert.doesNotMatch(html,/src-8/); }
    else assert.doesNotMatch(html,/Nhật ký công cụ|Lưu ý khi xem kết quả/);
    if (summary?.headline) assert.match(html,/Chưa ghi nhận câu trả lời/);
  }
});

test("E5-U3: PracticeSummary renders headline, skill items, and restart/delete controls", () => {
  const html = renderToStaticMarkup(
    createElement(PracticeSummary, {
      summary: {
        headline: "Tổng kết luyện tập Spring Boot",
        items: [
          {
            skill_name: "Java",
            status_label: "Đủ bằng chứng",
            takeaway: "Giải thích tốt GreetingController",
            next_step: "Ôn thêm exception handler",
            source_keys: ["src-1"],
          },
        ],
        unverified_notes: ["Chưa kiểm chứng JWT vì kho không có module bảo mật"],
      },
      busy: false,
      onSelectSource: () => {},
      onRestart: () => {},
      onDelete: () => {},
      onBack: () => {},
    })
  );

  assert.match(html, /Tổng kết luyện tập Spring Boot/);
  assert.match(html, /GreetingController/);
  assert.match(html, /Luyện lại \(phiên mới\)/);
  assert.match(html, /Xóa phiên/);
});

test("E5-U4: Student practice modules contain zero /enterprise/ endpoints or employer imports", () => {
  const dir = fileURLToPath(new URL("../src/evi/student", import.meta.url));
  const files = fs.readdirSync(dir).filter((f) => f.endsWith(".js") || f.endsWith(".jsx"));
  assert.ok(files.length >= 3);
  for (const file of files) {
    const src = fs.readFileSync(path.join(dir, file), "utf8");
    assert.doesNotMatch(src, /\/enterprise\/|enterprise\/|employer\//i, `${file} must stay isolated from enterprise APIs`);
  }
});

test("E83-U1 & E84-U1: PracticeRoom renders server activeCardId, without stale hints or feedback", () => {
  const html = renderToStaticMarkup(
    createElement(PracticeRoom, {
      applicationId: "app-1",
      initialSession: {
        sessionId: "sv-e83",
        applicationId: "app-1",
        status: "ACTIVE",
        practiceMode: "MOCK",
        durationMinutes: 10,
        language: "vi",
        version: 4,
        activeCardId: "c-2",
        skills: [{ skillKey: "sk-1", skillName: "REST API" }],
        cards: [
          { id: "c-1", skillKey: "sk-1", skillName: "REST API", question: "Q1_DONE", evidenceLevel: "intent_match", sourceKeys: ["src-1"], minutes: 3 },
          { id: "c-2", skillKey: "sk-1", skillName: "REST API", question: "Q2_SERVER_ACTIVE", evidenceLevel: "intent_match", sourceKeys: ["src-2"], minutes: 3 },
          { id: "c-3", skillKey: "sk-1", skillName: "REST API", question: "Q3_FUTURE_UNANSWERED", evidenceLevel: "intent_match", sourceKeys: ["src-3"], minutes: 3 },
        ],
        latestHint: { card_id: "c-1", hint_text: "STALE_HINT_FROM_CARD_1", source_keys: ["src-1"] },
        latestFeedback: {
          status: "UNAVAILABLE",
          answered_card_id: "c-1",
          answered_question: "Q1_DONE",
          answered_skill_name: "REST API",
          practice_tip: "Hệ thống tạm gián đoạn khi tạo nhận xét.",
          source_keys: ["src-1"],
        },
        events: [],
      },
      onBack: () => {},
      onRestart: () => {},
      onDeleted: () => {},
    })
  );

  assert.match(html, /Q2_SERVER_ACTIVE/);
  assert.doesNotMatch(html, /Q3_FUTURE_UNANSWERED/);
  assert.doesNotMatch(html, /STALE_HINT_FROM_CARD_1/);
  assert.doesNotMatch(html, /Nhận xét câu vừa trả lời/);
  assert.doesNotMatch(html, /Q1_DONE/);
  assert.doesNotMatch(html, /Chưa nhận xét được lượt này/);
});

test("E86-U1: PracticeSetup explains qualitative concept review without numeric scores and supports skill retry", () => {
  const html = renderToStaticMarkup(
    createElement(PracticeSetup, {
      application: { applicationId: "app-1", title: "Java Backend", company: "QA", repositories: [] },
      initialSkillKey: "rev-3-0",
      initialConceptTitle: "Ý nghĩa defaultValue",
      onSessionReady: () => {},
      onBack: () => {},
    })
  );
  assert.match(html, /không chấm điểm số, phần trăm hay xếp loại/);
  assert.match(html, /24 giờ/);
  assert.match(html, /Ý nghĩa defaultValue/);
});

test("E86-U2 & E86-U3: PracticeRoom archives GUIDED rooms, hides hint in MOCK, and PracticeSummary groups concepts", () => {
  const guidedRoom = renderToStaticMarkup(
    createElement(PracticeRoom, {
      applicationId: "app-1",
      initialSession: {
        sessionId: "sv-e86",
        applicationId: "app-1",
        status: "ACTIVE",
        practiceMode: "GUIDED",
        durationMinutes: 10,
        language: "vi",
        version: 3,
        activeCardId: "c-2",
        skills: [{ skillKey: "rev-3-0", skillName: "REST API" }],
        cards: [{ id: "c-2", skillKey: "rev-3-0", skillName: "REST API", question: "Q2?", evidenceLevel: "intent_match", sourceKeys: ["src-1"], minutes: 3 }],
        latestReview: {
          reviewStatus: "READY",
          answered_card_id: "c-1",
          answered_question: "Q1?",
          answered_skill_name: "REST API",
          concepts: [
            {
              conceptId: "spring.request_param_default",
              title: "Ý nghĩa defaultValue",
              skillName: "REST API",
              level: "PARTIAL",
              displayLabel: "Cần hiểu thêm",
              supportLabel: "Độc lập",
              evidenceLevel: "intent_match",
              answerEvidence: "World",
              correctPart: "Đoán đúng World",
              missingPart: "Chưa giải thích vai trò defaultValue",
              sourceKeys: ["src-1"],
            },
          ],
        },
        events: [],
      },
      onBack: () => {},
      onRestart: () => {},
      onDeleted: () => {},
    })
  );
  assert.doesNotMatch(guidedRoom, /Nhận xét câu vừa trả lời/);
  assert.doesNotMatch(guidedRoom, /Ý nghĩa defaultValue/);
  assert.doesNotMatch(guidedRoom, /Cần hiểu thêm/);
  assert.doesNotMatch(guidedRoom, /Đoán đúng World/);
  assert.doesNotMatch(guidedRoom, /Xin gợi ý|Gửi câu trả lời/);
  assert.match(guidedRoom, /Phiên cũ đã ngừng/);

  const mockRoom = renderToStaticMarkup(
    createElement(PracticeRoom, {
      applicationId: "app-1",
      initialSession: {
        sessionId: "sv-mock",
        applicationId: "app-1",
        status: "ACTIVE",
        practiceMode: "MOCK",
        durationMinutes: 10,
        language: "vi",
        version: 2,
        activeCardId: "c-1",
        skills: [{ skillKey: "rev-3-0", skillName: "REST API" }],
        cards: [{ id: "c-1", skillKey: "rev-3-0", skillName: "REST API", question: "Q1?", evidenceLevel: "intent_match", sourceKeys: ["src-1"], minutes: 3 }],
        events: [],
      },
      onBack: () => {},
      onRestart: () => {},
      onDeleted: () => {},
    })
  );
  assert.doesNotMatch(mockRoom, /Xin gợi ý/);
  assert.doesNotMatch(mockRoom, /Nhận xét câu vừa trả lời/);

  const summaryHtml = renderToStaticMarkup(
    createElement(PracticeSummary, {
      summary: {
        headline: "Tổng kết 1 ý kiến thức",
        concepts: [
          {
            conceptId: "jwt.sign",
            title: "Phân biệt ký và mã hóa JWT",
            skillKey: "rev-3-1",
            skillName: "JWT",
            level: "MISCONCEPTION",
            displayLabel: "Đang hiểu sai",
            journey: "Chưa đủ dữ liệu → Đang hiểu sai",
            contradiction: "Nhầm signWith với mã hóa bí mật",
            supportLabel: "Độc lập",
            evidenceLevel: "intent_match",
            answerExcerpt: "signWith giấu payload",
            sourceKeys: ["src-2"],
          },
        ],
        next_practice: [
          { conceptId: "jwt.sign", skillKey: "rev-3-1", skillName: "JWT", title: "Phân biệt ký và mã hóa JWT", displayLabel: "Đang hiểu sai", prompt: "Thử lại phân biệt JWS và JWE" },
        ],
      },
      busy: false,
      onSelectSource: () => {},
      onRestart: () => {},
      onDelete: () => {},
      onBack: () => {},
    })
  );
  assert.match(summaryHtml, /Phân biệt ký và mã hóa JWT/);
  assert.match(summaryHtml, /Đang hiểu sai/);
  assert.match(summaryHtml, /Luyện lại ý này/);
  assert.doesNotMatch(summaryHtml, /listeningPoints|totalScore|%/);
});

test("Practice answers share one question and speaker across text and voice tabs", () => {
  const initialSession = {
    sessionId: "voice-tabs", status: "ACTIVE", practiceMode: "MOCK",
    cards: [{ id: "q1", question: "Câu duy nhất?", skillName: "Java", minutes: 3 }],
  };
  function render(voiceEnabled) {
    return renderToStaticMarkup(createElement(PracticeRoom, {
      initialSession, initialCapabilities: {voiceEnabled},
    }));
  }
  const html = render(true);
  assert.equal(html.split("Câu duy nhất?").length, 2);
  assert.equal(html.split('class="practice-speaker"').length, 2);
  assert.match(html, /aria-label="Cách trả lời"/);
  assert.match(html, /Nhập chữ/);
  assert.match(html, /Giọng nói/);
  assert.match(html, /Xác nhận quyền micro/);
  assert.doesNotMatch(html, /evi-voice-disclosure|evi-subtitle-box/);
  assert.doesNotMatch(render(false), /practice-speaker|practice-modes|Xác nhận quyền micro/);
});

test("Learning path shows what comes next, why, and lets the student reject or turn off the memory", () => {
  const path = {
    enabled: true,
    next: [{ skillName: "JWT", reason: "Kiểm tra lại phần còn vướng", topic: "Thu hồi token" }],
    skills: [{ skillName: "JWT", topics: [{ sessionId: "s", conceptId: "g-1", title: "Thu hồi token", level: "PARTIAL",
      label: "Có điểm cần xem lại", note: "Token vẫn dùng được tới khi hết hạn.", transferred: false,
      assessedOn: "2026-12-20", dueOn: "2026-12-21" }] }],
    untried: ["Docker"], excluded: [{ sessionId: "s2", conceptId: "", title: "", skillName: "java" }],
  };
  const html = renderToStaticMarkup(createElement(LearningPathView, { path }));
  assert.match(html, /Kiểm tra lại phần còn vướng: Thu hồi token/);
  assert.match(html, /21\/12\/2026/);
  assert.match(html, /Nhận xét này chưa đúng/);
  assert.match(html, /Khôi phục/);
  assert.match(html, /Chưa luyện: Docker/);
  const off = renderToStaticMarkup(createElement(LearningPathView, { path: { ...path, enabled: false } }));
  assert.doesNotMatch(off, /Buổi tới Evi ưu tiên hỏi lại/);
});
