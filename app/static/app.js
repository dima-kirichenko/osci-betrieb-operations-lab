/* OSCI-Betrieb Operations Lab — offline vanilla JS console */

const $ = (id) => document.getElementById(id);

function escapeHtml(value) {
  return String(value ?? "")
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;");
}

function shortTime(iso) {
  if (!iso) return "–";
  const d = new Date(iso);
  return d.toLocaleTimeString("de-DE", { hour: "2-digit", minute: "2-digit", second: "2-digit" });
}

function badgeClassForState(state) {
  if (state === "OK" || state === "ACKNOWLEDGED" || state === 0) return "badge-ok";
  if (state === "WARN" || state === "ACCEPTED" || state === "FETCHED" || state === 1) return "badge-warn";
  return "badge-crit";
}

function setOutput(text) {
  const box = $("action-output");
  box.textContent = typeof text === "string" ? text : JSON.stringify(text, null, 2);
}

async function apiJson(url, options = {}) {
  const resp = await fetch(url, {
    headers: { "Content-Type": "application/json" },
    ...options,
  });
  const data = await resp.json();
  if (!resp.ok) {
    throw new Error(data.detail || `HTTP ${resp.status}`);
  }
  return data;
}

function renderOverview(data) {
  const overall = $("overall-badge");
  const hasCrit = (data.checkmk || []).some((c) => c.state === 2);
  const hasWarn = (data.checkmk || []).some((c) => c.state === 1);
  if (!data.ready || hasCrit) {
    overall.textContent = "CRITICAL / DEGRADED";
    overall.className = "badge badge-crit";
  } else if (hasWarn) {
    overall.textContent = "WARNING";
    overall.className = "badge badge-warn";
  } else {
    overall.textContent = "HEALTHY / READY";
    overall.className = "badge badge-ok";
  }

  $("intermediary-id").textContent = data.intermediary_id;
  $("kpi-accepted").textContent = data.counts.ACCEPTED ?? 0;
  $("kpi-acked").textContent = data.counts.ACKNOWLEDGED ?? 0;
  $("kpi-rejected").textContent = data.counts.REJECTED ?? 0;

  const pg = data.postgres || {};
  $("kpi-pg-cache").textContent = pg.cache_hit_ratio_pct != null ? `${pg.cache_hit_ratio_pct}%` : "–";
  $("kpi-pg-meta").textContent = `${pg.connections ?? 0} Conns · ${pg.db_size_mb ?? 0} MB`;

  const audit = data.audit_integrity || {};
  $("kpi-audit").textContent = audit.valid ? "INTAKT" : "FEHLER";
  $("kpi-audit").style.color = audit.valid ? "#126137" : "#941b1b";
  $("kpi-audit-meta").textContent = `${audit.checked_entries ?? 0} Einträge geprüft`;

  // Checkmk
  const cmkEl = $("checkmk-list");
  cmkEl.innerHTML = (data.checkmk || [])
    .map(
      (c) => `
      <div class="checkmk-item state-${c.state}">
        <span class="badge ${badgeClassForState(c.state)}">${escapeHtml(c.label)}</span>
        <span>${escapeHtml(c.line)}</span>
      </div>`
    )
    .join("");

  // Certs
  $("cert-tbody").innerHTML = (data.certificates || [])
    .map(
      (c) => `
      <tr>
        <td class="mono">${escapeHtml(c.role)}</td>
        <td class="mono">${escapeHtml(c.common_name)}</td>
        <td>${escapeHtml(c.days_remaining)} d${c.simulated_expiry ? " (sim.)" : ""}</td>
        <td><span class="badge ${badgeClassForState(c.status)}">${escapeHtml(c.status)}</span></td>
      </tr>`
    )
    .join("");

  // DVDV
  $("dvdv-tbody").innerHTML = (data.dvdv || [])
    .map(
      (d) => `
      <tr>
        <td class="mono">${escapeHtml(d.service_key)}</td>
        <td class="mono">${escapeHtml(d.mailbox_id)}</td>
        <td>${escapeHtml(d.xoev_standard)}</td>
      </tr>`
    )
    .join("");

  // Messages
  $("messages-tbody").innerHTML = (data.messages || [])
    .map(
      (m) => `
      <tr class="clickable-row" data-msg-id="${escapeHtml(m.message_id)}">
        <td class="mono">${escapeHtml(m.message_id)}</td>
        <td><span class="badge ${badgeClassForState(m.state)}">${escapeHtml(m.state)}</span></td>
        <td class="mono">${escapeHtml(m.recipient_mailbox)}</td>
        <td>${escapeHtml(m.xoev_standard)}</td>
        <td>${escapeHtml(m.payload_size_bytes)} B</td>
        <td class="mono">${escapeHtml((m.inner_sha256 || "").slice(0, 14))}…</td>
        <td>${escapeHtml(shortTime(m.accepted_at))}</td>
      </tr>`
    )
    .join("");

  document.querySelectorAll(".clickable-row").forEach((row) => {
    row.addEventListener("click", async () => {
      const id = row.getAttribute("data-msg-id");
      const box = $("message-detail-box");
      try {
        const detail = await apiJson(`/api/messages/${encodeURIComponent(id)}`);
        box.classList.remove("hidden");
        box.textContent =
          `=== Message ${detail.message_id} (${detail.state}) ===\n` +
          `Inner Envelope (für Intermediär OPAQUE / verschlüsselt):\n` +
          JSON.stringify(detail.inner_envelope_preview, null, 2) +
          `\n\n=== Äußerer SOAP/XML Umschlag ===\n` +
          detail.outer_envelope_xml +
          (detail.receipt_xml ? `\n=== Quittung (Intermediär) ===\n${detail.receipt_xml}` : "");
      } catch (err) {
        box.classList.remove("hidden");
        box.textContent = `Fehler beim Laden: ${err.message}`;
      }
    });
  });

  // Audit
  $("audit-tbody").innerHTML = (data.audit_log || [])
    .map(
      (a) => `
      <tr>
        <td class="mono">${escapeHtml(a.seq)}</td>
        <td>${escapeHtml(shortTime(a.event_time))}</td>
        <td class="mono">${escapeHtml(a.event_type)}</td>
        <td class="mono">${escapeHtml(a.actor)}</td>
        <td><span class="badge ${badgeClassForState(a.outcome)}">${escapeHtml(a.outcome)}</span></td>
        <td>${escapeHtml(a.detail)}</td>
        <td class="mono">${escapeHtml((a.entry_hash || "").slice(0, 12))}…</td>
      </tr>`
    )
    .join("");
}

