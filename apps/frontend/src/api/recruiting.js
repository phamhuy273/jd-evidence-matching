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
  evaluate: (job, candidate, revision) => api(
    "enterprise/jobs/" + job + "/candidates/" + candidate + "/evaluate", { revision }),
  results: (job) => api("enterprise/jobs/" + job + "/results"),
  explain: (evaluation, skill) => api(
    "enterprise/evaluations/" + evaluation + "/skills/" + skill + "/explanation", {}),
};

export async function waitForTask(task, onProgress) {
  const deadline = Date.now() + 31 * 60_000;
  while (Date.now() < deadline) {
    const result = await api("matching/tasks/" + task + "/status");
    if (result.progress_status === "FAILED") throw new Error(result.error || "Đối sánh thất bại.");
    if (result.progress_status === "COMPLETED") return;
    onProgress(result.progress_percent);
    await new Promise((resolve) => setTimeout(resolve, 1500));
  }
  throw new Error("Hết thời gian chờ tác vụ " + task);
}
