const API_BASE = "/api";
export const BACKEND_URL = "";

export async function fetchSystemStatus() {
  const res = await fetch(`${API_BASE}/system/status`);
  if (!res.ok) throw new Error("Failed to fetch system status");
  return res.json();
}

// --- First-Run Profile (shown only once) ---
export async function fetchProfile() {
  const res = await fetch(`${API_BASE}/profile`);
  if (!res.ok) throw new Error("Failed to fetch profile");
  return res.json();
}

export async function saveProfile(userName) {
  const res = await fetch(`${API_BASE}/profile`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ user_name: userName }),
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({ detail: "Failed to save name" }));
    throw new Error(err.detail || "Failed to save name");
  }
  return res.json();
}

// --- Projects & Custom Output Folders ---
export async function fetchProjects() {
  const res = await fetch(`${API_BASE}/projects`);
  if (!res.ok) throw new Error("Failed to fetch projects");
  return res.json();
}

export async function createProject(payload) {
  const res = await fetch(`${API_BASE}/projects`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({ detail: "Failed to create project" }));
    throw new Error(err.detail || "Failed to create project");
  }
  return res.json();
}

export async function updateProject(projectId, payload) {
  const res = await fetch(`${API_BASE}/projects/${projectId}`, {
    method: "PATCH",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({ detail: "Failed to update project" }));
    throw new Error(err.detail || "Failed to update project");
  }
  return res.json();
}

export async function deleteProject(projectId) {
  const res = await fetch(`${API_BASE}/projects/${projectId}`, { method: "DELETE" });
  if (!res.ok) throw new Error("Failed to delete project");
  return res.json();
}

export async function browseFolders(directory = "") {
  const q = directory ? `?directory=${encodeURIComponent(directory)}` : "";
  const res = await fetch(`${API_BASE}/browse-folders${q}`);
  if (!res.ok) {
    const err = await res.json().catch(() => ({ detail: "Failed to browse folders" }));
    throw new Error(err.detail || "Failed to browse folders");
  }
  return res.json();
}

export async function browseFiles(directory = "") {
  const q = directory ? `?directory=${encodeURIComponent(directory)}` : "";
  const res = await fetch(`${API_BASE}/browse-files${q}`);
  if (!res.ok) {
    const err = await res.json().catch(() => ({ detail: "Failed to browse files" }));
    throw new Error(err.detail || "Failed to browse files");
  }
  return res.json();
}

export async function createJob(
  videoPath,
  autoPublish = false,
  resolution = "1080p",
  aspectRatio = "vertical",
  targetClipCount = 30,
  layout = "auto",
  contentType = "gaming",
  contentTitle = "",
  audioLanguage = "auto",
  clipDurationMode = "auto_mix",
  effectPreset = "none",
  fadeEdges = false,
  projectId = "",
  outputDir = "",
  captionOptions = {}
) {
  const res = await fetch(`${API_BASE}/jobs`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      video_path: videoPath,
      auto_publish: autoPublish,
      resolution,
      aspect_ratio: aspectRatio,
      target_clip_count: targetClipCount,
      layout,
      content_type: contentType,
      content_title: contentTitle,
      audio_language: audioLanguage,
      clip_duration_mode: clipDurationMode,
      effect_preset: effectPreset,
      fade_edges: fadeEdges,
      project_id: projectId,
      output_dir: outputDir,
      subtitle_style: captionOptions?.subtitle_style ?? "tiktok_style",
      caption_size: captionOptions?.caption_size ?? 18,
      caption_position: captionOptions?.caption_position ?? "bottom",
      caption_color: captionOptions?.caption_color ?? "",
      caption_highlight_color: captionOptions?.caption_highlight_color ?? "",
      caption_translate_lang: captionOptions?.caption_translate_lang ?? "",
    }),
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({ detail: "Failed to start job" }));
    throw new Error(err.detail || "Failed to start job");
  }
  return res.json();
}

