const API = window.location.origin;
const videoInput = document.getElementById("videoInput");
const dropZone = document.getElementById("dropZone");
const sourceVideo = document.getElementById("sourceVideo");
const resultVideo = document.getElementById("resultVideo");
const editor = document.getElementById("editor");
const result = document.getElementById("result");
const fileInfo = document.getElementById("fileInfo");
const errorBox = document.getElementById("error");
const startInput = document.getElementById("startInput");
const endInput = document.getElementById("endInput");
const jobBox = document.getElementById("jobBox");
const progressBar = document.getElementById("progressBar");
const jobMessage = document.getElementById("jobMessage");
const statusDot = document.getElementById("statusDot");

let sourceId = null;
let sourceDuration = 0;

function showError(msg) {
  errorBox.textContent = msg;
  errorBox.classList.remove("hidden");
}
function clearError() { errorBox.classList.add("hidden"); }

async function health() {
  try {
    const r = await fetch(`${API}/api/health`);
    const d = await r.json();
    statusDot.className = d.ffmpeg && d.ffprobe ? "dot online" : "dot offline";
    if (!d.ffmpeg || !d.ffprobe) showError("FFmpeg/ffprobe belum terpasang atau belum masuk PATH.");
  } catch {
    statusDot.className = "dot offline";
    showError("Backend belum berjalan. Jalankan start.bat terlebih dahulu.");
  }
}
health();

videoInput.addEventListener("change", () => {
  if (videoInput.files[0]) uploadVideo(videoInput.files[0]);
});

["dragenter","dragover"].forEach(e => dropZone.addEventListener(e, ev => {
  ev.preventDefault();
  dropZone.style.borderColor = "#fff";
}));
["dragleave","drop"].forEach(e => dropZone.addEventListener(e, ev => {
  ev.preventDefault();
  dropZone.style.borderColor = "";
}));
dropZone.addEventListener("drop", ev => {
  const file = ev.dataTransfer.files[0];
  if (file) uploadVideo(file);
});

async function uploadVideo(file) {
  clearError();
  editor.classList.add("hidden");
  result.classList.add("hidden");
  fileInfo.classList.remove("hidden");
  fileInfo.textContent = `Mengupload ${file.name}...`;

  const fd = new FormData();
  fd.append("video", file);

  try {
    const r = await fetch(`${API}/api/upload`, {method:"POST", body:fd});
    const d = await r.json();
    if (!r.ok) throw new Error(d.error || "Upload gagal.");

    sourceId = d.id;
    sourceDuration = d.duration;
    sourceVideo.src = `${API}${d.url}`;
    sourceVideo.load();

    fileInfo.innerHTML = `<strong>${escapeHtml(d.filename)}</strong><br>
      Durasi: ${formatTime(d.duration)} · Ukuran: ${formatBytes(d.size)}`;

    startInput.value = "0";
    endInput.value = d.duration.toFixed(2);
    editor.classList.remove("hidden");
  } catch (e) {
    showError(e.message);
    fileInfo.textContent = "";
  }
}

sourceVideo.addEventListener("loadedmetadata", () => {
  sourceDuration = sourceVideo.duration || sourceDuration;
  endInput.value = sourceDuration.toFixed(2);
});

document.getElementById("useCurrentBtn").addEventListener("click", () => {
  const t = sourceVideo.currentTime || 0;
  startInput.value = t.toFixed(2);
});

document.getElementById("makeClipBtn").addEventListener("click", async () => {
  clearError();
  const start = Number(startInput.value);
  const end = Number(endInput.value);

  if (!sourceId) return showError("Video belum diupload.");
  if (!(end > start)) return showError("Waktu selesai harus lebih besar dari waktu mulai.");
  if (end > sourceDuration + 0.1) return showError("Waktu selesai melebihi durasi video.");

  jobBox.classList.remove("hidden");
  progressBar.style.width = "5%";
  jobMessage.textContent = "Memulai proses...";

  try {
    const r = await fetch(`${API}/api/clip`, {
      method:"POST",
      headers:{"Content-Type":"application/json"},
      body:JSON.stringify({source_id:sourceId,start,end})
    });
    const d = await r.json();
    if (!r.ok) throw new Error(d.error || "Gagal membuat job.");

    await pollJob(d.job_id);
  } catch (e) {
    showError(e.message);
    jobMessage.textContent = "Gagal.";
  }
});

async function pollJob(jobId) {
  while (true) {
    const r = await fetch(`${API}/api/job/${jobId}`);
    const d = await r.json();

    if (d.status === "error") throw new Error(d.message || "Proses gagal.");

    progressBar.style.width = `${Math.max(5, Math.min(100, d.progress || 0))}%`;
    jobMessage.textContent = d.message || d.status;

    if (d.status === "done") {
      const url = `${API}${d.result.url}`;
      resultVideo.src = url;
      resultVideo.load();

      const v = d.result.validation;
      document.getElementById("validation").innerHTML =
        `✓ Video valid<br>✓ Audio: ${v.has_audio ? "tersedia" : "tidak ada pada sumber"}<br>` +
        `✓ Durasi: ${formatTime(v.duration)}<br>✓ Ukuran: ${formatBytes(v.size)}`;

      const btn = document.getElementById("downloadBtn");
      btn.href = url;
      result.classList.remove("hidden");
      jobMessage.textContent = "Clip selesai dan sudah divalidasi.";
      return;
    }

    await new Promise(resolve => setTimeout(resolve, 1000));
  }
}

function formatTime(sec) {
  sec = Math.max(0, Number(sec) || 0);
  const h = Math.floor(sec/3600);
  const m = Math.floor((sec%3600)/60);
  const s = Math.floor(sec%60);
  return h ? `${h}:${String(m).padStart(2,"0")}:${String(s).padStart(2,"0")}` :
             `${m}:${String(s).padStart(2,"0")}`;
}
function formatBytes(bytes) {
  const units = ["B","KB","MB","GB","TB"];
  let n = Number(bytes) || 0, i = 0;
  while (n >= 1024 && i < units.length-1) { n/=1024; i++; }
  return `${n.toFixed(i ? 1 : 0)} ${units[i]}`;
}
function escapeHtml(s) {
  return String(s).replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
}
