"""Static contract checks between the bundled web UI and the FastAPI app.

These tests read ``api/main.py``, ``api/web/index.html``, ``api/web/app.js`` and
``api/web/styles.css`` as text: they are deterministic, fast, and catch drift such
as an endpoint renamed on the server but not in the client, a referenced DOM id
that no longer exists, or accessibility/privacy regressions.
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
API_MAIN = ROOT / "api" / "main.py"
API_ROUTES = ROOT / "api" / "routes.py"
API_SCHEMAS = ROOT / "api" / "schemas.py"
INDEX_HTML = ROOT / "api" / "web" / "index.html"
APP_JS = ROOT / "api" / "web" / "app.js"
I18N_JS = ROOT / "api" / "web" / "i18n.js"
PRIVACY_JS = ROOT / "api" / "web" / "privacy-preview.js"
HISTORY_JS = ROOT / "api" / "web" / "history-store.js"
CONNECTION_JS = ROOT / "api" / "web" / "connection-status.js"
RESULT_FORMAT_JS = ROOT / "api" / "web" / "result-format.js"
DEMO_EXAMPLES_JS = ROOT / "api" / "web" / "demo-examples.js"
API_CLIENT_JS = ROOT / "api" / "web" / "api-client.js"
DONATE_HTML = ROOT / "api" / "web" / "donate.html"
DONATE_JS = ROOT / "api" / "web" / "donate.js"
PRIVACY_NOTICE_HTML = ROOT / "api" / "web" / "privacy-notice.html"
WEB_MANIFEST = ROOT / "api" / "web" / "manifest.webmanifest"
STYLES_CSS = ROOT / "api" / "web" / "styles.css"


@pytest.fixture(scope="module")
def api_source() -> str:
    return "".join(path.read_text(encoding="utf-8") for path in (API_MAIN, API_ROUTES, API_SCHEMAS))


@pytest.fixture(scope="module")
def html() -> str:
    return INDEX_HTML.read_text(encoding="utf-8")


@pytest.fixture(scope="module")
def js() -> str:
    return "\n".join(
        path.read_text(encoding="utf-8")
        for path in (
            APP_JS,
            API_CLIENT_JS,
            I18N_JS,
            PRIVACY_JS,
            HISTORY_JS,
            CONNECTION_JS,
            RESULT_FORMAT_JS,
            DEMO_EXAMPLES_JS,
        )
    )


@pytest.fixture(scope="module")
def css() -> str:
    return STYLES_CSS.read_text(encoding="utf-8")


def collapse_whitespace(text: str) -> str:
    return re.sub(r"\s+", " ", text)


def html_ids(html: str) -> set[str]:
    return set(re.findall(r'\bid="([^"]+)"', html))


def api_routes(api_source: str) -> set[str]:
    return set(
        re.findall(r'@(?:app|router)\.(?:api_route|get|post|put|patch|delete)\(\s*["\']([^"\']+)["\']', api_source)
    )


def js_endpoint_paths(js: str) -> set[str]:
    """String literals in app.js that look like API paths (e.g. "/analyze")."""
    candidates = set(re.findall(r'["\'](/[a-z][a-z0-9/_-]*)["\']', js))
    # Static assets are served by the mount, not declared as routes.
    return {path for path in candidates if not path.startswith("/static")}


def test_web_assets_exist():
    for path in (
        INDEX_HTML,
        APP_JS,
        API_CLIENT_JS,
        I18N_JS,
        PRIVACY_JS,
        HISTORY_JS,
        CONNECTION_JS,
        RESULT_FORMAT_JS,
        DEMO_EXAMPLES_JS,
        DONATE_HTML,
        DONATE_JS,
        PRIVACY_NOTICE_HTML,
        STYLES_CSS,
    ):
        assert path.is_file(), f"missing web asset: {path}"
        assert path.stat().st_size > 0


def test_every_endpoint_referenced_by_app_js_exists_on_the_api(api_source, js):
    referenced = js_endpoint_paths(js)
    routes = api_routes(api_source)
    assert {"/model-info", "/analyze", "/analyze/batch"} <= referenced, referenced
    missing = referenced - routes
    assert not missing, f"app.js calls endpoints missing from api/main.py + api/routes.py: {sorted(missing)}"


def test_app_js_uses_model_info_thresholds_and_risk_band(js):
    assert "/model-info" in js
    for token in (
        "modelInfo",
        "risk_band",
        "decision_threshold",
        "suspicious_threshold",
        "bands",
        "data_note",
        "model_version",
        "probability_calibrated",
    ):
        assert token in js, f"app.js must consume {token!r} from the API"
    # Thresholds come from the API; a fallback exists but must be clearly a fallback.
    assert "FALLBACK_BANDS" in js
    assert "modelInfo.bands.likely_scam" in js
    assert "modelInfo.bands.suspicious" in js
    assert "const BANDS" not in js, "risk bands must not be a single hardcoded table"


def test_model_info_is_fetched_on_load(js):
    assert "loadModelInfo" in js
    assert "DOMContentLoaded" in js
    # The fetch result must drive the note, version and thresholds rendered in the UI.
    assert "info.data_note" in js or "safe.data_note" in js
    assert "model-version" in js and "model-note" in js and "model-thresholds" in js


def test_history_is_opt_in_and_privacy_preserving(js, html):
    assert "createHistoryStore" in js
    assert 'preferenceKey = "smsd_history_enabled_v1"' in js, "history must default to OFF"
    assert 'key = "smsd_history_v1"' in js
    assert "if (!value) clear();" in js, "turning history off must delete stored messages"
    assert js.count("if (!historyEnabled)") >= 2, "history reads/writes must be guarded when off"
    assert "localStorage" in js
    assert "localStorage" in html
    # The opt-in control ships unchecked (default OFF).
    assert re.search(r'id="history-optin"[^>]*\bchecked\b', html) is None
    assert "history-optin" in html and "history-optin" in js
    normalized = collapse_whitespace(html)
    assert "Off by default" in normalized
    assert "ordinary checks are not stored on the server" in normalized.lower()
    assert "optional donation is separate and requires consent" in normalized.lower()


def test_all_dom_ids_used_by_app_js_exist_in_index_html(js, html):
    referenced = set(re.findall(r'\$\("([^"]+)"\)', js))
    ids = html_ids(html)
    assert referenced, "expected app.js to use the $() id helper"
    missing = referenced - ids
    assert not missing, f"app.js references missing DOM ids: {sorted(missing)}"


def test_index_html_has_accessible_tabs(html):
    assert 'role="tablist"' in html
    tabs = re.findall(r"<button\b[^>]*\brole=\"tab\"[^>]*>", html)
    assert len(tabs) == 4, tabs
    for tab in tabs:
        assert "aria-selected=" in tab
        assert "aria-controls=" in tab
        assert "tabindex=" in tab
    ids = html_ids(html)
    controls = set(re.findall(r'aria-controls="([^"]+)"', html))
    assert controls and controls <= ids
    labelled_by = set(re.findall(r'aria-labelledby="([^"]+)"', html))
    assert labelled_by and labelled_by <= ids
    assert html.count('role="tabpanel"') == 4


def test_index_html_has_live_regions_meter_and_labels(html):
    status = re.search(r'<p\b[^>]*id="analysis-status"[^>]*></p>', html)
    assert status and 'role="status"' in status[0] and 'aria-atomic="true"' in status[0]
    region = re.search(r'<div\b[^>]*id="result"[^>]*>', html)
    assert region and 'role="region"' in region[0] and "aria-live=" not in region[0]
    assert re.search(r'<h2\b[^>]*id="verdict-title"[^>]*tabindex="-1"', html)
    assert 'role="alert"' in html

    assert 'role="meter"' in html
    assert "aria-valuenow=" in html
    assert "aria-valuemin=" in html and "aria-valuemax=" in html
    assert 'aria-valuemax="100"' in html

    ids = html_ids(html)
    labels = set(re.findall(r'<label\b[^>]*\bfor="([^"]+)"', html))
    assert {"message-input", "batch-input", "history-optin"} <= labels
    assert labels <= ids
    assert "<textarea" in html and 'id="message-input"' in html
    assert {"compare-message-a", "compare-message-b"} <= labels


def test_index_html_has_skip_link_table_semantics_and_button_types(html, css):
    assert 'class="skip-link"' in html and 'href="#main-content"' in html
    assert 'id="main-content"' in html
    assert re.search(r"<caption\b", html), "batch table needs a caption"
    assert 'scope="col"' in html, "table headers need scope=col"

    buttons = re.findall(r"<button\b[^>]*>", html)
    assert buttons
    for button in buttons:
        assert 'type="button"' in button or ('type="submit"' in button and 'id="btn-feedback"' in button), button

    assert "prefers-reduced-motion" in css


def test_app_js_has_keyboard_navigation(js):
    for key in ("ArrowRight", "ArrowLeft", "Home", "End"):
        assert key in js, f"tabs must support {key}"
    assert "aria-selected" in js
    assert "tabIndex" in js
    assert 'event.key === "Enter"' in js
    assert 'event.key === " "' in js, "rows need Space activation"
    assert "role" in js and "tab" in js


def test_app_js_renders_text_without_innerhtml(js):
    for pattern in ("innerHTML", "insertAdjacentHTML", "document.write", "outerHTML"):
        assert pattern not in js, f"message content must not be injected via {pattern}"
    assert "textContent" in js
    assert "createTextNode" in js or "createElement" in js


def test_synthetic_data_and_privacy_disclaimers_are_present(js, html):
    js_normalized = collapse_whitespace(js)
    html_normalized = collapse_whitespace(html)
    for text in (js_normalized, html_normalized):
        assert "synthetic Philippine data" in text
        assert "not proof of real-world accuracy" in text
    assert "data_note" in js, "the disclaimer should come from /model-info data_note"
    assert "browser" in html_normalized and "server" in html_normalized
    assert "last 50 checks" in html_normalized


def test_feedback_is_operator_opt_in_and_never_sends_message_text(api_source, js, html):
    assert '"/feedback"' in js
    assert "SMSD_FEEDBACK_ENABLED" in api_source
    assert 'ConfigDict(extra="forbid")' in api_source
    assert "SMS text" in html and "never the SMS text" in html
    feedback_handler = js.split("async function submitFeedback(event)", 1)[1].split("/* ---------- History", 1)[0]
    assert "analysis.message" not in feedback_handler
    assert "message:" not in feedback_handler
    assert '"feedback.spam": "Spam o advertising na hindi hiningi"' in js


def test_uncalibrated_scores_are_not_presented_as_probability(js, html):
    assert "uncalibrated spam model score" in js
    assert "calibrated spam score" in js
    assert "estimated scam probability" not in js.lower()
    assert "Many spam signals detected" in js
    assert '"band.looks_safe": "Few spam signals detected"' in js
    assert '"band.looks_safe": "Kaunti ang spam signal na nakita"' in js
    assert "Looks safe" not in js + html
    assert "Mukhang ligtas" not in js + html
    assert "Spam or unwanted advertising" in js
    assert "calibration status follows the loaded model" in html
    assert 'displayedCalibration === true ? t("meter.aria.calibrated")' in js
    assert 'displayedCalibration === false ? t("meter.aria")' in js
    assert "probability_calibrated" in js
    assert "} scam probability" not in js
    assert 't("batch.col.scoreDescription")' in js
    assert 'typeof analysis.probability_calibrated === "boolean" ? analysis.probability_calibrated : null' in js
    assert "displayedCalibration" in js


def test_service_worker_installs_complete_static_shell_and_never_caches_api(html, js):
    sw = (ROOT / "api" / "web" / "sw.js").read_text(encoding="utf-8")
    assert '"/manifest.webmanifest"' in sw
    assert "await Promise.allSettled(SHELL_ASSETS.map((asset) => cache.add(asset)))" in sw
    assert "await caches.delete(CACHE_NAME)" in sw
    assert "const SHELL_REQUESTS" in sw, "only exact release URLs should be intercepted"
    assert "if (!SHELL_REQUESTS.has(`${url.pathname}${url.search}`)) return" in sw
    assert "await cache.put(request" not in sw, "runtime responses must not mutate an installed release"
    for path in ("/analyze", "/analyze/batch", "/predict", "/feedback", "/model-info"):
        assert f'"{path}"' in sw
    cache_match = re.search(r"smsd-shell-v(\d+)", sw)
    assert cache_match, "sw.js must pin a shell cache generation"
    ui_stamp = re.search(r"/static/app\.js\?v=([a-z0-9-]+)", html)
    assert ui_stamp, "index.html must pin the app.js asset version"
    stamp = ui_stamp.group(1)
    for asset in (
        "styles.css",
        "app.js",
        "api-client.js",
        "i18n.js",
        "privacy-preview.js",
        "history-store.js",
        "connection-status.js",
        "result-format.js",
        "demo-examples.js",
        "shell-updates.js",
    ):
        assert f'"/static/{asset}?v={stamp}"' in sw, f"shell must cache the current {asset}"
    imported_assets = re.findall(r'from "\./([^"]+\.js\?v=[a-z0-9-]+)"', js)
    assert imported_assets, "app.js must declare versioned module imports"
    for imported_asset in imported_assets:
        assert f'"/static/{imported_asset}"' in sw, "precache must match actual import URLs"
    assert '"/static/theme-init.js?v=theme-v1"' in sw
    donate_html = (ROOT / "api" / "web" / "donate.html").read_text(encoding="utf-8")
    donate_stamp = re.search(r"/static/donate\.css\?v=([a-z0-9-]+)", donate_html)
    assert donate_stamp, "donate.html must pin the donate.css version"
    assert f'"/static/donate.css?v={donate_stamp.group(1)}"' in sw
    donate_js = re.search(r"/static/donate\.js\?v=([a-z0-9-]+)", donate_html)
    assert donate_js and f'"/static/donate.js?v={donate_js.group(1)}"' in sw
    assert '"/donate"' in sw and '"/privacy-notice"' in sw
    assert f'type="module" src="/static/app.js?v={stamp}"' in html
    assert '<script src="/static/theme-init.js?v=theme-v1"></script>' in html
    assert "<script>" not in html
    assert 'id="single-privacy-review"' in html
    assert 'id="batch-privacy-review"' in html
    assert 'id="compare-review-a"' in html and 'id="compare-review-b"' in html
    assert 'id="donate-link"' in html
    assert "detectSensitiveSpans" in js and "applyPrivacyMasks" in js


def test_safety_guidance_is_optional_and_memory_only(js, html, css):
    for field in ("expected", "sensitive", "payment", "verifiedQuestion"):
        assert f'"guidance.{field}"' in js
    assert '"guidance.verified"' in js
    assert '"guidance.action.sharedSensitive"' in js
    assert '"guidance.action.sentMoney"' in js
    assert "const safetyGuidanceState = new WeakMap()" in js
    assert 'renderSafetyGuidance($("safety-guidance"), analysis)' in js
    assert "renderSafetyGuidance(guidance, result" in js
    assert "dataset.guidanceField" in js
    assert '"guidance.intro"' in js
    assert 'id="safety-guidance"' in html
    assert re.search(r'<div id="safety-guidance"></div>', html), "optional guidance is created only after analysis"
    assert '<details id="model-details"' in html
    assert '<details id="signal-details"' in html
    assert "guidance-option" in css and "min-height: 44px" in css
    assert '"guidance.title"' in js and '"guidance.copyDone"' in js
    assert 'guidanceRecommendations(state).join("\\n")' in js


def test_donation_page_requires_versioned_consent_and_has_no_persistence():
    page = DONATE_HTML.read_text(encoding="utf-8")
    script = DONATE_JS.read_text(encoding="utf-8")
    notice = PRIVACY_NOTICE_HTML.read_text(encoding="utf-8")
    assert 'id="donation-consent"' in page and "required" in page
    assert 'id="donation-authorized"' in page and "required" in page
    assert (
        'id="donation-research-consent"' in page
        and "required" not in page.split('id="donation-research-consent"', 1)[1].split("/>", 1)[0]
    )
    assert 'href="/privacy-notice"' in page
    assert 'id="donation-pii-findings"' in page and 'role="alert"' in page
    assert 'id="donation-withdraw"' in page
    assert 'method: "POST"' in script or 'method: "post"' in script
    assert 'cache: "no-store"' in script
    assert "localStorage" not in script and "sessionStorage" not in script
    assert "innerHTML" not in script
    assert "2026-11-01-v4" in page + script + notice
    assert "model research" in page.lower() and "review-only" in page.lower()
    assert 'method: "DELETE"' in script
    assert "JSON.stringify({ record_id: recordId })" in script
    assert "`/donate/${" not in script, "withdrawal capability must not appear in the request URL"


def test_web_manifest_describes_the_separate_consent_gated_donation_exception():
    manifest = WEB_MANIFEST.read_text(encoding="utf-8")
    assert "ordinary checks" in manifest.lower()
    assert "separate" in manifest.lower() and "explicit consent" in manifest.lower()
    assert "never stored on a server" not in manifest.lower()


def test_compare_tab_reuses_batch_endpoint_and_resets_stale_state(js, html):
    for element_id in (
        "compare-message-a",
        "compare-message-b",
        "compare-count-a",
        "compare-count-b",
        "btn-compare-swap",
        "btn-compare-clear",
        "btn-compare-run",
        "compare-results",
        "compare-signal-differences",
        "btn-compare-copy",
    ):
        assert f'id="{element_id}"' in html
    assert 'analyzeBatch: "/analyze/batch"' in js
    assert "new AbortController()" in js
    assert "compareScoreInterpretation" in js
    assert "currentComparison = null" in js
    assert "innerHTML" not in js
    assert len(re.findall(r'data-compare-example="(otp|delivery|account)"', html)) == 3


def test_app_js_handles_network_and_api_error_states(js):
    assert "Could not reach the detector API" in js
    assert "data.error" in js, "the stable error schema must be parsed"
    assert "error.message" in js
    assert "detail" in js, "fallback to FastAPI detail payloads"
    assert "503" in js and "model_unavailable" in js
    assert "src.train" in js, "missing-model errors should be actionable"
    assert "disabled = true" in js and "aria-busy" in js, "buttons must be disabled while loading"


def test_index_html_has_model_status_region(html):
    for element_id in ("model-status", "model-version", "model-note", "model-thresholds"):
        assert f'id="{element_id}"' in html
    assert 'id="model-details"' in html
    assert '<details id="model-details"' in html
    assert re.search(r'class="connection-status"[^>]*aria-live', html)
    assert 'id="model-status" class="card model-card" role="status"' not in html


def test_score_bands_use_cautious_spam_signal_terminology(js, html):
    assert '"band.likely_scam": "Many spam signals detected"' in js
    assert '"band.suspicious": "Some spam signals detected"' in js
    assert '"band.looks_safe": "Few spam signals detected"' in js
    assert 'id="model-details"' in html


# ----------------------------- token contrast audit (WCAG AA) -----------------------------


def _srgb_channels(hex_color: str) -> tuple[float, float, float]:
    value = hex_color.lstrip("#")
    return tuple(int(value[i : i + 2], 16) / 255 for i in (0, 2, 4))


def _relative_luminance(hex_color: str) -> float:
    def linear(channel: float) -> float:
        return channel / 12.92 if channel <= 0.04045 else ((channel + 0.055) / 1.055) ** 2.4

    r, g, b = (linear(c) for c in _srgb_channels(hex_color))
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def _contrast(foreground: str, background: str) -> float:
    light, dark = sorted((_relative_luminance(foreground), _relative_luminance(background)), reverse=True)
    return (light + 0.05) / (dark + 0.05)


def test_token_pairs_meet_wcag_aa_in_both_dials():
    tokens = (ROOT / "api" / "web" / "tokens.css").read_text(encoding="utf-8")
    light_block = tokens.split(':root[data-theme="dark"]', 1)[0]
    dark_block = tokens.split(':root[data-theme="dark"]', 1)[1]
    # (foreground var, background var, minimum ratio, why)
    pairs = [
        ("--ink", "--bg", 4.5, "primary reading text"),
        ("--ink-2", "--bg", 4.5, "body text"),
        ("--muted", "--bg", 4.5, "hints and meta"),
        ("--ink-2", "--surface", 4.5, "text on wells"),
        ("--red-ink", "--bg", 4.5, "spam verdict title"),
        ("--amber-ink", "--bg", 4.5, "suspicious verdict title"),
        ("--green-ink", "--bg", 4.5, "safe verdict title"),
        ("--red-ink", "--red-bg", 4.5, "error banner"),
        ("--amber-ink", "--amber-bg", 4.5, "warning banner"),
        ("--on-primary", "--primary", 4.5, "primary button label"),
        ("--focus", "--bg", 3.0, "focus outline"),
        ("--sig-url", "--bg", 3.0, "link signal underline"),
        ("--sig-phone", "--bg", 3.0, "phone signal underline"),
        ("--sig-money", "--bg", 3.0, "money signal underline"),
        ("--sig-urgency", "--bg", 3.0, "urgency signal underline"),
        ("--sig-brand", "--bg", 3.0, "brand signal underline"),
    ]
    failures = []
    for dial_name, block in (("light", light_block), ("dark", dark_block)):
        values = dict(re.findall(r"^\s*(--[a-z0-9-]+):\s*#([0-9a-fA-F]{6})", block, re.MULTILINE))
        for foreground, background, minimum, why in pairs:
            fg, bg = values.get(foreground), values.get(background)
            assert fg and bg, f"{dial_name} dial is missing {foreground}/{background}"
            ratio = _contrast(fg, bg)
            if ratio < minimum:
                failures.append(f"{dial_name}: {foreground} on {background} = {ratio:.2f} (< {minimum}, {why})")
    assert not failures, "contrast failures:\n" + "\n".join(failures)


def test_message_signals_are_described_as_text_patterns(html, js, css):
    normalized = collapse_whitespace(html)
    versioned_assets = re.findall(r"/static/(?:styles\.css|app\.js)\?v=([a-z0-9-]+)", html)
    assert versioned_assets and len(versioned_assets) == 2, "signal CSS/JS updates must bypass stale browser caches"
    assert versioned_assets[0] == versioned_assets[1], "CSS and JS cache-bust versions must match"
    sw = (ROOT / "api" / "web" / "sw.js").read_text(encoding="utf-8")
    sw_asset_versions = re.findall(r"/static/(?:styles\.css|app\.js)\?v=([a-z0-9-]+)", sw)
    assert sw_asset_versions == versioned_assets, "service-worker shell must fetch the current UI asset versions"
    assert 'id="signals-guidance"' in html
    assert "do not show which features influenced the model’s verdict" in normalized
    assert "can appear in legitimate messages too" in normalized
    assert 'id="highlighted"' in html and 'role="group"' in html
    assert 'id="signals"' in html and 'aria-label="Detected patterns"' in html
    assert '<details id="signal-details"' in html
    assert 'id="result-caveat"' in html
    assert ".signal-reference" in css and "vertical-align: super" in css
    assert "Loaded synthetic {kind} training example" in js
    assert 'from "./demo-examples.js?' in js
    assert "Fictional {kind} example {index}" not in js
    assert 'register("/sw.js", { updateViaCache: "none" })' in js
    for explanation in (
        "Link-like text appears here.",
        "A phone number appears.",
        "An amount appears.",
        "These words can add time pressure",
        "This does not verify the sender or prove impersonation.",
    ):
        assert explanation in js
    assert "signalSummary(analysis)" in js, "batch and single views should share signal labels"


def test_styles_have_visible_focus_and_responsive_layout(css):
    assert ":focus-visible" in css
    assert ".skip-link" in css
    assert "prefers-reduced-motion" in css
    assert "@media (max-width: 640px)" in css
    assert "--suspect" in css and "--scam" in css  # meter zones from API thresholds


# ----------------------------- fetch correctness -----------------------------


def test_in_flight_requests_are_aborted_not_just_ignored(js):
    assert "AbortController" in js, "each check must run under an AbortController"
    assert "singleAbortController" in js and "batchAbortController" in js
    assert ".abort()" in js, "starting a new check must cancel the in-flight request"
    assert "signal: controller.signal" in js, "the abort signal must reach fetch"
    assert "revision !== singleRevision" in js and "revision !== batchRevision" in js
    assert 'failure.name === "AbortError"' in js or "aborted" in js


# ----------------------------- i18n -----------------------------


def test_language_toggle_is_en_taglish_and_persisted(js, html):
    assert 'id="btn-lang"' in html
    assert "data-i18n" in html, "static strings must be translatable via data-i18n"
    assert "data-i18n-aria-label" in html
    assert 'data-i18n-placeholder="check.placeholder"' in html
    assert 'data-i18n-placeholder="batch.placeholder"' in html
    assert "LANG_KEY" in js
    assert "localStorage.setItem(LANG_KEY, lang)" in js, "language preference must persist"
    assert '"taglish"' in js and '"en"' in js
    # Both dictionaries carry the core strings.
    for key in (
        "band.likely_scam",
        "band.suspicious",
        "band.looks_safe",
        "check.run",
        "batch.run",
        "history.optin",
        "footer.synthetic",
        "signals.guidance",
        "tips.otp",
    ):
        assert f'"{key}"' in js
    assert "I18N.taglish" in js and "I18N.en" in js


def test_i18n_dictionaries_have_identical_keys(js):
    match = re.search(r"const I18N = \{(.*?)\n\};", js, re.DOTALL)
    assert match, "I18N dictionary must exist"
    dictionary_source = match.group(1)
    blocks = re.findall(r"(en|taglish): \{(.*?)\n  \},", dictionary_source, re.DOTALL)
    assert len(blocks) == 2, f"expected en+fil dictionaries, found {[name for name, _ in blocks]}"
    keys = {}
    for name, body in blocks:
        keys[name] = set(re.findall(r'"([a-z][a-z0-9._]+)":', body))
    assert keys["en"], "english dictionary must not be empty"
    assert keys["en"] == keys["taglish"], (
        f"dictionary key drift: en-only={sorted(keys['en'] - keys['taglish'])[:5]} "
        f"taglish-only={sorted(keys['taglish'] - keys['en'])[:5]}"
    )


def test_signal_terminology_is_consistent_across_languages(js):
    for signal in ("url", "phone", "money", "urgency", "brand"):
        assert f'"signal.{signal}.label"' in js


# ----------------------------- dark mode -----------------------------


def test_dark_mode_variables_and_toggle(css, js, html):
    tokens = (ROOT / "api" / "web" / "tokens.css").read_text(encoding="utf-8")
    assert 'id="btn-theme"' in html
    assert 'data-i18n-aria-label="theme.aria"' in html
    assert 'id="offline-banner"' in html
    assert ':root[data-theme="dark"]' in tokens, "manual dark theme must define its own variables"
    assert "prefers-color-scheme" not in tokens, "theme must have only the explicit light/dark modes"
    assert "color-scheme: light" in tokens and "color-scheme: dark" in tokens
    assert "/static/tokens.css" in html, "both pages must load the shared tokens"
    assert '"tokens.css"' in (ROOT / "api" / "main.py").read_text(encoding="utf-8"), "tokens.css must be allowlisted"
    assert "THEME_KEY" in js and "localStorage.setItem(THEME_KEY" in js, "theme choice must persist"
    assert 'const THEME_STATES = ["light", "dark"]' in js
    assert "readTheme" in js and "applyTheme" in js and "toggleTheme" in js
    assert "cycleTheme" not in js and '"theme.auto"' not in js
    for state in ("light", "dark"):
        assert f'"{state}"' in js
    # Both dials must define the core palette variables (WCAG baseline).
    for variable in (
        "--bg",
        "--card",
        "--ink",
        "--muted",
        "--line",
        "--primary",
        "--focus",
        "--red",
        "--amber",
        "--green",
    ):
        tokens = (ROOT / "api" / "web" / "tokens.css").read_text(encoding="utf-8")
        light_section = tokens.split(':root[data-theme="dark"]', 1)[0]
        dark_section = tokens.split(':root[data-theme="dark"]', 1)[1]
        assert light_section.count(variable) >= 1 and dark_section.count(variable) >= 1, variable


# ----------------------------- sharing & export -----------------------------


def test_copy_summary_is_client_side_only(js, html):
    assert 'id="btn-copy-summary"' in html
    assert "navigator.clipboard.writeText" in js
    assert "execCommand" in js, "clipboard fallback for older browsers/insecure contexts"
    assert 'id="copy-status"' in html


def test_csv_export_escapes_and_is_client_side_only(js, html):
    assert 'id="btn-csv"' in html
    assert '""' in js, "CSV cells must escape double quotes"
    assert "text/csv;charset=utf-8" in js
    assert "\\uFEFF" in js, "CSV needs a BOM so Excel reads UTF-8 peso signs correctly"
    assert "URL.createObjectURL" in js and "revokeObjectURL" in js
    assert "XMLHttpRequest" not in js and "fetch(" in js  # no upload anywhere


# ----------------------------- loading & empty states -----------------------------


def test_batch_shows_progress_and_skeleton(js, html, css):
    assert 'id="batch-progress"' in html
    assert 'aria-live="polite"' in html.split('id="batch-progress"')[1][:200]
    assert "showBatchProgress" in js
    assert "updateBatchProgress" in js and "chunkSize = 10" in js
    assert '"skeleton"' in js
    assert ".skeleton" in css and "skeleton-shimmer" in css


def test_model_info_failure_is_surfaced(js):
    assert "model.fallbackSuffix" in js or "fallback thresholds" in js
    assert "showOfflineBanner" in js


# ----------------------------- offline / PWA -----------------------------


def test_offline_banner_exists_and_is_wired(js, html):
    assert 'id="offline-banner"' in html
    assert 'role="alert"' in html.split('id="offline-banner"')[1][:300]
    assert "initOfflineDetection" in js
    assert 'addEventListener("offline"' in js and 'addEventListener("online"' in js
    assert "navigator.onLine" in js
    assert "failure.offline" not in js, "API request failures must not be presented as browser offline status"
    assert 'ready: "/ready"' in js
    assert 'id="browser-status"' in html
    assert "refreshServiceStatus();" in js
    assert 'id="api-status"' in html and 'id="readiness-status"' in html
    assert 'id="btn-retry-status"' in html
    assert "timeoutMs = 20000" in js
    assert "let requestSequence = 0" in js and "modelInfoRequestSequence" in js


def test_service_worker_never_caches_messages(js, html, api_source):
    assert 'rel="manifest"' in html and "/manifest.webmanifest" in html
    assert '"/sw.js"' in js and "serviceWorker" in js
    # The SW must exist, only cache GETs, and never intercept analysis endpoints.
    sw = (ROOT / "api" / "web" / "sw.js").read_text(encoding="utf-8")
    assert 'request.method !== "GET"' in sw
    for endpoint in ("/analyze", "/predict", "/feedback", "/model-info"):
        assert endpoint in sw, f"service worker must explicitly exclude {endpoint}"
    assert "caches" in sw
    # Manifest and SW must be served by the app.
    assert '"/manifest.webmanifest"' in api_source and '"/sw.js"' in api_source
    manifest = (ROOT / "api" / "web" / "manifest.webmanifest").read_text(encoding="utf-8")
    assert '"start_url": "/"' in manifest
    assert "icons" in manifest


# ----------------------------- shell update self-healing -----------------------------


def test_shell_and_asset_versions_move_in_lockstep(html):
    """A release bumps the page stamp and the service-worker shell together.

    If index.html references asset versions the shell does not cache, a
    redeployed tab mixes generations; this is the drift behind stale-shell
    bug reports."""
    html_stamps = set(re.findall(r"\?v=([a-z0-9-]+)", html))
    donate_html = ROOT / "api" / "web" / "donate.html"
    if donate_html.is_file():
        html_stamps |= set(re.findall(r"\?v=([a-z0-9-]+)", donate_html.read_text(encoding="utf-8")))
    sw = (ROOT / "api" / "web" / "sw.js").read_text(encoding="utf-8")
    sw_stamps = set(re.findall(r'"/static/[^"]+\?v=([a-z0-9-]+)"', sw))
    untracked = sw_stamps - html_stamps
    assert not untracked, f"sw.js caches asset versions index.html does not reference: {sorted(untracked)}"


def test_shell_updates_module_is_wired(js, html):
    shell = (ROOT / "api" / "web" / "shell-updates.js").read_text(encoding="utf-8")
    sw = (ROOT / "api" / "web" / "sw.js").read_text(encoding="utf-8")
    i18n = (ROOT / "api" / "web" / "i18n.js").read_text(encoding="utf-8")
    api_client = (ROOT / "api" / "web" / "api-client.js").read_text(encoding="utf-8")

    assert 'id="update-banner"' in html and 'id="btn-apply-update"' in html
    assert 'aria-live="polite"' in html.split('id="update-banner"')[1][:300]
    assert 'data-i18n="update.banner"' in html and 'data-i18n="update.reloadButton"' in html

    # Update discovery: focus/visibility re-check plus controller takeover hook.
    assert "registration.update()" in shell or "registrationRef.update()" in shell
    assert 'addEventListener("controllerchange"' in shell
    assert "shouldAutoReload" in shell and "visibilitychange" in shell

    # app.js consumes the module and hands it the in-flight counter.
    assert "createShellUpdates" in js and "shellUpdates.attach(registration)" in js
    assert "activeRequestCount" in js and "onStaleShell" in js
    assert "failure.staleShell" in js, "describeError must map stale-shell failures to update copy"

    # The API client detects responses newer than the shell.
    assert "activeRequests += 1" in api_client and "export function activeRequestCount()" in api_client
    assert "assertKnownShape" in api_client and "staleShell" in api_client

    # The worker announces the activated generation for the reload guard.
    assert "shell-activated" in sw and "postMessage" in sw
    assert "skipWaiting" in sw

    # Both dictionaries carry the banner copy.
    for lang_name in ("en", "taglish"):
        block = i18n.split(f"{lang_name}: {{", 1)[1].split("\n  }", 1)[0]
        for key in ("update.banner", "update.reloadButton", "update.staleShellError"):
            assert f'"{key}"' in block, f"{lang_name} dictionary must translate {key}"


def test_every_module_imported_by_app_js_is_served_by_the_api():
    """A module missing from the static allowlist breaks the whole page (the
    import graph fails before any UI code runs) — pin imports to the allowlist."""
    app_source = (ROOT / "api" / "web" / "app.js").read_text(encoding="utf-8")
    api_main = (ROOT / "api" / "main.py").read_text(encoding="utf-8")
    imported = re.findall(r'from "\./([a-z0-9-]+\.js)\?v=', app_source)
    assert imported, "expected explicit versioned module imports in app.js"
    for module in imported:
        assert f'"{module}"' in api_main, f"{module} is imported by app.js but missing from api/main.py _STATIC_ASSETS"


def test_shell_update_auto_reload_never_interrupts_analysis(shell_source=None):
    shell = (ROOT / "api" / "web" / "shell-updates.js").read_text(encoding="utf-8")
    assert "activeRequests > 0" in shell, "auto-reload must check the in-flight counter"
    assert "hidden" in shell, "auto-reload applies only to hidden tabs"
    assert "RELOAD_GUARD_PREFIX" in shell, "reload guard must be scoped per shell generation"


# ----------------------------- Hallmark design floor -----------------------------
# Ported from the Hallmark method's non-waivable Floor
# (github.com/Nutlope/hallmark): tokens only, no banned transitions, no
# eyebrow labels, no emoji icons, no gradient slop. These are regression
# gates for the UI's design language; waiver-worthy changes must update
# these checks deliberately, on the record.

FLOOR_FILES = (
    "api/web/index.html",
    "api/web/app.js",
    "api/web/i18n.js",
    "api/web/result-format.js",
    "api/web/shell-updates.js",
    "api/web/connection-status.js",
    "api/web/history-store.js",
    "api/web/privacy-preview.js",
    "api/web/demo-examples.js",
)

EMOJI_RE = re.compile("[\U0001f000-\U0001faff\u2190-\u21ff\u2300-\u27bf\u2b00-\u2bff\ufe0f\U0001f1e6-\U0001f1ff]")


def _styles() -> str:
    return STYLES_CSS.read_text(encoding="utf-8")


def _token_free_styles() -> str:
    """Strip the token blocks so 'tokens only' can be checked on the rest.

    Tokens live in tokens.css (shared with the donation page); styles.css
    must carry none of its own. donate.css is token-only by the same rule."""
    body = re.sub(r":root[^{]*\{.*?\n\}", "", _styles(), flags=re.DOTALL)
    tokens = (ROOT / "api" / "web" / "tokens.css").read_text(encoding="utf-8")
    tokens_free = re.sub(r":root[^{]*\{.*?\n\}", "", tokens, flags=re.DOTALL)
    donate = (ROOT / "api" / "web" / "donate.css").read_text(encoding="utf-8")
    donate_free = re.sub(r":root[^{]*\{.*?\n\}", "", donate, flags=re.DOTALL)
    return body + "\n" + tokens_free + "\n" + donate_free


def test_floor_no_eyebrow_labels(css):
    assert "text-transform: uppercase" not in css, "tracked capitals are an eyebrow tell"
    assert "letter-spacing: 0.6px" not in css


def test_floor_no_gradient_slop(css):
    gradients = re.findall(r"linear-gradient[^;]+", css)
    # Waived on the record: the skeleton shimmer (loading affordance) and the
    # meter's tri-color verdict zones, which carry data, not decoration.
    waived = [g for g in gradients if ("--surface" in g and "--line" in g) or "--suspect" in g]
    assert gradients == waived, (
        f"decorative gradients are banned; waived: skeleton shimmer + meter verdict zones; found: {gradients}"
    )


def test_floor_no_banned_transitions(css):
    for banned in ("transition: left", "transition: width", "transition: top", "transition: height", "transition: all"):
        assert banned not in css, f"animating {banned.split(': ')[1]} is banned by the floor"


def test_floor_tokens_only(css):
    naked = _token_free_styles()
    hexes = re.findall(r"#[0-9a-fA-F]{3,8}\b", naked)
    assert not hexes, f"literal colors outside tokens: {hexes[:8]}"


def test_floor_no_emoji_icons():
    for rel in FLOOR_FILES:
        text = (ROOT / rel).read_text(encoding="utf-8")
        found = EMOJI_RE.findall(text)
        assert not found, f"emoji icons are banned in {rel}: {found[:6]}"


def test_floor_job_first_layout(html):
    """The checker's job (input + primary action) leads the page; meta comes last."""
    check_pos = html.index('id="panel-check"')
    for meta_id in ('id="model-status"', 'id="connection-status"'):
        pos = html.find(meta_id)
        if pos != -1:
            assert pos > check_pos, f"{meta_id} must follow the check panel (job-first layout)"
    assert html.count('class="btn primary"') <= 3, "at most one primary action per panel"


