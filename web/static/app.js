// ---------------------------------------------------------------------------
// 1) Show/hide password buttons (the page works without JavaScript; buttons stay hidden then).
// ---------------------------------------------------------------------------
document.querySelectorAll("[data-toggle-password]").forEach(function (btn) {
  btn.hidden = false;
  btn.addEventListener("click", function () {
    var input = document.getElementById(btn.dataset.togglePassword);
    var show = input.type === "password";
    input.type = show ? "text" : "password";
    btn.textContent = show ? "پنهان" : "نمایش";
    btn.setAttribute("aria-pressed", show ? "true" : "false");
  });
});

// ---------------------------------------------------------------------------
// 2) Project form: label/hint of the price field follow the pricing type.
// ---------------------------------------------------------------------------
(function () {
  var select = document.querySelector("[data-pricing-select]");
  if (!select) return;
  var label = document.querySelector("[data-budget-label]");
  var hint = document.querySelector("[data-budget-hint]");
  function update() {
    var hourly = select.value === "hourly";
    if (label) label.textContent = hourly ? "نرخ ساعتی (تومان در ساعت)" : "بودجهٔ کل پروژه (تومان)";
    if (hint) hint.textContent = hourly ? "مبلغی که برای هر ساعت کار می‌پردازید." : "مبلغ کل انجام پروژه؛ باید بیشتر از صفر باشد.";
  }
  select.addEventListener("change", update);
  update();
})();

// ---------------------------------------------------------------------------
// 3) Frontend validation (the Backend validates again - this is only for fast feedback).
//    Forms with  data-validate  : required fields + positive whole numbers.
// ---------------------------------------------------------------------------
var FA_DIGITS = "۰۱۲۳۴۵۶۷۸۹", AR_DIGITS = "٠١٢٣٤٥٦٧٨٩";
function toAscii(text) {
  return text.replace(/[۰-۹]/g, function (d) { return FA_DIGITS.indexOf(d); })
             .replace(/[٠-٩]/g, function (d) { return AR_DIGITS.indexOf(d); })
             .replace(/[,٬\s]/g, "");
}
function setError(field, message) {
  var box = field.closest(".field");
  if (!box) return;
  var old = box.querySelector(".js-error");
  if (old) old.remove();
  box.classList.toggle("has-error", !!message);
  if (message) {
    var p = document.createElement("p");
    p.className = "msg error js-error";
    p.textContent = message;
    box.appendChild(p);
    field.setAttribute("aria-invalid", "true");
  } else {
    field.removeAttribute("aria-invalid");
  }
}
function validateForm(form) {
  var firstBad = null;
  form.querySelectorAll("input[name], textarea[name]").forEach(function (f) {
    if (f.type === "hidden" || f.type === "checkbox" || f.readOnly) return;
    var value = f.value.trim(), message = "";
    if (f.required && !value) {
      message = "این فیلد الزامی است.";
    } else if (value && f.getAttribute("inputmode") === "numeric") {
      var ascii = toAscii(value);
      if (/^-/.test(ascii)) message = "عدد نمی‌تواند منفی باشد.";
      else if (!/^\d+$/.test(ascii)) message = "یک عدد صحیح معتبر وارد کنید.";
      else if (parseInt(ascii, 10) <= 0) message = "عدد باید بیشتر از صفر باشد.";
    }
    setError(f, message);
    if (message && !firstBad) firstBad = f;
  });
  if (firstBad) firstBad.focus();
  return !firstBad;
}

// ---------------------------------------------------------------------------
// 4) Every POST form: confirm dialogs, loading state, protection against double submit.
// ---------------------------------------------------------------------------
document.querySelectorAll("form[method='post']").forEach(function (form) {
  form.addEventListener("submit", function (event) {
    if (form.dataset.submitting === "1") { event.preventDefault(); return; }   // second click ignored
    if (form.hasAttribute("data-validate") || form.querySelector("[inputmode='numeric']")) {
      if (!validateForm(form)) { event.preventDefault(); return; }
    }
    if (form.dataset.confirm && !window.confirm(form.dataset.confirm)) { event.preventDefault(); return; }

    form.dataset.submitting = "1";
    var submitter = event.submitter;
    if (submitter && submitter.name) {              // keep the clicked button's value (draft / publish)
      var hidden = document.createElement("input");
      hidden.type = "hidden"; hidden.name = submitter.name; hidden.value = submitter.value;
      form.appendChild(hidden);
    }
    form.setAttribute("aria-busy", "true");
    form.querySelectorAll("button[type='submit']").forEach(function (b) {
      b.dataset.label = b.textContent;
      if (b === submitter && form.dataset.busy) b.textContent = form.dataset.busy;
      b.disabled = true;
    });
  });
});

