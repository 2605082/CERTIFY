(function () {
  "use strict";

  const apiBase = (window.CERTIFY_CONFIG && window.CERTIFY_CONFIG.apiBaseUrl || "").replace(/\/+$/, "");
  const localDemo = ["localhost", "127.0.0.1"].includes(window.location.hostname);
  const issuerKeyStorage = "certify-issuer-key";
  const statusLabels = { ACTIVE: "Verified", PENDING: "Pending", REVOKED: "Revoked" };
  const pageLinks = document.querySelectorAll("[data-page-link]");
  const sections = document.querySelectorAll("[data-page]");
  const dashboardMessage = document.getElementById("dashboard-message");
  const registrationMessage = document.getElementById("registration-message");
  const verificationMessage = document.getElementById("verification-message");

  function apiUrl(path) {
    return apiBase + path;
  }

  function savedIssuerKey() {
    return sessionStorage.getItem(issuerKeyStorage) || "";
  }

  function setMessage(element, message, kind) {
    element.textContent = message || "";
    element.className = "inline-message" + (message ? " is-visible" : "") + (kind ? " " + kind : "");
  }

  function escapeHtml(value) {
    return String(value).replace(/[&<>"']/g, function (character) {
      return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[character];
    });
  }

  async function request(path, options) {
    const response = await fetch(apiUrl(path), options);
    let payload;
    try {
      payload = await response.json();
    } catch (error) {
      throw new Error("The server returned an unreadable response. Please try again.");
    }
    if (!response.ok) {
      throw new Error(payload.message || "The request could not be completed.");
    }
    return payload;
  }

  async function issuerRequest(path, options) {
    const headers = Object.assign({}, options && options.headers, { "X-Issuer-Key": savedIssuerKey() });
    return request(path, Object.assign({}, options, { headers: headers }));
  }

  function showPage(page) {
    const knownPages = ["home", "dashboard", "register", "verify"];
    if (!knownPages.includes(page)) page = "home";
    sections.forEach(function (section) {
      section.classList.toggle("is-hidden", section.dataset.page !== page);
    });
    pageLinks.forEach(function (link) {
      const active = link.dataset.pageLink === page;
      link.classList.toggle("is-current", active);
      if (active) link.setAttribute("aria-current", "page");
      else link.removeAttribute("aria-current");
    });
    document.body.dataset.currentPage = page;
    document.querySelector(".main-nav").classList.remove("nav-open");
    document.querySelector(".menu-toggle").setAttribute("aria-expanded", "false");
    if (page === "dashboard" && savedIssuerKey()) loadDashboard();
    if (page === "verify") {
      const params = new URLSearchParams(window.location.hash.split("?")[1] || "");
      if (params.get("certificateId")) document.getElementById("verify-id").value = params.get("certificateId");
    }
  }

  async function loadDashboard() {
    const keyState = document.getElementById("key-state");
    keyState.textContent = savedIssuerKey() ? "Connected" : "Not connected";
    keyState.classList.toggle("is-connected", Boolean(savedIssuerKey()));
    try {
      const result = await issuerRequest("/api/dashboard");
      document.getElementById("stat-total").textContent = result.stats.total;
      document.getElementById("stat-verified").textContent = result.stats.verified;
      document.getElementById("stat-revoked").textContent = result.stats.revoked;
      document.getElementById("stat-pending").textContent = result.stats.pending;
      document.getElementById("record-count").textContent = result.certificates.length + " records";
      renderCertificateRows(result.certificates);
      setMessage(dashboardMessage, "", "");
    } catch (error) {
      setMessage(dashboardMessage, error.message, "is-error");
    }
  }

  function renderCertificateRows(certificates) {
    const rows = document.getElementById("certificate-rows");
    if (!certificates.length) {
      rows.innerHTML = '<tr><td class="empty-row" colspan="6">No certificates registered yet. Create your first record to get started.</td></tr>';
      return;
    }
    rows.innerHTML = certificates.map(function (certificate) {
      const action = certificate.status === "ACTIVE"
        ? '<button class="table-action" type="button" data-revoke="' + escapeHtml(certificate.certificateId) + '">Revoke</button>'
        : '<span class="table-action-disabled">—</span>';
      return "<tr><td><span class=\"holder-cell\"><span class=\"holder-avatar\">" +
        escapeHtml(certificate.recipientName.trim().split(/\s+/).slice(0, 2).map(function (part) { return part[0]; }).join("").toUpperCase()) +
        "</span><strong>" + escapeHtml(certificate.recipientName) + "</strong></span></td><td>" +
        escapeHtml(certificate.certificateTitle) + "</td><td><span class=\"id-cell\">" +
        escapeHtml(certificate.certificateId) + "</span></td><td>" +
        escapeHtml(certificate.issueDate) + '</td><td><span class="status-badge status-' +
        escapeHtml(certificate.status.toLowerCase()) + '"><i></i>' +
        escapeHtml(statusLabels[certificate.status] || certificate.status) +
        "</span></td><td>" + action + "</td></tr>";
    }).join("");
  }

  document.querySelector(".menu-toggle").addEventListener("click", function (event) {
    const navigation = document.querySelector(".main-nav");
    const isOpen = navigation.classList.toggle("nav-open");
    event.currentTarget.setAttribute("aria-expanded", String(isOpen));
  });

  document.getElementById("save-key").addEventListener("click", function () {
    const value = document.getElementById("issuer-key").value.trim();
    if (!value) {
      setMessage(dashboardMessage, "Enter the issuer access key to connect.", "is-error");
      return;
    }
    sessionStorage.setItem(issuerKeyStorage, value);
    setMessage(dashboardMessage, "Connecting to your issuer dashboard…", "is-success");
    loadDashboard();
  });

  document.getElementById("certificate-rows").addEventListener("click", async function (event) {
    const button = event.target.closest("[data-revoke]");
    if (!button) return;
    if (!window.confirm("Revoke this certificate? Verifiers will see it as revoked.")) return;
    button.disabled = true;
    try {
      await issuerRequest("/api/certificates/" + encodeURIComponent(button.dataset.revoke) + "/revoke", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ reason: "Revoked by the issuing organisation." })
      });
      setMessage(dashboardMessage, "Certificate revoked. Its public verification result will now show REVOKED.", "is-success");
      await loadDashboard();
    } catch (error) {
      button.disabled = false;
      setMessage(dashboardMessage, error.message, "is-error");
    }
  });

  document.getElementById("document-file").addEventListener("change", function (event) {
    const file = event.target.files[0];
    document.getElementById("file-name").textContent = file ? file.name : "Choose a file or drag it here";
  });

  document.getElementById("registration-form").addEventListener("submit", async function (event) {
    event.preventDefault();
    const form = event.currentTarget;
    const submit = form.querySelector('button[type="submit"]');
    const file = form.elements.document.files[0];
    if (!savedIssuerKey()) {
      setMessage(registrationMessage, "Issuer access is required. Add your key on the issuer dashboard first.", "is-error");
      return;
    }
    if (!file) {
      setMessage(registrationMessage, "Choose a certificate document to upload.", "is-error");
      return;
    }
    if (file.size > 10 * 1024 * 1024) {
      setMessage(registrationMessage, "Choose a file smaller than 10 MB.", "is-error");
      return;
    }
    submit.disabled = true;
    submit.querySelector("span").textContent = "Creating secure record…";
    setMessage(registrationMessage, "Registering details and preparing a private document upload…", "");
    try {
      const registration = await issuerRequest("/api/certificates", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          recipientName: form.elements.recipientName.value,
          certificateTitle: form.elements.certificateTitle.value,
          issuerName: form.elements.issuerName.value,
          issueDate: form.elements.issueDate.value,
          fileName: file.name,
          contentType: file.type || mimeForName(file.name)
        })
      });
      const uploadHeaders = Object.assign({}, registration.uploadHeaders);
      if (localDemo) uploadHeaders["X-Issuer-Key"] = savedIssuerKey();
      const uploadResponse = await fetch(registration.uploadUrl, {
        method: registration.uploadMethod,
        headers: uploadHeaders,
        body: file
      });
      if (!uploadResponse.ok) {
        let detail = "The secure document upload did not complete.";
        try {
          const error = await uploadResponse.json();
          detail = error.message || detail;
        } catch (ignored) {}
        throw new Error(detail);
      }
      const completed = await issuerRequest("/api/certificates/" +
        encodeURIComponent(registration.certificateId) + "/complete", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: "{}"
      });
      showRegistrationResult(registration.certificateId);
      form.reset();
      document.getElementById("file-name").textContent = "Choose a file or drag it here";
      setMessage(registrationMessage, "", "");
      if (document.body.dataset.currentPage === "dashboard") loadDashboard();
      window.history.replaceState(null, "", "#register");
      document.getElementById("created-id").dataset.verificationUrl = completed.verificationUrl;
    } catch (error) {
      setMessage(registrationMessage, error.message, "is-error");
    } finally {
      submit.disabled = false;
      submit.querySelector("span").textContent = "Register certificate";
    }
  });

  function mimeForName(name) {
    const extension = name.split(".").pop().toLowerCase();
    return { pdf: "application/pdf", png: "image/png", jpg: "image/jpeg", jpeg: "image/jpeg" }[extension] || "application/octet-stream";
  }

  function showRegistrationResult(certificateId) {
    const result = document.getElementById("registration-complete");
    const id = document.getElementById("created-id");
    id.textContent = certificateId;
    const verificationUrl = new URL(window.location.origin + "/#verify?certificateId=" + encodeURIComponent(certificateId));
    document.getElementById("open-verification").href = verificationUrl.pathname + verificationUrl.hash;
    const qrContainer = document.getElementById("qr-code");
    qrContainer.replaceChildren();
    if (window.QRCode) {
      qrContainer.classList.remove("qr-fallback");
      new window.QRCode(qrContainer, {
        text: verificationUrl.toString(),
        width: 144,
        height: 144,
        colorDark: "#142238",
        colorLight: "#ffffff",
        correctLevel: window.QRCode.CorrectLevel.M
      });
    } else {
      qrContainer.textContent = "QR library unavailable. Share the certificate ID instead.";
      qrContainer.classList.add("qr-fallback");
    }
    result.classList.remove("is-hidden");
    result.scrollIntoView({ behavior: "smooth", block: "nearest" });
  }

  document.getElementById("copy-id").addEventListener("click", async function () {
    try {
      await navigator.clipboard.writeText(document.getElementById("created-id").textContent);
      this.textContent = "✓";
      window.setTimeout(() => { this.textContent = "⧉"; }, 1400);
    } catch (error) {
      setMessage(registrationMessage, "Copy was blocked by the browser. Select the ID and copy it manually.", "is-error");
    }
  });

  document.getElementById("verification-form").addEventListener("submit", async function (event) {
    event.preventDefault();
    const form = event.currentTarget;
    const submit = form.querySelector('button[type="submit"]');
    submit.disabled = true;
    submit.querySelector("span").textContent = "Checking issuer record…";
    setMessage(verificationMessage, "Comparing the supplied details with the issuer's record…", "");
    try {
      const result = await request("/api/verify", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          certificateId: form.elements.certificateId.value.trim(),
          recipientName: form.elements.recipientName.value.trim()
        })
      });
      showVerificationResult(result);
      setMessage(verificationMessage, "", "");
    } catch (error) {
      setMessage(verificationMessage, error.message, "is-error");
      document.getElementById("verification-result").classList.add("is-hidden");
    } finally {
      submit.disabled = false;
      submit.querySelector("span").textContent = "Check certificate";
    }
  });

  function showVerificationResult(result) {
    const panel = document.getElementById("verification-result");
    const status = result.status;
    const tone = status === "VERIFIED" ? "verified" : status === "REVOKED" ? "revoked" : "not-found";
    if (status === "NOT_FOUND") {
      panel.innerHTML = '<div class="result-banner ' + tone + '"><span class="result-status-icon">?</span><span><strong>NO MATCHING RECORD</strong><small>' +
        escapeHtml(result.message) + '</small></span></div><p class="not-fraud-note">This result does not prove a certificate is fraudulent. Contact the issuing organisation if you think the details should be on record.</p>';
    } else {
      const certificate = result.certificate;
      const extra = status === "REVOKED"
        ? '<div class="record-detail"><span>Revoked on</span><strong>' + escapeHtml(formatDate(certificate.revokedAt)) + '</strong></div>' +
          (certificate.revocationReason ? '<div class="record-detail"><span>Reason provided</span><strong>' + escapeHtml(certificate.revocationReason) + '</strong></div>' : "")
        : '<div class="record-detail"><span>Document fingerprint</span><strong class="fingerprint">' + escapeHtml(certificate.documentSha256) + '</strong></div>';
      panel.innerHTML = '<div class="result-banner ' + tone + '"><span class="result-status-icon">' +
        (status === "VERIFIED" ? "✓" : "!") + '</span><span><strong>' + escapeHtml(status) +
        '</strong><small>' + (status === "VERIFIED" ? "The supplied holder name matches the registered issuer record." : "This certificate was registered but later revoked by its issuer.") +
        '</small></span></div><div class="record-details"><div class="record-detail"><span>Certificate ID</span><strong>' +
        escapeHtml(certificate.certificateId) + '</strong></div><div class="record-detail"><span>Certificate holder</span><strong>' +
        escapeHtml(certificate.recipientName) + '</strong></div><div class="record-detail"><span>Credential</span><strong>' +
        escapeHtml(certificate.certificateTitle) + '</strong></div><div class="record-detail"><span>Issuing organisation</span><strong>' +
        escapeHtml(certificate.issuerName) + '</strong></div><div class="record-detail"><span>Issue date</span><strong>' +
        escapeHtml(certificate.issueDate) + '</strong></div>' + extra + '</div>';
    }
    panel.classList.remove("is-hidden");
    panel.scrollIntoView({ behavior: "smooth", block: "nearest" });
  }

  function formatDate(value) {
    const parsed = new Date(value);
    return Number.isNaN(parsed.getTime()) ? value : parsed.toLocaleDateString();
  }

  window.addEventListener("hashchange", function () {
    const page = window.location.hash.slice(1).split("?")[0] || "home";
    showPage(page);
  });

  if (localDemo && !savedIssuerKey()) sessionStorage.setItem(issuerKeyStorage, "certify-local-demo");
  document.getElementById("issuer-key").value = savedIssuerKey();
  showPage(window.location.hash.slice(1).split("?")[0] || "home");
})();
