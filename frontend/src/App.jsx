import React, { useEffect, useState } from "react";

const DEV_CRITERIA_TEXT =
  "Inclusion: age 40-65; HbA1c 7.0%-10.0%; no current insulin use; eGFR at least 45 mL/min/1.73m2.\n" +
  "Exclusion: pregnancy; heart attack in the last 6 months.";

const NCT_CRITERIA_TEXT =
  "Reference Trial NCT03315143 (SCORED): Type 2 Diabetes mellitus, HbA1c >= 7.0%, eGFR 25-60 mL/min/1.73m2. " +
  "Exclusion: pregnancy, acute myocardial infarction within the last 3 months.";

async function apiFetch(url, options = {}) {
  const res = await fetch(url, options);
  const data = await res.json().catch(() => ({}));
  if (!res.ok) {
    throw new Error(data.detail || `Request failed (${res.status})`);
  }
  return data;
}

function effectLabel(effect) {
  const map = {
    inclusion_satisfied: "Inclusion satisfied",
    inclusion_failed: "Inclusion not met",
    exclusion_triggered: "Exclusion triggered",
    not_excluded: "Not excluded (OK)",
    needs_review: "Needs review",
  };
  return map[effect] || effect;
}

function outcomeBadgeClass(outcome) {
  if (outcome === "met") return "badge badge-met";
  if (outcome === "not_met") return "badge badge-not_met";
  return "badge badge-unknown";
}

function effectBadgeClass(effect) {
  if (effect === "not_excluded" || effect === "inclusion_satisfied") return "badge badge-safe";
  if (effect === "exclusion_triggered" || effect === "inclusion_failed") return "badge badge-not_met";
  return "badge badge-unknown";
}

