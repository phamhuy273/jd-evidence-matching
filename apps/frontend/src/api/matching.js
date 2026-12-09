export async function api(path, body, method = body == null ? "GET" : "POST") {
  const response = await fetch(
    "/api/v1/" + path,
    body == null ? { method } : { method, headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) }
  );
  let payload = null;
  try { payload = await response.json(); } catch (_) {}
  if (!response.ok || !payload || !payload.data) {
    const error = new Error((payload && (payload.message || payload.detail)) || "Dịch vụ chưa sẵn sàng. Vui lòng thử lại.");
    error.code = payload?.status;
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
  const response = await fetch("/api/v1/" + path, { method: "POST", body: formData });
  let payload = null;
  try { payload = await response.json(); } catch (_) {}
  if (!response.ok || !payload || !payload.data) {
    throw new Error((payload && (payload.message || payload.detail)) || "Không thể đọc tệp. Kiểm tra máy chủ AI Engine và thử lại.");
  }
  return payload.data;
}