export async function fetchJobs(includeTrashed = false, projectId = "") {
  const params = new URLSearchParams();
  if (includeTrashed) params.set("include_trashed", "true");
  if (projectId) params.set("project_id", projectId);
  const q = params.toString() ? `?${params.toString()}` : "";
  const res = await fetch(`${API_BASE}/jobs${q}`);
  if (!res.ok) throw new Error("Failed to list jobs");
  return res.json();
}

export async function fetchTrashedJobs() {
  const res = await fetch(`${API_BASE}/jobs/trashed`);
  if (!res.ok) throw new Error("Failed to list trashed jobs");
  return res.json();
}

export async function trashJob(jobId) {
  const res = await fetch(`${API_BASE}/jobs/${jobId}/trash`, { method: "POST" });
  if (!res.ok) throw new Error("Failed to move session to junk");
  return res.json();
}

export async function retryJob(jobId) {
  const res = await fetch(`${API_BASE}/jobs/${jobId}/retry`, { method: "POST" });
  if (!res.ok) throw new Error("Failed to restart extraction");
  return res.json();
}

export async function restoreJob(jobId) {
  const res = await fetch(`${API_BASE}/jobs/${jobId}/restore`, { method: "POST" });
  if (!res.ok) throw new Error("Failed to restore session");
  return res.json();
}

export async function deleteJobPermanently(jobId) {
  const res = await fetch(`${API_BASE}/jobs/${jobId}`, { method: "DELETE" });
  if (!res.ok) throw new Error("Failed to permanently delete session");
  return res.json();
}

export async function emptyTrash() {
  const res = await fetch(`${API_BASE}/jobs/empty-trash`, { method: "POST" });
  if (!res.ok) throw new Error("Failed to empty junk bin");
  return res.json();
}

export async function fetchJob(jobId) {
  const res = await fetch(`${API_BASE}/jobs/${jobId}`);
  if (!res.ok) throw new Error("Failed to fetch job details");
  return res.json();
}
export const fetchJobDetails = fetchJob;

export async function renderClip(
  jobId,
  clipId,
  stylePreset = null,
  resolution = "1080p",
  aspectRatio = "vertical",
  layout = "auto",
  forceRerender = false,
  effectPreset = "none",
  fadeEdges = false
) {
  const res = await fetch(`${API_BASE}/jobs/${jobId}/render-clip/${clipId}`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      style_preset: stylePreset,
      resolution,
      aspect_ratio: aspectRatio,
      layout,
      force_rerender: forceRerender,
      effect_preset: effectPreset,
      fade_edges: fadeEdges,
    }),
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({ detail: "Failed to render clip" }));
    throw new Error(err.detail || "Failed to render clip");
  }
  return res.json();
}

export async function renderAllClips(
  jobId,
  resolution = "1080p",
  aspectRatio = "vertical",
  layout = "auto",
  effectPreset = "none",
  fadeEdges = false
) {
  const res = await fetch(`${API_BASE}/jobs/${jobId}/render-all`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      resolution,
      aspect_ratio: aspectRatio,
      layout,
      effect_preset: effectPreset,
      fade_edges: fadeEdges,
    }),
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({ detail: "Failed to start batch render" }));
    throw new Error(err.detail || "Failed to start batch render");
  }
  return res.json();
}

export async function updateSettings(payloadOrKey) {
  const body =
    payloadOrKey && typeof payloadOrKey === "object"
      ? { gemini_api_key: payloadOrKey.gemini_api_key ?? null }
      : { gemini_api_key: payloadOrKey ?? null };
  const res = await fetch(`${API_BASE}/settings`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
  if (!res.ok) throw new Error("Failed to update settings");
  return res.json();
}

export async function inspectVideo(videoPath) {
  const res = await fetch(`${API_BASE}/inspect-video?path=${encodeURIComponent(videoPath)}`);
  if (!res.ok) {
    const err = await res.json().catch(() => ({ detail: "Failed to inspect video" }));
    throw new Error(err.detail || "Failed to inspect video");
  }
  return res.json();
}

export async function mergeVideos(payload) {
  const res = await fetch(`${API_BASE}/merge-videos`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({ detail: "Failed to merge videos" }));
    throw new Error(err.detail || "Failed to merge videos");
  }
  return res.json();
}

