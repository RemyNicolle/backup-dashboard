/* Read-only status polling. No fetch in this file ever issues a tape command. */
"use strict";

const els = {
  connectivity: document.getElementById("drive-connectivity"),
  identity: document.getElementById("drive-identity"),
  present: document.getElementById("cartridge-present"),
  readiness: document.getElementById("cartridge-readiness"),
  operation: document.getElementById("current-operation"),
  observedAt: document.getElementById("observed-at"),
  observedAge: document.getElementById("observed-age"),
  stale: document.getElementById("stale-banner"),
  prepareBtn: document.getElementById("prepare-btn"),
  dialog: document.getElementById("prepare-dialog"),
  dialogState: document.getElementById("dialog-state"),
  dialogElapsed: document.getElementById("dialog-elapsed"),
};

function fmtTime(ts) {
  if (typeof ts !== "number") return "unknown";
  return new Date(ts * 1000).toISOString().replace("T", " ").replace(".000Z", " UTC");
}
function fmtAge(s) {
  if (typeof s !== "number") return "unknown";
  if (s < 60) return Math.floor(s) + " s";
  if (s < 3600) return Math.floor(s / 60) + " min " + Math.floor(s % 60) + " s";
  return Math.floor(s / 3600) + " h " + Math.floor((s % 3600) / 60) + " min";
}

function render(doc) {
  const obs = doc.observation || {};
  const drive = obs.drive || {};
  const media = obs.media || {};
  const op = obs.operation || {};

  if (doc.fetch_source === "unavailable" && !doc.observation) {
    els.connectivity.textContent = "collector unreachable — no observation ever received";
    els.identity.textContent = "unknown";
    els.present.textContent = "unknown";
    els.readiness.textContent = "unknown";
    els.operation.textContent = "unknown";
    els.observedAt.textContent = "never";
    els.observedAge.textContent = "unknown";
    els.stale.classList.remove("hidden");
    return;
  }

  els.connectivity.textContent = drive.reachable === true ? "connected" : (drive.reachable === false ? "unreachable" : "unknown");
  let identity = drive.device ? drive.device : "unknown";
  if (drive.serial) identity += " (serial " + drive.serial + ")";
  if (drive.identity_match === false) identity += " — IDENTITY MISMATCH";
  els.identity.textContent = identity;

  if (media.present === true) {
    els.present.textContent = "yes";
    if (media.ready === true) els.readiness.textContent = "ready";
    else if (op.reported) els.readiness.textContent = "busy — " + op.name;
    else if (media.ready === false) els.readiness.textContent = "not ready";
    else els.readiness.textContent = "unknown";
  } else if (media.present === false) {
    els.present.textContent = "no — drive is empty (ready for a new cartridge)";
    els.readiness.textContent = "n/a (no cartridge)";
  } else {
    els.present.textContent = "unknown";
    els.readiness.textContent = "unknown";
  }

  // Show an operation only when the drive itself reports one. Never fabricate.
  if (op.reported) {
    els.operation.textContent = op.name + " (reported by drive)";
  } else if (media.present === true && media.ready === false) {
    els.operation.textContent = "busy or optimizing — drive did not report details";
  } else {
    els.operation.textContent = "none reported";
  }

  els.observedAt.textContent = fmtTime(doc.collected_at);
  els.observedAge.textContent = fmtAge(doc.age_seconds) + (doc.stale ? " (stale)" : "");
  els.stale.classList.toggle("hidden", !doc.stale);

  els.dialogState.textContent = els.operation.textContent + "; cartridge: " + els.present.textContent;
  els.dialogElapsed.textContent = fmtAge(doc.age_seconds);
}

async function poll() {
  try {
    const r = await fetch("/api/status", { cache: "no-store" });
    if (r.ok) render(await r.json());
  } catch (e) {
    els.connectivity.textContent = "this dashboard is unreachable";
  }
}

els.prepareBtn.addEventListener("click", () => {
  poll().then(() => els.dialog.showModal());
});
document.getElementById("dialog-close").addEventListener("click", () => els.dialog.close());

poll();
setInterval(poll, 10000);
