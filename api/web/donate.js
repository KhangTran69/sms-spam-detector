/* Local, explicit donation form. It never retries or persists user text. */
export const PRIVACY_NOTICE_VERSION = "2026-11-01-v4";
const DONATION_REQUEST_TIMEOUT_MS = 15_000;

async function fetchBounded(fetchImpl, url, options, timeoutMs, { parseJson = false } = {}) {
  const controller = new AbortController();
  let timedOut = false;
  const timeout = setTimeout(() => {
    timedOut = true;
    controller.abort();
  }, timeoutMs);
  try {
    const response = await fetchImpl(url, { ...options, redirect: "error", signal: controller.signal });
    let data = null;
    if (parseJson) {
      try {
        data = await response.json();
      } catch (error) {
        if (response.ok || timedOut) throw error;
      }
    }
    return { response, data };
  } catch (error) {
    if (timedOut) {
      const timeoutError = new Error("The local service request timed out.");
      timeoutError.timeout = true;
      throw timeoutError;
    }
    throw error;
  } finally {
    clearTimeout(timeout);
  }
}

export function buildDonationPayload({
  message,
  labelHint,
  language,
  consent,
  authorizedToShare,
  modelResearchConsent = false,
  noticeVersion = PRIVACY_NOTICE_VERSION,
}) {
  if (typeof message !== "string" || !message.trim()) throw new TypeError("Enter a message before submitting.");
  if (!consent) throw new TypeError("Consent is required before submitting.");
  if (!authorizedToShare) throw new TypeError("Confirm that you are authorized to share this message.");
  return {
    message,
    label_hint: labelHint || null,
    language: language || null,
    consent: true,
    authorized_to_share: true,
    model_research_consent: Boolean(modelResearchConsent),
    notice_version: noticeVersion,
  };
}

export function formatPiiFinding(span) {
  const category = typeof span?.category === "string" ? span.category : "personal detail";
  const value = typeof span?.value === "string" ? span.value : "";
  return `${category}: ${value}`;
}

export function renderPiiFindings(container, spans, documentRef = globalThis.document) {
  container.replaceChildren();
  for (const span of spans || []) {
    const item = documentRef.createElement("li");
    item.textContent = formatPiiFinding(span);
    container.append(item);
  }
  container.hidden = !(spans && spans.length);
}