async function refresh() {
  try {
    const data = await apiJson("/api/overview");
    renderOverview(data);
  } catch (err) {
    setOutput(`Fehler beim Abrufen von /api/overview: ${err.message}`);
  }
}

async function runAction(label, fn) {
  try {
    const result = await fn();
    setOutput(`[${label}]\n` + JSON.stringify(result, null, 2));
    await refresh();
  } catch (err) {
    setOutput(`[${label} FEHLER]\n${err.message}`);
  }
}

$("btn-send").addEventListener("click", () =>
  runAction("AcceptDelivery", () =>
    apiJson("/api/demo/send", {
      method: "POST",
      body: JSON.stringify({ note: "Live-Demo XÖV-Testnachricht (Interview)" }),
    })
  )
);

$("btn-fetch").addEventListener("click", () =>
  runAction("FetchDelivery + Entschlüsselung", () =>
    apiJson("/api/demo/fetch", { method: "POST" })
  )
);

$("btn-send-invalid").addEventListener("click", () =>
  runAction("Signaturfehler-Demo", () =>
    apiJson("/api/demo/send-invalid", { method: "POST" })
  )
);

$("btn-verify-audit").addEventListener("click", () =>
  runAction("Audit Hash-Ketten-Prüfung", () =>
    apiJson("/api/audit/verify", { method: "POST" })
  )
);

$("btn-fault-backlog").addEventListener("click", () =>
  runAction("Störungs-Simulation: Postfach-Stau", () =>
    apiJson("/api/faults", {
      method: "POST",
      body: JSON.stringify({ action: "inject_backlog", count: 6 }),
    })
  )
);

$("btn-fault-cert-warn").addEventListener("click", () =>
  runAction("Störungs-Simulation: Zertifikat WARN", () =>
    apiJson("/api/faults", {
      method: "POST",
      body: JSON.stringify({ action: "cert_warn" }),
    })
  )
);

$("btn-fault-cert-crit").addEventListener("click", () =>
  runAction("Störungs-Simulation: Zertifikat CRIT", () =>
    apiJson("/api/faults", {
      method: "POST",
      body: JSON.stringify({ action: "cert_crit" }),
    })
  )
);

$("btn-fault-ready").addEventListener("click", () =>
  runAction("Störungs-Simulation: Readiness 503", () =>
    apiJson("/api/faults", {
      method: "POST",
      body: JSON.stringify({ action: "readiness_degrade" }),
    })
  )
);

$("btn-fault-reset").addEventListener("click", () =>
  runAction("Reset Störungen", () =>
    apiJson("/api/faults", {
      method: "POST",
      body: JSON.stringify({ action: "reset" }),
    })
  )
);

$("btn-refresh").addEventListener("click", refresh);

refresh();
setInterval(refresh, 5000);
