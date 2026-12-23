import { createRequire } from "node:module";
import { readFileSync } from "node:fs";
const require = createRequire("D:/jd-evidence-matching/tmp/recruitment-browser/");
const { chromium } = require("playwright-core");
const [jdFile, outDir, paceArg] = process.argv.slice(2);
const pace = Number(paceArg);
const base = "http://127.0.0.1:8095";
const browser = await chromium.launch({ headless: true, channel: "chrome" });

const paper = await browser.newPage();
const text = readFileSync(jdFile, "utf8").replace(/^\uFEFF/, "");
await paper.setContent(`<body style="font:14px/1.6 Arial;white-space:pre-wrap;margin:40px"></body>`);
await paper.evaluate((t) => { document.body.textContent = t; }, text);
await paper.pdf({ path: outDir + "/JD Backend Java.pdf", format: "A4" });
await paper.close();

const size = { width: 1280, height: 720 };
const context = await browser.newContext({ viewport: size, recordVideo: { dir: outDir, size }, locale: "vi-VN" });
const page = await context.newPage();
page.setDefaultTimeout(Number(process.env.WAIT || 60000));
let shot = 0;
process.on("uncaughtException", async (e) => { console.log(String(e.message).slice(0, 400)); await page.screenshot({ path: outDir + "/fail.png" }).catch(() => {}); console.log((await page.innerText("body").catch(() => "")).slice(0, 600)); process.exit(1); });
const began = Date.now();
async function say(caption, seconds = 6) {
  await page.evaluate((t) => {
    let bar = document.getElementById("demo-caption");
    if (!bar) {
      bar = document.createElement("div"); bar.id = "demo-caption";
      bar.style.cssText = "position:fixed;left:50%;bottom:18px;transform:translateX(-50%);z-index:99999;max-width:1080px;padding:10px 20px;border-radius:10px;background:rgba(12,18,32,.92);color:#fff;font:600 18px/1.45 Arial;text-align:center;pointer-events:none";
      document.body.append(bar);
    }
    bar.textContent = t;
  }, caption);
  await page.waitForTimeout(seconds * 1000 * pace);
  await page.screenshot({ path: `${outDir}/s${String(++shot).padStart(2, "0")}.png` });
  console.log(shot, Math.round((Date.now() - began) / 1000) + "s", caption);
}
const button = (name, scope = page) => scope.getByRole("button", { name });
const show = async (locator) => { await locator.scrollIntoViewIfNeeded(); await locator.evaluate((e) => e.scrollIntoView({ block: "center", behavior: "smooth" })); await page.waitForTimeout(700); };
const labels = { skills: "Duyệt kỹ năng", candidates: "Ứng viên & Repo" };
const tab = (id) => page.locator(".sidebar-link").filter({ hasText: labels[id] }).click();

