import { chromium } from "playwright-core";
import assert from "node:assert/strict";
const web = process.env.RECRUITMENT_TEST_URL || "http://127.0.0.1:8084";
const browser = await chromium.launch({
  channel: "chrome",
  headless: true,
  args: ["--disable-gpu", "--renderer-process-limit=2"],
});
const jobTitle = "Frontend Flow " + Date.now();
const studentName = "Sinh viên " + Date.now();
const repo = "https://github.com/spring-guides/gs-rest-service";
const errors = [];
try {
  const employerContext = await browser.newContext({ viewport: { width: 1360, height: 900 } });
  const studentContext = await browser.newContext({ viewport: { width: 430, height: 850 } });
  const employer = await employerContext.newPage();
  const student = await studentContext.newPage();
  for (const page of [employer, student]) {
    page.on("pageerror", (error) => errors.push(error.message));
    page.setDefaultTimeout(15000);
    await page.goto(web);
    await page.getByRole("link", { name: "Đăng nhập", exact: true }).click();
  }

  await employer.getByLabel("Email", { exact: true }).fill(process.env.RECRUITMENT_QA_EMPLOYER_EMAIL);
  await employer.getByLabel("Mật khẩu", { exact: true }).fill(process.env.RECRUITMENT_QA_EMPLOYER_PASSWORD);
  await employer.getByRole("button", { name: "Đăng nhập", exact: true }).click();
  await employer.locator(".topbar-right").getByRole("button", { name: "Thêm công việc" }).click();
  await employer.getByLabel("Tiêu đề vị trí").fill(jobTitle);
  await employer.getByLabel("Hạn tiếp nhận").fill(new Date(Date.now() + 14 * 86400_000).toISOString().slice(0, 10));
  await employer.getByLabel("Địa điểm").fill("TP.HCM");
  await employer.getByLabel("Hình thức làm việc").selectOption("HYBRID");
  await employer.getByPlaceholder(/Dán mô tả công việc chi tiết/).fill(
    "Dự án dùng Java và Spring Boot để xây dựng REST API theo mô hình web. " +
    "Ứng viên sẽ hỗ trợ phát triển các chức năng nghiệp vụ, viết bài kiểm thử, đọc mã nguồn và ghi nhận phản hồi. ".repeat(6));
  await employer.getByRole("button", { name: "Lưu JD", exact: true }).click();
  await employer.getByRole("button", { name: "Tiếp tục duyệt kỹ năng" }).click();
  await employer.getByRole("button", { name: "Trích xuất bằng AI" }).click();
  await employer.getByRole("button", { name: /Xác nhận kỹ năng/ }).click({ timeout: 65000 });
  await employer.getByRole("button", { name: "Đăng tuyển", exact: true }).click({ timeout: 65000 });
  await employer.getByText("Đã đăng", { exact: true }).waitFor();
  await employer.getByRole("button", { name: "Xem hồ sơ ứng tuyển" }).click();

  async function apply(student) {
    await student.getByRole("button", { name: "Đăng ký sinh viên" }).click();
    await student.getByLabel("Họ tên", { exact: true }).fill(studentName);
    await student.getByLabel("Email", { exact: true }).fill("ui-" + Date.now() + "@example.test");
    await student.getByLabel("Mật khẩu", { exact: true }).fill("Local-Student-Test-Password!");
    await student.getByRole("button", { name: "Tạo tài khoản" }).click();
    await student.getByRole("button", { name: "Hồ sơ", exact: true }).click();
    await student.getByLabel(/Repository GitHub công khai/).fill(repo);
    await student.getByRole("button", { name: "Lưu hồ sơ", exact: true }).click();
    await student.getByText("Đã lưu hồ sơ.", { exact: true }).waitFor();
    await student.getByRole("button", { name: "Việc làm", exact: true }).click();
    await student.getByLabel("Chức danh hoặc doanh nghiệp", { exact: true }).fill(jobTitle);
    await student.getByRole("button", { name: "Tìm việc", exact: true }).click();
    await student.getByRole("article").filter({ hasText: jobTitle }).getByRole("button", { name: "Xem chi tiết" }).click();
    await student.getByRole("checkbox", { name: "spring-guides/gs-rest-service" }).check();
    await student.getByRole("button", { name: "Xem trước hồ sơ" }).click();
    await student.getByRole("button", { name: "Xác nhận ứng tuyển" }).click({ timeout: 50000 });
    await student.getByRole("heading", { name: "Đơn đã nộp" }).waitFor();
    await student.getByText(jobTitle, {exact:true}).first().waitFor();
  }
  await apply(student);
  const button = employer.getByRole("button", { name: "Đối sánh " + studentName, exact: true });
  await button.waitFor();
  await employer.waitForFunction((name) => [...document.querySelectorAll("button")]
    .some((b) => b.textContent.trim() === name && !b.disabled), "Đối sánh " + studentName, { timeout: 240000 });
  // Reload after submission but before the browser processes its first status.
  const progressUrl = /\/matching\/tasks\/[^/]+\/status$/;
  const polling = employer.waitForRequest(progressUrl);
  await employer.route(progressUrl, route => route.abort("aborted"), { times: 1 });
  const submissions = [];
  employer.on("request", req => {
    if (req.url().endsWith("/evaluate")) submissions.push(req.url());
  });
  await button.click();
  const firstPoll = await polling;
  const resumed = employer.waitForRequest(firstPoll.url());
  await employer.reload();
  await resumed;
  const name = employer.locator(".rank-person-name").filter({hasText: studentName});
  await name.waitFor({timeout:120000});
  assert.equal(submissions.length, 1);
  console.log("Matched on screen");
  await employer.reload();
  await employer.getByRole("row").filter({hasText:jobTitle}).getByRole("button",{name:"Mở",exact:true}).click();
  await name.waitFor();
  console.log("Reload recovered results");
  const secondContext = await browser.newContext();
  const namesake = await secondContext.newPage();
  await namesake.goto(web);
  await namesake.getByRole("link", { name: "Đăng nhập", exact: true }).click();
  await apply(namesake);
  await employer.locator(".sidebar-link").filter({ hasText: "Tổng quan" }).click();
  const sameName = employer.locator(".activity-item").filter({ hasText: studentName });
  await sameName.nth(1).waitFor();
  assert.equal(await sameName.filter({ hasText: "Độ phủ" }).count(), 1);
  console.log("PASS · Two identical names, only the assessed applicant has coverage.");
  namesake.once("dialog", dialog => dialog.accept());
  await namesake.getByRole("button", { name: "Rút hồ sơ" }).click();
  await namesake.getByText(/Đã rút/).first().waitFor();
  await sameName.filter({ hasText: "Đã rút" }).first().waitFor();
  await secondContext.close();
  await employer.locator(".sidebar-link").filter({ hasText: "Kết quả đối sánh" }).click();
  await name.click();
  const detail = employer.locator(".ev-candidate-title").filter({ hasText: studentName });
  await detail.waitFor();
  student.once("dialog", dialog => dialog.accept());
  await student.getByRole("button",{name:"Rút hồ sơ"}).click();
  await student.getByText(/Đã rút/).first().waitFor();
  await detail.waitFor({ state: "hidden", timeout: 12000 });
  await employer.getByRole("heading", { name: "Kết quả đối sánh", exact: true }).last().waitFor();
  assert.equal(await name.count(), 0);
  assert.deepEqual(errors, []);
  console.log("PASS withdrawal reflected on employer screen");
} finally { await browser.close(); }