export default function App() {
  const [tab, setTab] = useState("criteria");
  const [disclaimer, setDisclaimer] = useState("Pre-screening only. The coordinator decides.");
  const [trial, setTrial] = useState(null);
  const [patients, setPatients] = useState([]);
  const [selectedPatientId, setSelectedPatientId] = useState(null);
  const [usageData, setUsageData] = useState({ summary: {}, logs: [] });
  const [statusMsg, setStatusMsg] = useState(null);
  const [errorMsg, setErrorMsg] = useState(null);
  const [busy, setBusy] = useState(false);

  // Criteria state
  const [trialTitle, setTrialTitle] = useState("T2DM Pre-Screening (Dev Scenario)");
  const [rawCriteria, setRawCriteria] = useState(DEV_CRITERIA_TEXT);
  const [editableCriteria, setEditableCriteria] = useState([]);
  const [coordinatorName, setCoordinatorName] = useState("Coordinator");

  // Intake state
  const [intakeMode, setIntakeMode] = useState("text");
  const [patientLabel, setPatientLabel] = useState("Synthetic Patient 01");
  const [screeningDate, setScreeningDate] = useState(new Date().toISOString().slice(0, 10));
  const [patientText, setPatientText] = useState("");
  const [imageFile, setImageFile] = useState(null);
  const [audioFile, setAudioFile] = useState(null);
  const [audioPatientId, setAudioPatientId] = useState(null);
  const [editableTranscript, setEditableTranscript] = useState("");

  // Override & patient message state
  const [ovField, setOvField] = useState("age");
  const [ovValue, setOvValue] = useState("");
  const [ovUnit, setOvUnit] = useState("");
  const [ovNegated, setOvNegated] = useState("unset");
  const [ovDate, setOvDate] = useState("");
  const [ovStatus, setOvStatus] = useState("found");
  const [ovReason, setOvReason] = useState("");
  const [editableMessage, setEditableMessage] = useState("");

  async function refreshAll() {
    try {
      const [h, t, p, u] = await Promise.all([
        apiFetch("/api/health"),
        apiFetch("/api/trials/current"),
        apiFetch("/api/patients"),
        apiFetch("/api/usage"),
      ]);
      setDisclaimer(h.disclaimer);
      setTrial(t.trial);
      if (t.trial) {
        setEditableCriteria(t.trial.criteria || []);
        setTrialTitle(t.trial.title || "Clinical Trial");
      }
      setPatients(p.patients || []);
      setUsageData(u);
    } catch (err) {
      setErrorMsg(err.message);
    }
  }

  useEffect(() => {
    refreshAll();
  }, []);

  const selectedPatient = patients.find((p) => p.id === selectedPatientId) || null;

  useEffect(() => {
    if (selectedPatient) {
      setEditableMessage(selectedPatient.patient_message_text || "");
      if (trial?.criteria?.length) {
        setOvField(trial.criteria[0].field);
      }
    }
  }, [selectedPatientId, selectedPatient?.patient_message_text]);

  function clearAlerts() {
    setErrorMsg(null);
    setStatusMsg(null);
  }

  async function handleParseCriteria() {
    clearAlerts();
    setBusy(true);
    try {
      const res = await apiFetch("/api/trials/parse-criteria", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ title: trialTitle, raw_criteria_text: rawCriteria }),
      });
      setTrial(res.trial);
      setEditableCriteria(res.trial.criteria);
      setStatusMsg("Criteria parsed (unapproved). Review and approve before patient intake.");
      await refreshAll();
    } catch (err) {
      setErrorMsg(err.message);
    } finally {
      setBusy(false);
    }
  }

  function updateCriterionRow(idx, key, val) {
    setEditableCriteria((prev) =>
      prev.map((c, i) => (i === idx ? { ...c, [key]: val } : c))
    );
  }

  async function handleApproveCriteria() {
    if (!trial) return;
    clearAlerts();
    setBusy(true);
    try {
      const res = await apiFetch(`/api/trials/${trial.id}/criteria`, {
        method: "PUT",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          criteria: editableCriteria,
          approved: true,
          approved_by: coordinatorName,
        }),
      });
      setTrial(res.trial);
      setStatusMsg("Criteria approved on server. Intake is now unlocked.");
      await refreshAll();
    } catch (err) {
      setErrorMsg(err.message);
    } finally {
      setBusy(false);
    }
  }

  async function handleTextIntake(e) {
    e.preventDefault();
    clearAlerts();
    setBusy(true);
    try {
      const res = await apiFetch("/api/patients/intake-text", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          trial_id: trial?.id,
          label: patientLabel,
          screening_date: screeningDate,
          patient_text: patientText,
        }),
      });
      await refreshAll();
      setSelectedPatientId(res.patient.id);
      setTab("review");
      setStatusMsg(`Processed typed summary for ${res.patient.label}.`);
    } catch (err) {
      setErrorMsg(err.message);
    } finally {
      setBusy(false);
    }
  }

  async function handleImageIntake(e) {
    e.preventDefault();
    if (!imageFile) {
      setErrorMsg("Select an image file first.");
      return;
    }
    clearAlerts();
    setBusy(true);
    try {
      const form = new FormData();
      form.append("label", patientLabel);
      form.append("screening_date", screeningDate);
      if (trial?.id) form.append("trial_id", String(trial.id));
      form.append("file", imageFile);

      const res = await apiFetch("/api/patients/intake-image", {
        method: "POST",
        body: form,
      });
      await refreshAll();
      setSelectedPatientId(res.patient.id);
      setTab("review");
      setStatusMsg(`Processed image for ${res.patient.label}.`);
    } catch (err) {
      setErrorMsg(err.message);
    } finally {
      setBusy(false);
    }
  }

  async function handleAudioUpload(e) {
    e.preventDefault();
    if (!audioFile) {
      setErrorMsg("Select an audio file (.mp3 or .wav) first.");
      return;
    }
    clearAlerts();
    setBusy(true);
    try {
      const form = new FormData();
      form.append("label", patientLabel);
      form.append("screening_date", screeningDate);
      if (trial?.id) form.append("trial_id", String(trial.id));
      form.append("file", audioFile);

      const res = await apiFetch("/api/patients/intake-audio", {
        method: "POST",
        body: form,
      });
      setAudioPatientId(res.patient.id);
      setEditableTranscript(res.patient.transcription || "");
      await refreshAll();
      if (res.patient.extraction_error) {
        setErrorMsg(res.patient.extraction_error);
      } else {
        setStatusMsg("Audio transcribed. Review/edit transcript below, then run extraction.");
      }
    } catch (err) {
      setErrorMsg(err.message);
    } finally {
      setBusy(false);
    }
  }

  async function handleExtractFromTranscript() {
    if (!audioPatientId) return;
    clearAlerts();
    setBusy(true);
    try {
      const res = await apiFetch(`/api/patients/${audioPatientId}/extract-from-transcript`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ transcription: editableTranscript }),
      });
      await refreshAll();
      setSelectedPatientId(res.patient.id);
      setTab("review");
      setStatusMsg(`Extracted and matched edited transcript for ${res.patient.label}.`);
    } catch (err) {
      setErrorMsg(err.message);
    } finally {
      setBusy(false);
    }
  }

  async function handleOverrideSubmit(e) {
    e.preventDefault();
    if (!selectedPatient) return;
    clearAlerts();
    setBusy(true);
    let parsedVal = ovValue === "" ? null : ovValue;
    if (ovValue === "true") parsedVal = true;
    else if (ovValue === "false") parsedVal = false;
    else if (ovValue !== "" && !Number.isNaN(Number(ovValue))) parsedVal = Number(ovValue);

    const negVal = ovNegated === "unset" ? null : ovNegated === "true";
    try {
      await apiFetch(`/api/patients/${selectedPatient.id}/override`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          field: ovField,
          value: parsedVal,
          unit: ovUnit.trim() || null,
          negated: negVal,
          event_date: ovDate.trim() || null,
          status: ovStatus,
          coordinator_name: coordinatorName,
          reason: ovReason,
        }),
      });
      setOvReason("");
      await refreshAll();
      setStatusMsg(`Saved override for '${ovField}' and re-ran deterministic matching.`);
    } catch (err) {
      setErrorMsg(err.message);
    } finally {
      setBusy(false);
    }
  }

  async function handleApproveReview() {
    if (!selectedPatient) return;
    clearAlerts();
    setBusy(true);
    try {
      await apiFetch(`/api/patients/${selectedPatient.id}/approve-review`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ coordinator_name: coordinatorName }),
      });
      await refreshAll();
      setStatusMsg("Coordinator review approved. Patient follow-up generation unlocked.");
    } catch (err) {
      setErrorMsg(err.message);
    } finally {
      setBusy(false);
    }
  }

  async function handleGenerateMessage() {
    if (!selectedPatient) return;
    clearAlerts();
    setBusy(true);
    try {
      const res = await apiFetch(`/api/patients/${selectedPatient.id}/generate-message`, {
        method: "POST",
      });
      setEditableMessage(res.patient.patient_message_text || "");
      await refreshAll();
      setStatusMsg("Generated follow-up message from Unknown fields. Review and approve before audio.");
    } catch (err) {
      setErrorMsg(err.message);
    } finally {
      setBusy(false);
    }
  }

  async function handleApproveMessage() {
    if (!selectedPatient) return;
    clearAlerts();
    setBusy(true);
    try {
      await apiFetch(`/api/patients/${selectedPatient.id}/approve-message`, {
        method: "PUT",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          message_text: editableMessage,
          coordinator_name: coordinatorName,
        }),
      });
      await refreshAll();
      setStatusMsg("Patient message text approved. Audio synthesis unlocked.");
    } catch (err) {
      setErrorMsg(err.message);
    } finally {
      setBusy(false);
    }
  }

  async function handleGenerateAudio() {
    if (!selectedPatient) return;
    clearAlerts();
    setBusy(true);
    try {
      await apiFetch(`/api/patients/${selectedPatient.id}/generate-audio`, {
        method: "POST",
      });
      await refreshAll();
      setStatusMsg("Generated patient audio via Nexus polly-standard.");
    } catch (err) {
      setErrorMsg(err.message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <div>
      <header className="banner">
        <div>
          <strong>TrialBridge</strong> — Clinical Trial Pre-Screening Assistant
        </div>
        <span className="disclaimer-pill">{disclaimer}</span>
      </header>

      <main className="container">
        <nav className="tabs">
          <button className={`tab-btn ${tab === "criteria" ? "active" : ""}`} onClick={() => setTab("criteria")}>
            1. Criteria Setup {trial?.approved ? "✓" : "(Unapproved)"}
          </button>
          <button className={`tab-btn ${tab === "intake" ? "active" : ""}`} onClick={() => setTab("intake")}>
            2. Patient Intake
          </button>
          <button className={`tab-btn ${tab === "review" ? "active" : ""}`} onClick={() => setTab("review")}>
            3. Review Matrix ({patients.length})
          </button>
          <button className={`tab-btn ${tab === "usage" ? "active" : ""}`} onClick={() => setTab("usage")}>
            4. Nexus Usage
          </button>
        </nav>

        {errorMsg && <div className="alert alert-error">{errorMsg}</div>}
        {statusMsg && <div className="alert alert-ok">{statusMsg}</div>}

        {tab === "criteria" && (
          <section className="card">
            <h2>1. Criteria Setup & Coordinator Approval</h2>
            <div className="row">
              <div>
                <label>Trial Title</label>
                <input type="text" value={trialTitle} onChange={(e) => setTrialTitle(e.target.value)} />
              </div>
              <div>
                <label>Coordinator Name</label>
                <input type="text" value={coordinatorName} onChange={(e) => setCoordinatorName(e.target.value)} />
              </div>
            </div>
            <label>Paste Protocol Eligibility Text</label>
            <textarea value={rawCriteria} onChange={(e) => setRawCriteria(e.target.value)} />
            <div>
              <button className="btn" disabled={busy} onClick={handleParseCriteria}>
                {busy ? "Working..." : "Parse Criteria with Nexus"}
              </button>
              <button className="btn btn-secondary" onClick={() => setRawCriteria(DEV_CRITERIA_TEXT)}>
                Load Dev Scenario
              </button>
              <button className="btn btn-secondary" onClick={() => setRawCriteria(NCT_CRITERIA_TEXT)}>
                Load NCT03315143
              </button>
            </div>

            {editableCriteria.length > 0 && (
              <div style={{ marginTop: 18 }}>
                <h3>Parsed Rules ({editableCriteria.length} / 10 max) — {trial?.approved ? "APPROVED" : "DRAFT (Approval Required)"}</h3>
                <table>
                  <thead>
                    <tr>
                      <th>ID</th>
                      <th>Type</th>
                      <th>Field</th>
                      <th>Operator</th>
                      <th>Threshold</th>
                      <th>Unit</th>
                      <th>Quote</th>
                    </tr>
                  </thead>
                  <tbody>
                    {editableCriteria.map((c, idx) => (
                      <tr key={c.id + idx}>
                        <td className="mono">{c.id}</td>
                        <td>
                          <select value={c.type} onChange={(e) => updateCriterionRow(idx, "type", e.target.value)}>
                            <option value="inclusion">inclusion</option>
                            <option value="exclusion">exclusion</option>
                          </select>
                        </td>
                        <td>
                          <input type="text" value={c.field} onChange={(e) => updateCriterionRow(idx, "field", e.target.value)} />
                        </td>
                        <td className="mono">{c.operator}</td>
                        <td className="mono">{JSON.stringify(c.threshold)}</td>
                        <td>
                          <input
                            type="text"
                            value={c.unit || ""}
                            onChange={(e) => updateCriterionRow(idx, "unit", e.target.value || null)}
                          />
                        </td>
                        <td>{c.source_quote}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
                <div style={{ marginTop: 12 }}>
                  <button className="btn btn-approve" disabled={busy} onClick={handleApproveCriteria}>
                    Approve Criteria on Server
                  </button>
                </div>
              </div>
            )}
          </section>
        )}

        {tab === "intake" && (
          <section className="card">
            <h2>2. Multimodal Patient Intake (Synthetic Data Only)</h2>
            {!trial?.approved && (
              <div className="alert alert-warn">
                Criteria must be approved in Tab 1 before patient intake is permitted on the server.
              </div>
            )}
            <div className="row">
              <div>
                <label>Patient Label (Synthetic)</label>
                <input type="text" value={patientLabel} onChange={(e) => setPatientLabel(e.target.value)} />
              </div>
              <div>
                <label>Explicit Screening Date</label>
                <input type="date" value={screeningDate} onChange={(e) => setScreeningDate(e.target.value)} />
              </div>
            </div>

            <div className="tabs">
              <button className={`tab-btn ${intakeMode === "text" ? "active" : ""}`} onClick={() => setIntakeMode("text")}>
                Typed Summary
              </button>
              <button className={`tab-btn ${intakeMode === "image" ? "active" : ""}`} onClick={() => setIntakeMode("image")}>
                Photographed / Scanned Report
              </button>
              <button className={`tab-btn ${intakeMode === "audio" ? "active" : ""}`} onClick={() => setIntakeMode("audio")}>
                Voice Dictation (Audio)
              </button>
            </div>

            {intakeMode === "text" && (
              <form onSubmit={handleTextIntake}>
                <label>Clinical Summary Text</label>
                <textarea
                  placeholder="Paste synthetic patient summary..."
                  value={patientText}
                  onChange={(e) => setPatientText(e.target.value)}
                />
                <button className="btn" disabled={busy || !trial?.approved}>
                  {busy ? "Extracting..." : "Extract & Match (Plain Code)"}
                </button>
              </form>
            )}

            {intakeMode === "image" && (
              <form onSubmit={handleImageIntake}>
                <label>Upload Lab Report / Summary Photo (PNG, JPEG, WebP &lt;= 5 MB)</label>
                <input type="file" accept="image/png,image/jpeg,image/webp" onChange={(e) => setImageFile(e.target.files?.[0] || null)} />
                <div style={{ marginTop: 12 }}>
                  <button className="btn" disabled={busy || !trial?.approved}>
                    {busy ? "Running Vision..." : "Run Single-Call Vision & Match"}
                  </button>
                </div>
              </form>
            )}

            {intakeMode === "audio" && (
              <div>
                <form onSubmit={handleAudioUpload}>
                  <label>Upload Coordinator Voice Dictation (.mp3 or .wav &lt;= 5 MB)</label>
                  <input type="file" accept=".mp3,.wav,.webm,.ogg,.m4a" onChange={(e) => setAudioFile(e.target.files?.[0] || null)} />
                  <div style={{ marginTop: 12 }}>
                    <button className="btn" disabled={busy || !trial?.approved}>
                      {busy ? "Transcribing..." : "Transcribe Dictation via Nexus"}
                    </button>
                  </div>
                </form>

                {audioPatientId && (
                  <div style={{ marginTop: 16 }}>
                    <label>Editable Dictation Transcript (Confirm before extraction)</label>
                    <textarea
                      value={editableTranscript}
                      onChange={(e) => setEditableTranscript(e.target.value)}
                    />
                    <button className="btn btn-approve" disabled={busy} onClick={handleExtractFromTranscript}>
                      Confirm Transcript & Run Extraction
                    </button>
                  </div>
                )}
              </div>
            )}
          </section>
        )}

        {tab === "review" && (
          <div>
            <section className="card">
              <h2>3. Coordinator Review Matrix</h2>
              <p style={{ color: "var(--muted)", marginTop: 0 }}>
                Outcome shows whether the rule condition is true; Effect clarifies whether an exclusion is triggered or safe. Click a row to review evidence, override values, and approve follow-up.
              </p>
              {patients.length === 0 ? (
                <p>No synthetic patients screened yet.</p>
              ) : (
                <div style={{ overflowX: "auto" }}>
                  <table>
                    <thead>
                      <tr>
                        <th>Patient</th>
                        <th>Modality</th>
                        {(trial?.criteria || []).map((c) => (
                          <th key={c.id}>
                            {c.id}: {c.field}
                            <div style={{ fontSize: "0.75rem", fontWeight: 400, color: "var(--muted)" }}>{c.type}</div>
                          </th>
                        ))}
                        <th>Review</th>
                      </tr>
                    </thead>
                    <tbody>
                      {patients.map((p) => (
                        <tr
                          key={p.id}
                          onClick={() => setSelectedPatientId(p.id)}
                          style={{
                            cursor: "pointer",
                            background: p.id === selectedPatientId ? "#edf5f8" : "transparent",
                          }}
                        >
                          <td>
                            <strong>{p.label}</strong>
                            <div style={{ fontSize: "0.78rem", color: "var(--muted)" }}>{p.screening_date}</div>
                          </td>
                          <td className="mono">{p.modality}</td>
                          {(trial?.criteria || []).map((c) => {
                            const m = (p.match_results || []).find((r) => r.criterion_id === c.id);
                            return (
                              <td key={c.id}>
                                <span className={outcomeBadgeClass(m?.outcome || "unknown")}>{m?.outcome || "unknown"}</span>
                                <div style={{ marginTop: 4 }}>
                                  <span className={effectBadgeClass(m?.effect || "needs_review")}>
                                    {effectLabel(m?.effect || "needs_review")}
                                  </span>
                                </div>
                              </td>
                            );
                          })}
                          <td>{p.review_approved ? "✓ Approved" : "Pending"}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
            </section>

            {selectedPatient && (
              <section className="card">
                <h3>Detail Review — {selectedPatient.label}</h3>
                {selectedPatient.extraction_error && (
                  <div className="alert alert-error">
                    Extraction error (results safely kept Unknown): {selectedPatient.extraction_error}
                  </div>
                )}

                {selectedPatient.modality === "image" && (
                  <div className="split-2" style={{ marginBottom: 16 }}>
                    <div>
                      <h4>Original Photo / Scan</h4>
                      <img
                        className="photo-preview"
                        src={`/api/patients/${selectedPatient.id}/image`}
                        alt="Uploaded clinical summary"
                      />
                    </div>
                    <div>
                      <h4>Vision Transcription (Check Against Photo)</h4>
                      <pre className="quote-box" style={{ whiteSpace: "pre-wrap" }}>
                        {selectedPatient.transcription || "(none)"}
                      </pre>
                    </div>
                  </div>
                )}

                <h4>Criterion Evidence & Provenance</h4>
                <table>
                  <thead>
                    <tr>
                      <th>Criterion</th>
                      <th>Outcome / Effect</th>
                      <th>Values (Original vs Converted)</th>
                      <th>Evidence Quote & Reason</th>
                    </tr>
                  </thead>
                  <tbody>
                    {(selectedPatient.match_results || []).map((m) => (
                      <tr key={m.criterion_id}>
                        <td>
                          <strong>{m.criterion_id}</strong> ({m.field})
                          <div style={{ fontSize: "0.8rem", color: "var(--muted)" }}>{m.criterion_type}</div>
                        </td>
                        <td>
                          <span className={outcomeBadgeClass(m.outcome)}>{m.outcome}</span>
                          <div style={{ marginTop: 4 }}>
                            <span className={effectBadgeClass(m.effect)}>{effectLabel(m.effect)}</span>
                          </div>
                        </td>
                        <td className="mono">
                          Orig: {String(m.original_value ?? "—")} {m.original_unit || ""}
                          {m.normalized_value !== null && m.normalized_value !== undefined && (
                            <div>Norm: {String(m.normalized_value)} {m.normalized_unit || ""}</div>
                          )}
                        </td>
                        <td>
                          <div>{m.reason}</div>
                          {m.source_quote && <div className="quote-box">Quote: "{m.source_quote}"</div>}
                          {m.conflicting_quote && <div className="quote-box">Conflicting: "{m.conflicting_quote}"</div>}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>

                <div className="split-2" style={{ marginTop: 20 }}>
                  <div>
                    <h4>Coordinator Value Override (Audit Logged)</h4>
                    <form onSubmit={handleOverrideSubmit}>
                      <div className="row">
                        <div>
                          <label>Field</label>
                          <select value={ovField} onChange={(e) => setOvField(e.target.value)}>
                            {(trial?.criteria || []).map((c) => (
                              <option key={c.field} value={c.field}>{c.field}</option>
                            ))}
                          </select>
                        </div>
                        <div>
                          <label>Status</label>
                          <select value={ovStatus} onChange={(e) => setOvStatus(e.target.value)}>
                            <option value="found">found</option>
                            <option value="missing">missing</option>
                            <option value="conflicting">conflicting</option>
                            <option value="unreadable">unreadable</option>
                          </select>
                        </div>
                      </div>
                      <div className="row">
                        <div>
                          <label>Value (number, true/false, or blank)</label>
                          <input type="text" value={ovValue} onChange={(e) => setOvValue(e.target.value)} />
                        </div>
                        <div>
                          <label>Unit</label>
                          <input type="text" value={ovUnit} onChange={(e) => setOvUnit(e.target.value)} placeholder="e.g. %, mmol/mol, years" />
                        </div>
                      </div>
                      <div className="row">
                        <div>
                          <label>Negated?</label>
                          <select value={ovNegated} onChange={(e) => setOvNegated(e.target.value)}>
                            <option value="unset">Not set</option>
                            <option value="false">false (present)</option>
                            <option value="true">true (negated / absent)</option>
                          </select>
                        </div>
                        <div>
                          <label>Event Date (YYYY-MM-DD)</label>
                          <input type="text" value={ovDate} onChange={(e) => setOvDate(e.target.value)} placeholder="2026-08-15" />
                        </div>
                      </div>
                      <label>Reason for Override (Required)</label>
                      <input type="text" required value={ovReason} onChange={(e) => setOvReason(e.target.value)} />
                      <button className="btn btn-secondary" disabled={busy}>Save Override & Re-match</button>
                    </form>

                    {selectedPatient.override_log?.length > 0 && (
                      <div style={{ marginTop: 10 }}>
                        <strong>Override Audit Log:</strong>
                        {selectedPatient.override_log.map((log, i) => (
                          <div key={i} className="quote-box">
                            {log.timestamp_utc}: <strong>{log.field}</strong> ({String(log.old_value)} → {String(log.new_value)}) by {log.coordinator_name} — {log.reason}
                          </div>
                        ))}
                      </div>
                    )}
                  </div>

                  <div>
                    <h4>Approval & Patient Follow-Up ("What We Still Need")</h4>
                    <p>
                      Review Status: <strong>{selectedPatient.review_approved ? `Approved by ${selectedPatient.review_approved_by}` : "Pending Coordinator Approval"}</strong>
                    </p>
                    <button className="btn btn-approve" disabled={busy} onClick={handleApproveReview}>
                      Approve Coordinator Review
                    </button>
                    <button
                      className="btn"
                      disabled={busy || !selectedPatient.review_approved}
                      onClick={handleGenerateMessage}
                    >
                      Generate Patient Follow-Up Draft
                    </button>

                    <div style={{ marginTop: 12 }}>
                      <label>Patient Message Text (Unknown items only — Edit & Approve before Audio)</label>
                      <textarea
                        value={editableMessage}
                        onChange={(e) => setEditableMessage(e.target.value)}
                        placeholder="Approve review first, then generate draft..."
                      />
                      <button
                        className="btn btn-approve"
                        disabled={busy || !selectedPatient.review_approved || !editableMessage.trim()}
                        onClick={handleApproveMessage}
                      >
                        Approve Message Text
                      </button>
                      <button
                        className="btn"
                        disabled={busy || !selectedPatient.message_approved}
                        onClick={handleGenerateAudio}
                      >
                        Generate Audio (polly-standard)
                      </button>
                    </div>

                    {selectedPatient.tts_audio_path && (
                      <div style={{ marginTop: 12 }}>
                        <label>Generated Patient Audio</label>
                        <audio controls src={`/api/patients/${selectedPatient.id}/audio?v=${selectedPatient.tts_audio_path}`} style={{ width: "100%" }} />
                      </div>
                    )}
                  </div>
                </div>
              </section>
            )}
          </div>
        )}

        {tab === "usage" && (
          <section className="card">
            <h2>4. Real Nexus Usage & Telemetry</h2>
            <div className="row">
              <div className="card"><strong>Total AI Calls:</strong> {usageData.summary.total_calls || 0}</div>
              <div className="card"><strong>Input Tokens:</strong> {usageData.summary.total_input_tokens || 0}</div>
              <div className="card"><strong>Output Tokens:</strong> {usageData.summary.total_output_tokens || 0}</div>
              <div className="card"><strong>Reasoning Tokens:</strong> {usageData.summary.total_reasoning_tokens || 0}</div>
              <div className="card"><strong>Audio Seconds (STT):</strong> {Number(usageData.summary.total_audio_seconds || 0).toFixed(1)}s</div>
              <div className="card"><strong>Characters (TTS):</strong> {usageData.summary.total_characters || 0}</div>
            </div>
            <table>
              <thead>
                <tr>
                  <th>Time</th>
                  <th>Purpose</th>
                  <th>Model Used</th>
                  <th>In / Out / Reason / Total</th>
                  <th>Audio / Chars</th>
                  <th>Latency</th>
                  <th>Status</th>
                </tr>
              </thead>
              <tbody>
                {(usageData.logs || []).map((row) => (
                  <tr key={row.id}>
                    <td className="mono">{row.created_at.slice(11, 19)}</td>
                    <td className="mono">{row.purpose}</td>
                    <td className="mono">{row.model_used}</td>
                    <td className="mono">
                      {row.input_tokens ?? "—"} / {row.output_tokens ?? "—"} / {row.reasoning_tokens ?? "—"} / {row.total_tokens ?? "—"}
                    </td>
                    <td className="mono">
                      {row.audio_seconds !== null ? `${row.audio_seconds}s` : row.characters !== null ? `${row.characters} chars` : "—"}
                    </td>
                    <td className="mono">{row.latency_ms} ms</td>
                    <td>{row.success ? "OK" : `ERR: ${row.error_message?.slice(0, 60)}`}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </section>
        )}
      </main>
    </div>
  );
}