export async function fetchMergedVideos(projectId = "") {
  const q = projectId ? `?project_id=${encodeURIComponent(projectId)}` : "";
  const res = await fetch(`${API_BASE}/merged-videos${q}`);
  if (!res.ok) throw new Error("Failed to list merged videos");
  return res.json();
}

export async function deleteMergedVideo(mergeId) {
  const res = await fetch(`${API_BASE}/merged-videos/${mergeId}`, { method: "DELETE" });
  if (!res.ok) throw new Error("Failed to delete merged video");
  return res.json();
}

export async function manualCutClips(payload) {
  const res = await fetch(`${API_BASE}/manual-cut`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({ detail: "Manual cut failed" }));
    throw new Error(err.detail || "Manual cut failed");
  }
  return res.json();
}

export async function fetchDownloadSettings() {
  const res = await fetch(`${API_BASE}/downloads/settings`);
  if (!res.ok) throw new Error("Failed to load download folder settings");
  return res.json();
}

export async function updateDownloadSettings(downloadDir) {
  const res = await fetch(`${API_BASE}/downloads/settings`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ download_dir: downloadDir || "" }),
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({ detail: "Invalid download folder" }));
    throw new Error(err.detail || "Invalid download folder");
  }
  return res.json();
}

export async function openDownloadsFolder(path = "") {
  const res = await fetch(`${API_BASE}/downloads/open`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ path: path || "" }),
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({ detail: "Could not open folder" }));
    throw new Error(err.detail || "Could not open folder");
  }
  return res.json();
}

export async function downloadVideoWithProgress(payload, onProgress) {
  const res = await fetch(`${API_BASE}/download-video/stream`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({ detail: "Download failed" }));
    throw new Error(err.detail || "Download failed");
  }
  const reader = res.body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";
  let finalResult = null;

  while (true) {
    const { value, done } = await reader.read();
    if (done) break;
    buffer += decoder.decode(value, { stream: true });
    const chunks = buffer.split("\n\n");
    buffer = chunks.pop() || "";
    for (const chunk of chunks) {
      const line = chunk.trim();
      if (!line.startsWith("data:")) continue;
      const jsonStr = line.slice(5).trim();
      if (!jsonStr) continue;
      const evt = JSON.parse(jsonStr);
      if (evt.type === "progress" && onProgress) {
        onProgress(evt);
      } else if (evt.type === "done") {
        finalResult = evt.result;
      } else if (evt.type === "error") {
        throw new Error(evt.detail || "Download failed");
      }
    }
  }
  if (!finalResult) {
    throw new Error("Download stream ended unexpectedly.");
  }
  return finalResult;
}

export async function downloadVideo(payload) {
  const res = await fetch(`${API_BASE}/download-video`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({ detail: "Download failed" }));
    throw new Error(err.detail || "Download failed");
  }
  return res.json();
}

export function getClipMediaUrl(clip) {
  if (!clip || !clip.id) return "";
  if (clip.render_status !== "ready" && !clip.rendered_video_path) return "";
  return `${API_BASE}/media/clip/${clip.id}`;
}

export function getVideoMediaUrl(fullPath, jobId) {
  if (!fullPath) return "";
  const parts = fullPath.split(/[\\/]/);
  const fileName = parts[parts.length - 1];
  return `/outputs/${jobId}/${encodeURIComponent(fileName)}`;
}

export function subscribeToJobEvents(jobId, onEvent) {
  const evtSource = new EventSource(`${API_BASE}/jobs/${jobId}/events`);
  evtSource.onmessage = (event) => {
    try {
      const parsed = JSON.parse(event.data);
      onEvent(parsed);
    } catch {
      // ignore heartbeat
    }
  };
  return evtSource;
}