// Back button (page restored from cache): make the buttons usable again.
window.addEventListener("pageshow", function () {
  document.querySelectorAll("form[data-submitting='1']").forEach(function (form) {
    form.dataset.submitting = "0";
    form.removeAttribute("aria-busy");
    form.querySelectorAll("button[type='submit']").forEach(function (b) {
      b.disabled = false;
      if (b.dataset.label) b.textContent = b.dataset.label;
    });
  });
});

// ---------------------------------------------------------------------------
// 5) LIVE SEARCH + AUTOCOMPLETE on the project list (works without JavaScript too: normal GET form).
// ---------------------------------------------------------------------------
(function () {
  var form = document.querySelector("[data-live-search]");
  if (!form) return;
  var results = document.getElementById("results");
  var q = form.querySelector("[name=q]");
  var list = document.getElementById("q-suggestions");
  var timer = null, controller = null, suggestTimer = null;

  function currentQuery() { return new URLSearchParams(new FormData(form)).toString(); }

  function run() {
    if (controller) controller.abort();                       // cancel the previous (slower) request
    controller = new AbortController();
    var query = currentQuery();
    results.classList.add("is-loading");
    results.setAttribute("aria-busy", "true");
    fetch(form.dataset.fragmentUrl + "?" + query + "&fragment=1",
          { signal: controller.signal, credentials: "same-origin", headers: { "X-Requested-With": "fetch" } })
      .then(function (r) { if (!r.ok) throw new Error("bad status"); return r.text(); })
      .then(function (html) {
        results.innerHTML = html;
        results.classList.remove("is-loading");
        results.removeAttribute("aria-busy");
        history.replaceState(null, "", form.dataset.fragmentUrl + "?" + query);   // shareable URL
      })
      .catch(function (err) {
        if (err.name === "AbortError") return;
        results.classList.remove("is-loading");
        results.innerHTML = '<div class="empty"><p>خطا در دریافت نتایج. دوباره تلاش کنید.</p></div>';
      });
  }

  q.addEventListener("input", function () { clearTimeout(timer); timer = setTimeout(run, 300); });   // debounce
  form.querySelectorAll("select").forEach(function (s) { s.addEventListener("change", run); });
  form.addEventListener("submit", function (e) { e.preventDefault(); run(); });

  // Autocomplete: suggestions for the <datalist> (keyboard + screen-reader friendly)
  q.addEventListener("input", function () {
    clearTimeout(suggestTimer);
    var value = q.value.trim();
    if (value.length < 2) { list.innerHTML = ""; return; }
    suggestTimer = setTimeout(function () {
      fetch(form.dataset.suggestUrl + "?q=" + encodeURIComponent(value), { credentials: "same-origin" })
        .then(function (r) { return r.json(); })
        .then(function (items) {
          list.innerHTML = "";
          items.forEach(function (text) { var o = document.createElement("option"); o.value = text; list.appendChild(o); });
        })
        .catch(function () {});
    }, 200);
  });
})();

// ---------------------------------------------------------------------------
// 6) Workspace: new messages appear WITHOUT reloading the page (polling every 4 seconds).
// ---------------------------------------------------------------------------
(function () {
  var box = document.getElementById("message-list");
  if (!box || !box.dataset.pollUrl) return;
  var last = parseInt(box.dataset.lastId || "0", 10);
  box.scrollTop = box.scrollHeight;

  function addBubble(m) {
    var empty = document.getElementById("no-messages");
    if (empty) empty.remove();
    var bubble = document.createElement("div");
    bubble.className = "bubble " + (m.mine ? "mine" : "theirs unread");
    bubble.dataset.id = m.id;
    var head = document.createElement("div"); head.className = "bubble-head";
    var who = document.createElement("strong"); who.textContent = m.sender;
    var when = document.createElement("span"); when.className = "muted"; when.textContent = " " + m.time;
    head.appendChild(who); head.appendChild(when);
    var body = document.createElement("div"); body.className = "prewrap"; body.textContent = m.body;   // textContent = safe
    bubble.appendChild(head); bubble.appendChild(body);
    box.appendChild(bubble);
  }

  function poll() {
    if (document.hidden) return;
    fetch(box.dataset.pollUrl + "?after=" + last, { credentials: "same-origin" })
      .then(function (r) { return r.ok ? r.json() : null; })
      .then(function (data) {
        if (!data) return;
        if (data.messages.length) {
          data.messages.forEach(function (m) { addBubble(m); last = Math.max(last, m.id); });
          box.scrollTop = box.scrollHeight;
        }
        (data.read_ids || []).forEach(function (id) {       // my messages the other side has now read
          var tick = box.querySelector('.bubble.mine[data-id="' + id + '"] .ticks');
          if (tick && tick.dataset.read !== "1") { tick.dataset.read = "1"; tick.textContent = "✓✓ خوانده شد"; }
        });
      })
      .catch(function () {});
  }
  setInterval(poll, 4000);
})();