await page.goto(base + "/workspace.html");
await page.locator("#auth-email").waitFor();
await say("Code Evidence: đối sánh JD với bằng chứng trong mã nguồn GitHub. Môi trường thử nghiệm, dữ liệu mẫu.", 7);
await page.locator("#auth-email").pressSequentially(process.env.BENCH_EMAIL, { delay: 40 });
await page.locator("#auth-pass").fill(process.env.BENCH_PASSWORD);
await say("FR1. Nhà tuyển dụng đăng nhập.", 4);
await page.locator(".auth-submit").click();
await button("Thêm công việc").waitFor();
await say("Màn hình tổng quan các vị trí tuyển dụng.", 5);
await button("Thêm công việc").click();
await page.waitForTimeout(800);
await page.getByLabel("Tiêu đề vị trí").fill("Backend Developer Fresher (Java Spring Boot)");
await page.getByLabel("Cấp bậc").selectOption("FRESHER");
await show(button("Chọn tệp JD"));
await say("FR1. Tải JD lên từ tệp PDF.", 5);
const start = Date.now();
await page.locator('input[aria-label="Chọn tệp JD"]').setInputFiles(outDir + "/JD Backend Java.pdf");
await page.getByText("Đã nạp tệp").waitFor();
const uploadMs = Date.now() - start;
await say(`Nội dung PDF hiện ra sau ${(uploadMs / 1000).toFixed(2)} giây. Cam kết là không quá 2 giây.`, 8);
const saveButton = page.locator("#workspace-panel-jd button[type=submit]");
await show(saveButton);
await saveButton.click();
await Promise.race([page.getByText("Lưu với tiêu đề trùng").waitFor().catch(() => {}), page.getByRole("button", { name: "Cập nhật JD" }).waitFor()]);
if (await page.getByText("Lưu với tiêu đề trùng").isVisible()) { await page.getByText("Lưu với tiêu đề trùng").click(); await page.getByRole("button", { name: "Cập nhật JD" }).waitFor(); }
await say("JD đã được lưu dưới dạng bản nháp.", 4);
await tab("skills");
const extract = page.locator("#workspace-panel-skills").getByRole("button", { name: /Trích xuất bằng AI|Tải lại đề xuất/ }).first();
await page.waitForTimeout(1500);
if (await page.locator(".sr-row").count() === 0 && await extract.isVisible()) await extract.click();
await say("FR2. Hệ thống phân tích JD và đề xuất kỹ năng.", 2);
await page.locator(".sr-row").first().waitFor();
await say("FR2. Kỹ năng được chia thành bắt buộc và ưu tiên. Công nghệ chưa chấm được liệt kê riêng.", 9);
const security = page.locator(".sr-row").filter({ hasText: "Spring Security" }).first();
if (await security.count()) { await show(security); await security.click(); }
await say("FR2. Bấm vào kỹ năng để xem câu nguồn trong JD.", 8);
const approve = button("Xác nhận kỹ năng →");
await show(approve);
await say("Nhà tuyển dụng rà soát rồi xác nhận danh sách.", 5);
await approve.click();
await page.waitForTimeout(2500);
await tab("candidates");
for (const [name, url, caption] of [
  ["Ứng viên A", "https://github.com/devdcores/BookStoreApp-Distributed-Application", "FR3. Thêm ứng viên A với một repo Java công khai."],
  ["Ứng viên B", "https://github.com/devias-io/material-kit-react", "FR3. Thêm ứng viên B với một repo React."],
  ["Ứng viên C", "https://github.com/mrdon/flask", "FR3. Thử nộp một repo fork."]]) {
  if (!await page.getByPlaceholder("Nguyễn Văn A").isVisible()) await page.getByText("Thêm ứng viên thủ công").click();
  await show(page.getByPlaceholder("Nguyễn Văn A"));
  await page.getByPlaceholder("Nguyễn Văn A").fill(name);
  await page.getByPlaceholder("https://github.com/owner/repo").fill(url);
  await say(caption, 5);
  await button("Nạp hồ sơ và lập chỉ mục").click();
  await page.getByText(name, { exact: true }).first().waitFor();
}
const rejected = page.getByText("Chỉ nhận repository gốc, không nhận fork.").first();
await rejected.waitFor();
await show(rejected);
await say("FR3. Repo fork bị từ chối kèm lý do. Hai repo đã lập chỉ mục trước đó được dùng lại từ cache.", 9);
for (const name of ["Ứng viên A", "Ứng viên B"]) {
  await tab("candidates");
  await page.waitForTimeout(1200);
  const evaluate = page.locator(".btn-evaluate:has-text('Đối sánh')").and(page.locator(`xpath=//*[text()='${name}']/ancestor::*[.//button[contains(@class,'btn-evaluate')]][1]//button[contains(@class,'btn-evaluate')]`)).first();
  await show(evaluate);
  await say(`FR4. Đối sánh ${name} với JD.`, 4);
  await evaluate.click();
  await page.locator(".ev-container").filter({ hasText: name }).first().waitFor();
  await say(`FR4. Kết quả của ${name}.`, 5);
  await page.waitForTimeout(1500 * pace);
}
await page.locator(".rank-row, .ev-back-btn").first().waitFor();
if (await page.locator(".ev-back-btn").isVisible()) await page.locator(".ev-back-btn").click();
await show(page.locator(".rank-row").first());
await say("FR4. Bảng xếp hạng dùng trọng số 70% bắt buộc và 30% ưu tiên.", 9);
const warning = page.locator(".missing-mandatory").first();
await warning.waitFor();
await show(warning);
await say("FR4. Ứng viên B không có kỹ năng bắt buộc nào nên bị giảm 50% điểm và có cảnh báo.", 10);
await page.locator(".rank-row").first().click();
await page.locator(".ev-skill-rail").waitFor();
await say("FR5. Mở ứng viên A để xem bằng chứng theo từng kỹ năng.", 8);
const skill = page.locator(".ev-skill-rail button").filter({ hasText: "Spring Security" }).first();
if (await skill.count()) await skill.click();
await page.waitForTimeout(800);
await say("FR5. Mỗi đoạn mã có tên tệp, khoảng dòng và liên kết tới đúng commit.", 9);
const explain = page.locator(".ai-disclosure-trigger").first();
await show(explain);
await explain.click();
await page.locator(".ai-disclosure-body").waitFor();
await page.locator(".ai-skeleton").waitFor({ state: "detached" });
await show(page.locator(".ai-disclosure-body"));
await say("FR5. Phần giải thích tiếng Việt, mỗi nhận định đều dẫn về đoạn mã.", 12);
const link = await page.locator("a.ev-tool-link[href^='https://github.com/']").first().getAttribute("href");
await page.goto(link);
await page.waitForTimeout(3000);
await say("Mở liên kết trên GitHub để kiểm tra đúng dòng mã ở đúng commit.", 9);
await say("Kết quả chỉ mô tả mã trong repo đã xét. Quyết định tuyển dụng thuộc về con người.", 8);
await context.close();
console.log("video", await page.video().path());
await browser.close();
