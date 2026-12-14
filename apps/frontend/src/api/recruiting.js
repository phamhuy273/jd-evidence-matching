import { api, upload } from "./matching.js";

export const jobs = {
  list: () => api("jobs"),
  capabilities: () => api("jobs/skill-capabilities"),
  get: (id) => api("jobs/" + id),
  save: (id, body) => api(id ? "jobs/" + id : "jobs", body, id ? "PUT" : "POST"),
  upload: (file) => upload("jobs/document", file),
  extract: (id, refresh = false) => api("jobs/" + id + "/skills/extract" + (refresh ? "?refresh=true" : ""), {}),
  approve: (id, revision, skills) => api("jobs/" + id + "/skills", { revision, skills }, "PUT"),
};

export const recruiting = {
  candidates: (job) => api("enterprise/jobs/" + job + "/candidates"),
  addCandidate: (job, body) => api("enterprise/jobs/" + job + "/candidates", body),
  retry: (repo) => api("enterprise/repositories/" + repo + "/retry", {}),
  evaluate: (job, candidate, revision, allowPartial = false) => api(
    "enterprise/jobs/" + job + "/candidates/" + candidate + "/evaluate", { revision, allowPartial }),
  batch: (job, revision, candidateIds) => api("enterprise/jobs/" + job + "/evaluations/batch", {revision, candidateIds}),
  cancel: id => api("enterprise/runs/" + id + "/cancel", {}),
  transition: (id, version, status) => api("enterprise/applications/" + id + "/status", {version, status}, "PATCH"),
  results: (job) => api("enterprise/jobs/" + job + "/results"),
  explain: (evaluation, skill) => api(
    "enterprise/evaluations/" + evaluation + "/skills/" + skill + "/explanation", {}),
};

export async function waitForTask(task, onProgress, active = () => true) {
  const deadline = Date.now() + 31 * 60_000;
  while (Date.now() < deadline) {
    if (!active()) return;
    const result = await api("enterprise/runs/" + task);
    if (result.progress_status === "FAILED") {
      throw Object.assign(new Error(({ CANCELLED: "Đã hủy đối sánh.", STALE: "Dữ liệu đã thay đổi. Hãy đối sánh lại." })[result.status] || "Đối sánh thất bại. Mã lượt " + task), { terminal: true });
    }
    if (result.progress_status === "COMPLETED") return result;
    onProgress(result.progress_percent);
    await new Promise((resolve) => setTimeout(resolve, result.progress_percent ? 700 : 1000));
  }
  throw new Error("Hết thời gian chờ tác vụ " + task);
}
