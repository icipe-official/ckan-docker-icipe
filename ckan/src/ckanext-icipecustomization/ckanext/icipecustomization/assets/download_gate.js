/*
 * Download gate (docs/specs/0004): solve an ALTCHA puzzle, trade the
 * solution for a one hour pass on this resource, then load the file.
 *
 * Runs on the standalone 403 challenge page ([data-icipe-dl-gate="page"]).
 * data-mode="download" is a download URL; data-mode="preview" is a view page
 * (the resource page's preview iframe, or the Fullscreen link), which
 * reloads into the real preview once the pass is set.
 *
 * Plain script, no CKAN module system, so it also runs on the standalone page.
 */
(function () {
  "use strict";

  // The CSRF retry flag counts as "we just reloaded" only this long, so an
  // old flag never blocks a later visit.
  var FLAG_MAX_AGE_MS = 30000;
  // When the reload hands back a file, the page stays put; say so after this.
  var STARTED_DELAY_MS = 2500;

  function readFlag(name) {
    try {
      var value = window.sessionStorage.getItem(name);
      window.sessionStorage.removeItem(name);
      return value !== null && Date.now() - Number(value) < FLAG_MAX_AGE_MS;
    } catch (e) {
      return false;
    }
  }

  function setFlag(name) {
    try {
      window.sessionStorage.setItem(name, String(Date.now()));
      return true;
    } catch (e) {
      return false; // storage blocked: callers must not loop
    }
  }

  function clearFlag(name) {
    try {
      window.sessionStorage.removeItem(name);
    } catch (e) {
      // storage blocked: nothing to clear
    }
  }

  // After a pass, ask our own URL (HEAD) whether the browser now sends the
  // pass cookie. Resolves to "ok", "cookies" (still 403) or "error".
  // Nothing is stored, so no stale state can outlive this page.
  function probePass() {
    return window
      .fetch(window.location.href, {
        method: "HEAD",
        credentials: "same-origin",
        cache: "no-store",
      })
      .then(function (resp) {
        if (resp.ok) {
          return "ok";
        }
        return resp.status === 403 ? "cookies" : "error";
      })
      .catch(function () {
        return "error";
      });
  }

  // POST the solution. Resolves to "ok", "invalid", "csrf" or "error".
  function requestPass(root, payload) {
    var body = new FormData();
    body.append("altcha", payload);
    return window
      .fetch(root.getAttribute("data-pass-url"), {
        method: "POST",
        body: body,
        credentials: "same-origin",
        headers: { "X-CSRFToken": root.getAttribute("data-csrf-token") },
      })
      .then(function (resp) {
        if (resp.status === 204) {
          return "ok";
        }
        if (resp.status !== 400) {
          return "error";
        }
        // Our own failures are JSON {"error": "invalid"}; any other 400 is
        // CKAN's CSRF page (expired token or Referer check).
        return resp
          .json()
          .then(function (data) {
            return data && data.error === "invalid" ? "invalid" : "csrf";
          })
          .catch(function () {
            return "csrf";
          });
      })
      .catch(function () {
        return "error";
      });
  }

  function show(root, name) {
    var nodes = root.querySelectorAll("[data-icipe-state]");
    for (var i = 0; i < nodes.length; i++) {
      nodes[i].hidden = nodes[i].getAttribute("data-icipe-state") !== name;
    }
  }

  function restartWidget(widget) {
    if (typeof widget.reset === "function") {
      widget.reset();
    }
    if (typeof widget.verify === "function") {
      widget.verify();
    }
  }

  // ---- Challenge page ----------------------------------------------------

  function initPage(root) {
    // Keyed by this page's path, not the resource: each preview iframe of
    // one resource has its own view URL, so they never read each other's.
    var csrfFlag = "icipe_dl_csrf:" + window.location.pathname;
    var widget = root.querySelector("altcha-widget");
    var retried = false;
    var isPreview = root.getAttribute("data-mode") === "preview";

    if (navigator.cookieEnabled === false) {
      if (widget) {
        widget.remove();
      }
      show(root, "cookies");
      return;
    }
    show(root, "solving");
    if (!widget) {
      return;
    }

    widget.addEventListener("verified", function (ev) {
      var payload = ev.detail && ev.detail.payload;
      requestPass(root, payload).then(function (result) {
        if (result !== "csrf") {
          clearFlag(csrfFlag); // the CSRF retry, if any, is over
        }
        if (result === "ok") {
          show(root, "loading");
          probePass().then(function (probe) {
            if (probe !== "ok") {
              // 403: the browser did not keep or send the pass cookie.
              // Stop here instead of reloading into the challenge again.
              show(root, probe === "cookies" ? "cookies" : "error");
              return;
            }
            window.location.reload();
            if (!isPreview) {
              // A file the browser saves leaves this page in place.
              window.setTimeout(function () {
                show(root, "started");
              }, STARTED_DELAY_MS);
            }
          });
        } else if (result === "csrf") {
          if (!readFlag(csrfFlag) && setFlag(csrfFlag)) {
            window.location.reload(); // once, for a fresh CSRF token
          } else {
            show(root, "error");
          }
        } else if (result === "invalid" && !retried) {
          retried = true;
          restartWidget(widget);
        } else {
          show(root, "error");
        }
      });
    });
  }

  function init() {
    var roots = document.querySelectorAll("[data-icipe-dl-gate]");
    for (var i = 0; i < roots.length; i++) {
      if (roots[i].getAttribute("data-icipe-dl-gate") === "page") {
        initPage(roots[i]);
      }
    }
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", init);
  } else {
    init();
  }
})();