def test_floor_meter_labels_are_short_and_dedicated(html):
    """Meter edge labels reuse verdict sentences at 10.5px until this fix;
    they now carry their own short keys so they cannot collide at 360px."""
    assert 'data-i18n="meter.safe"' in html and 'data-i18n="meter.scam"' in html
    assert 'data-i18n="meter.suspicious"' in html
    for key in ("meter.safe", "meter.suspicious", "meter.scam"):
        assert f'"{key}"' in (ROOT / "api" / "web" / "i18n.js").read_text(encoding="utf-8")


def test_floor_hallmark_stamp(css):
    first = css.split("\n", 1)[0]
    assert first.startswith("/* Hallmark:"), "first CSS line must carry the material stamp"


def test_every_font_declared_in_css_is_served_by_the_api():
    css = _styles()
    api_main = (ROOT / "api" / "main.py").read_text(encoding="utf-8")
    fonts = re.findall(r'url\("/static/([^"]+\.woff2)"\)', css)
    assert fonts, "expected self-hosted @font-face declarations"
    for font in fonts:
        assert f'"{font}"' in api_main, f"{font} is used by styles.css but missing from _STATIC_ASSETS"


def test_mobile_batch_cards_use_data_labels(css, js):
    assert "data-label" in css, "mobile card layout labels cells via ::before content"
    assert "messageCell.dataset.label" in js and "verdictCell.dataset.label" in js
    assert "@media (max-width: 640px)" in css
    assert ".batch-table thead { display: none; }" in css
    assert "pointer: coarse" in css and "min-height: 44px" in css
