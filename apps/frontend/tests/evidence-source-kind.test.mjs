import assert from "node:assert/strict";
import { after, before, test } from "node:test";
import { fileURLToPath } from "node:url";
import { createElement } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { createServer } from "vite";
import { evidenceCoverage } from "../src/matching/evidenceCoverage.js";

let server, Evidence, EvidenceResults, purposeLabel;
before(async () => {
  server = await createServer({
    configFile: fileURLToPath(new URL("../vite.config.js", import.meta.url)),
    server: { middlewareMode: true, hmr: false, watch: null },
    appType: "custom",
  });
  ({ Evidence, EvidenceResults, purposeLabel } = await server.ssrLoadModule("/matching/EvidenceResults.jsx"));
});
after(async () => { await server?.close(); });

for (const [sourceKind, expected] of [
  ["application", "Mã ứng dụng"],
  ["test", "Mã kiểm thử"],
  ["configuration", "Cấu hình"],
  ["test_configuration", "Cấu hình kiểm thử"],
  [undefined, "AST_METHOD"],
  ["unknown_kind", "AST_METHOD"],
]) {
  test(`evidence source label for ${sourceKind ?? "legacy rows"}`, () => {
    const sourceUrl = "https://github.com/example/demo/blob/abcdef/sample.java#L2-L2";
    const hit = {
      file_path: "sample.java", start_line: 2, end_line: 2, code_snippet: "return x;",
      chunk_type: "AST_METHOD", source_url: sourceUrl,
    };
    if (sourceKind !== undefined) hit.source_kind = sourceKind;
    const html = renderToStaticMarkup(createElement(Evidence, { hit, initiallyOpen: true }));
    assert.ok(html.includes(`<span class="meta-pill">${expected}</span>`));
    assert.ok(html.includes(`href="${sourceUrl}"`));
  });
}

test("evidence without either metadata field still renders its filename", () => {
  const html = renderToStaticMarkup(createElement(Evidence, {
    hit: { file_path: "sample.java" }, initiallyOpen: false,
  }));
  assert.ok(html.includes("sample.java"));
  assert.ok(!html.includes('class="meta-pill"'));
});

test("technology presence can be shown alongside unverified query optimization", () => {
  assert.match(purposeLabel({ evidence_level: "technology_only", query_intent: "optimization" }), /chưa xác nhận việc tối ưu truy vấn/);
  assert.equal(purposeLabel({}), null);
});

test("application evidence links the method and its module's Boot entry separately", () => {
  const base = "https://github.com/demo/project/blob/abcdef/src/main/java/";
  const html = renderToStaticMarkup(createElement(Evidence, { initiallyOpen: true, hit: {
    file_path: "AppService.java", start_line: 8, end_line: 14, source_url: base + "AppService.java#L8-L14",
    evidence_role: "implementation", framework_anchor: { file_path: "Main.java", start_line: 4,
      source_url: base + "Main.java#L4-L5" },
  } }));
  assert.match(html, /Đoạn xử lý/);
  assert.ok(html.includes(base + "AppService.java#L8-L14") && html.includes(base + "Main.java#L4-L5"));
});

test("shows the verified operation for API contracts, PostgreSQL writes and a Thymeleaf form", () => {
  for (const [intent, expected] of [
    ["api_contracts", "yêu cầu và phản hồi"], ["idempotent_insert", "bỏ qua bản ghi trùng"],
    ["login_form", "biểu mẫu đăng nhập"], ["jsonb_mapping", "cột PostgreSQL kiểu JSONB"],
  ]) {
    assert.ok(purposeLabel({ evidence_level: "intent_match", query_intent: intent }).includes(expected));
    assert.ok(purposeLabel({ evidence_level: "technology_only", query_intent: intent }).includes("chưa xác nhận"));
  }
});

test("counts each alternative group once per priority and only confirms concrete actions", () => {
  const implemented = { query_intent: "testing", evidence_level: "intent_match", evidence: [{}] };
  const technology = { ...implemented, query_intent: "technology" };
  const weakAction = { ...implemented, evidence: [{ technology_only: true }] };
  const missing = { ...implemented, evidence_level: "none", evidence: [] };
  const alternative_group = "test-framework";
  const mandatory = { importance: "MANDATORY", alternative_group };
  const preferred = { importance: "PREFERRED", alternative_group };

  assert.deepEqual(evidenceCoverage({ skills_assessment: [
    { ...technology, ...mandatory }, { ...missing, ...mandatory },
    { ...implemented, ...preferred }, { ...implemented, ...preferred },
    { ...weakAction, importance: "MANDATORY" },
    { importance: "PREFERRED", evidence_code_chunk: {} },
    { ...missing, importance: "PREFERRED" },
  ] }), { technologyCovered: 4, technologyTotal: 5, actionCovered: 1, actionTotal: 4 });
});

test("renders separate coverage counts and explains a technology-only JD", () => {
  const detection = { importance: "MANDATORY", query_intent: "technology", evidence_level: "intent_match", evidence: [{}] };
  const renderRanking = (skills) => renderToStaticMarkup(createElement(EvidenceResults, {
    run: { skills: [], ranking: [{ id: "example", coverage_score: 100, skills_assessment: skills }] },
  }));
  const withAction = renderRanking([detection, { ...detection, query_intent: "testing" }]);
  assert.match(withAction, /Bằng chứng công nghệ<\/dt><dd><strong>2\/2<\/strong>/);
  assert.match(withAction, /Bằng chứng đúng thao tác<\/dt><dd><strong>1\/1<\/strong>/);
  assert.match(renderRanking([detection]), /Bằng chứng đúng thao tác<\/dt><dd>JD chưa nêu thao tác cụ thể/);
});

test("shows the halved score and a warning only when every mandatory skill is missing", () => {
  const render = (candidate) => renderToStaticMarkup(createElement(EvidenceResults, {
    run: { skills: [], ranking: [{ id: "example", rank: 1, skills_assessment: [], ...candidate }] },
  }));
  const penalized = render({ coverage_score: 30, ranking_score: 15, mandatory_missing: true });
  assert.match(penalized, /rank-cov-val">15%/);
  assert.match(penalized, /Thiếu toàn bộ kỹ năng bắt buộc\.<\/strong> Điểm đã giảm 50%, từ 30% còn 15%/);
  assert.doesNotMatch(render({ coverage_score: 85, ranking_score: 85, mandatory_missing: false }), /missing-mandatory/);
});
