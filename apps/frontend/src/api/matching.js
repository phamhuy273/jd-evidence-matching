let csrfRequest;

export function resetCsrf() {
  csrfRequest = undefined;
}

function csrfToken() {
  if (!csrfRequest) csrfRequest = api("auth/csrf").then(({ token }) => token).catch((error) => {
    resetCsrf();
    throw error;
  });
  return csrfRequest;
}

export async function api(path, body, method = body == null ? "GET" : "POST", extraHeaders = {}) {
  const headers = { ...extraHeaders };
  if (body != null) headers["Content-Type"] = "application/json";
  if (!["GET", "HEAD"].includes(method)) headers["X-CSRF-TOKEN"] = await csrfToken();
  const response = await fetch("/api/v1/" + path, { method, headers, cache: "no-store",
    body: body == null ? undefined : JSON.stringify(body) });
  if (response.status === 403) resetCsrf();
  if (response.status === 401 && !path.startsWith("auth/")) window.dispatchEvent(new Event("recruitment-session-expired"));
  let payload = null;
  try { payload = await response.json(); } catch (_) {}
  if (!response.ok || !payload || !payload.data) {
    const error = new Error((payload && (payload.message || payload.detail)) || "Dịch vụ chưa sẵn sàng. Vui lòng thử lại.");
    error.code = payload?.status;
    error.httpStatus = response.status;
    throw error;
  }
  return payload.data;
}

export async function uploadCvApi(file) {
  return upload("cv/extract", file);
}

export async function upload(path, file) {
  const formData = new FormData();
  formData.append("file", file);
  const response = await fetch("/api/v1/" + path, { method: "POST", body: formData,
    headers: { "X-CSRF-TOKEN": await csrfToken() } });
  if (response.status === 403) resetCsrf();
  if (response.status === 401) window.dispatchEvent(new Event("recruitment-session-expired"));
  let payload = null;
  try { payload = await response.json(); } catch (_) {}
  if (!response.ok || !payload || !payload.data) {
    throw new Error((payload && (payload.message || payload.detail)) || "Không thể đọc tệp. Kiểm tra máy chủ AI Engine và thử lại.");
  }
  return payload.data;
}