export function createDonationForm({
  documentRef = globalThis.document,
  fetchImpl = globalThis.fetch,
  timeoutMs = DONATION_REQUEST_TIMEOUT_MS,
} = {}) {
  const form = documentRef.querySelector("#donation-form");
  if (!form) return;
  const message = documentRef.querySelector("#donation-message");
  const labelHint = documentRef.querySelector("#donation-label-hint");
  const language = documentRef.querySelector("#donation-language");
  const consent = documentRef.querySelector("#donation-consent");
  const authorizedToShare = documentRef.querySelector("#donation-authorized");
  const modelResearchConsent = documentRef.querySelector("#donation-research-consent");
  const submitButton = documentRef.querySelector("#donation-submit");
  const status = documentRef.querySelector("#donation-status");
  const withdrawalStatus = documentRef.querySelector("#withdrawal-status");
  const findings = documentRef.querySelector("#donation-pii-findings");
  const withdrawalForm = documentRef.querySelector("#donation-withdrawal-form");
  const withdrawalId = documentRef.querySelector("#donation-withdrawal-id");
  const withdrawalButton = documentRef.querySelector("#donation-withdraw");

  // Pending choices and the opaque key live only in this page's memory.
  let pendingSubmission = null;

  const submissionFields = [message, labelHint, language, consent, authorizedToShare, modelResearchConsent];
  function setSubmitting(active) {
    for (const field of submissionFields) field.disabled = active;
    submitButton.disabled = active;
    withdrawalButton.disabled = active;
    withdrawalId.disabled = active;
  }

  function setStatus(text) {
    status.textContent = text;
  }

  function clearPiiFindings() {
    renderPiiFindings(findings, [], documentRef);
    message.removeAttribute("aria-invalid");
    message.setAttribute("aria-describedby", "donation-message-help");
  }

  message.addEventListener("input", clearPiiFindings);
  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    if (submitButton.disabled || withdrawalButton.disabled) return;
    clearPiiFindings();
    if (!form.reportValidity()) return;

    let payload;
    try {
      payload = buildDonationPayload({
        message: message.value,
        labelHint: labelHint.value,
        language: language.value,
        consent: consent.checked,
        authorizedToShare: authorizedToShare.checked,
        modelResearchConsent: modelResearchConsent.checked,
      });
    } catch (error) {
      setStatus(error.message);
      return;
    }

    const body = JSON.stringify(payload);
    if (pendingSubmission && pendingSubmission.body !== body) {
      setStatus("The previous submission outcome may be uncertain. Restore the previous choices to retry the same request, or contact the operator before starting another donation.");
      return;
    }
    if (!pendingSubmission) {
      if (!globalThis.crypto?.randomUUID) {
        setStatus("A secure submission key is unavailable. Open the local detector at its loopback address using a supported browser.");
        return;
      }
      pendingSubmission = { body, key: globalThis.crypto.randomUUID().replaceAll("-", ""), uncertain: false };
    }
    withdrawalId.value = "";
    withdrawalStatus.textContent = "";
    let focusAfter = submitButton;
    setSubmitting(true);
    setStatus("Submitting once to this local detector service…");
    try {
      const { response, data } = await fetchBounded(fetchImpl, "/donate", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ ...payload, submission_key: pendingSubmission.key }),
        cache: "no-store",
      }, timeoutMs, { parseJson: true });
      const error = data?.error;
      if (!response.ok) {
        // A later rejection cannot settle an earlier ambiguous attempt.
        const rejectionCodes = {
          400: ["invalid_json", "consent_required", "sharing_authorization_required"],
          415: ["unsupported_media_type"],
          422: ["validation_error", "pii_detected"],
          409: ["notice_version_mismatch"],
        };
        // An HTML/proxy rejection can arrive after storage succeeded. Only
        // the known application error contract settles a first attempt.
        const definitiveRejection = rejectionCodes[response.status]?.includes(error?.code) === true;
        if (definitiveRejection && !pendingSubmission.uncertain) {
          pendingSubmission = null;
        } else {
          pendingSubmission.uncertain = true;
        }
        setSubmitting(false);
        if (definitiveRejection && error?.code === "pii_detected" && Array.isArray(error.details)) {
          renderPiiFindings(findings, error.details, documentRef);
          message.setAttribute("aria-invalid", "true");
          message.setAttribute("aria-describedby", "donation-message-help donation-pii-findings");
          focusAfter = message;
          message.focus();
        }
        const failure = definitiveRejection && typeof error?.message === "string"
          ? error.message
          : "Could not confirm whether the donation was stored. Review the unchanged form and retry manually or contact the operator.";
        setStatus(pendingSubmission?.uncertain
          ? failure + " The earlier submission outcome may still be uncertain. Keep the same form and check with the operator."
          : failure);
        return;
      }
      const recordId = typeof data?.record_id === "string" ? data.record_id : null;
      if (response.status !== 201 || data?.status !== "received"
        || data?.notice_version !== PRIVACY_NOTICE_VERSION || data?.retention_days !== 90
        || !recordId || !/^[a-f0-9]{32}$/.test(recordId)) {
        throw new Error("The service response did not include a valid withdrawal ID.");
      }
      pendingSubmission = null;
      withdrawalId.value = recordId;
      focusAfter = withdrawalId;
      message.value = "";
      consent.checked = false;
      authorizedToShare.checked = false;
      modelResearchConsent.checked = false;
      const researchStatus = payload.model_research_consent
        ? " Your separate model-research choice was recorded; inclusion still requires independent review and approval."
        : " No model-research consent was given.";
      setStatus(`Received for local review. Stored for up to 90 days. It is not a verified label.${researchStatus}`);
    } catch (error) {
      if (pendingSubmission) pendingSubmission.uncertain = true;
      if (error.timeout) {
        setStatus("The local service timed out. The donation outcome may be uncertain; it was not automatically resent. To retry, submit the unchanged form on this page with the same key, or check with the operator.");
      } else {
        setStatus("Could not confirm whether the donation was stored. It was not automatically resent. To retry, submit the unchanged form on this page with the same key, or check with the local operator.");
      }
    } finally {
      setSubmitting(false);
      // Move focus to the newly available receipt on success. For a failed
      // request restore the disabled trigger only when focus was lost.
      if (focusAfter === withdrawalId || !documentRef.activeElement || documentRef.activeElement === documentRef.body) {
        focusAfter.focus();
      }
    }
  });

  withdrawalForm.addEventListener("submit", async (event) => {
    event.preventDefault();
    if (submitButton.disabled || withdrawalButton.disabled) return;
    if (!withdrawalForm.reportValidity()) return;
    const recordId = withdrawalId.value.trim();
    withdrawalButton.disabled = true;
    withdrawalId.disabled = true;
    submitButton.disabled = true;
    withdrawalStatus.textContent = "Sending withdrawal request…";
    try {
      const { response, data } = await fetchBounded(fetchImpl, "/donate", {
        method: "DELETE",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ record_id: recordId }),
        cache: "no-store",
      }, timeoutMs, { parseJson: true });
      if (!response.ok || data?.status !== "withdrawn") throw new Error("Withdrawal acknowledgment unavailable.");
      withdrawalStatus.textContent = "Withdrawal request received. Erasure is not confirmed: the service does not reveal whether this ID matched a record. Keep the ID privately and ask the operator to verify erasure.";
    } catch (error) {
      if (error.timeout) {
        withdrawalStatus.textContent = "The local service timed out. We could not confirm whether withdrawal completed; the request was not automatically retried. Keep the ID and contact the operator if unsure.";
      } else {
        withdrawalStatus.textContent = "Could not confirm whether withdrawal completed. The request was not automatically retried; keep the ID and contact the operator if unsure.";
      }
    } finally {
      withdrawalButton.disabled = false;
      withdrawalId.disabled = false;
      submitButton.disabled = false;
      if (!documentRef.activeElement || documentRef.activeElement === documentRef.body) withdrawalButton.focus();
    }
  });
}

if (typeof document !== "undefined") {
  document.addEventListener("DOMContentLoaded", () => createDonationForm());
}
