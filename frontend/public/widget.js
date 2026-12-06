(function () {
  if (typeof window === "undefined" || window.__ragifyWidgetLoaded) return;
  window.__ragifyWidgetLoaded = true;

  var currentScript =
    document.currentScript ||
    document.querySelector('script[data-assistant]');
  if (!currentScript) return;

  var slug = currentScript.getAttribute("data-assistant") || "";
  if (!slug) return;

  var scriptSrc = currentScript.getAttribute("src") || "";
  var derivedOrigin = "";
  try {
    derivedOrigin = new URL(scriptSrc, window.location.href).origin;
  } catch (e) {
    derivedOrigin = window.location.origin;
  }

  var apiBase = (currentScript.getAttribute("data-api-base") || derivedOrigin).replace(/\/+$/, "");
  var widgetTitle = currentScript.getAttribute("data-title") || "AI Assistant";
  var rawAccent = (currentScript.getAttribute("data-accent") || "").trim();
  var accent = /^#[0-9a-fA-F]{3,8}$/.test(rawAccent) ? rawAccent : "#C8F432";
  var storageKey = "ragify_widget_history_" + slug;

  function loadHistory() {
    try {
      var raw = sessionStorage.getItem(storageKey);
      return raw ? JSON.parse(raw) : [];
    } catch (e) {
      return [];
    }
  }

  function saveHistory(list) {
    try {
      sessionStorage.setItem(storageKey, JSON.stringify(list.slice(-12)));
    } catch (e) {}
  }

  var messages = loadHistory();
  if (!messages.length) {
    messages = [
      {
        role: "assistant",
        content: "Hi! Ask me anything from our knowledge base.",
        citations: [],
      },
    ];
  }

  // Create Shadow DOM host
  var host = document.createElement("div");
  host.id = "ragify-widget-host";
  host.style.position = "fixed";
  host.style.bottom = "20px";
  host.style.right = "20px";
  host.style.zIndex = "2147483000";
  document.body.appendChild(host);

  var shadow = host.attachShadow({ mode: "open" });

  var style = document.createElement("style");
  style.textContent =
    "* { box-sizing: border-box; font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif; }" +
    ".launcher { width: 56px; height: 56px; border-radius: 999px; border: none; background: " + accent + "; color: #09090B; cursor: pointer; box-shadow: 0 10px 28px rgba(0,0,0,0.35); display: flex; align-items: center; justify-content: center; transition: transform 0.15s ease; }" +
    ".launcher:hover { transform: scale(1.06); }" +
    ".panel { position: fixed; bottom: 88px; right: 20px; width: 370px; max-width: calc(100vw - 24px); height: 520px; max-height: calc(100vh - 110px); background: #0B0B0D; border: 1px solid #27272A; border-radius: 16px; display: none; flex-direction: column; overflow: hidden; box-shadow: 0 20px 50px rgba(0,0,0,0.55); color: #FAFAFA; }" +
    ".panel.open { display: flex; }" +
    ".header { padding: 14px 16px; background: #131316; border-bottom: 1px solid #27272A; display: flex; align-items: center; justify-content: space-between; }" +
    ".title { font-size: 14px; font-weight: 700; color: #FFFFFF; }" +
    ".subtitle { font-size: 11px; color: #A1A1AA; margin-top: 2px; }" +
    ".close-btn { background: transparent; border: none; color: #A1A1AA; font-size: 18px; cursor: pointer; padding: 4px 8px; }" +
    ".close-btn:hover { color: #FFFFFF; }" +
    ".messages { flex: 1; overflow-y: auto; padding: 14px; display: flex; flex-direction: column; gap: 10px; }" +
    ".msg { max-width: 85%; padding: 10px 13px; border-radius: 14px; font-size: 13px; line-height: 1.48; white-space: pre-wrap; word-break: break-word; }" +
    ".msg.user { align-self: flex-end; background: " + accent + "; color: #09090B; font-weight: 500; border-bottom-right-radius: 4px; }" +
    ".msg.assistant { align-self: flex-start; background: #131316; border: 1px solid #27272A; color: #FAFAFA; border-bottom-left-radius: 4px; }" +
    ".cites { margin-top: 6px; padding-top: 6px; border-top: 1px solid #27272A; display: flex; flex-wrap: wrap; gap: 4px; }" +
    ".cite { font-size: 10px; font-family: monospace; padding: 2px 6px; border-radius: 6px; background: #09090B; border: 1px solid #27272A; color: " + accent + "; }" +
    ".footer { padding: 10px; background: #131316; border-top: 1px solid #27272A; display: flex; gap: 8px; }" +
    ".input { flex: 1; background: #09090B; border: 1px solid #27272A; border-radius: 10px; padding: 8px 11px; color: #FFFFFF; font-size: 13px; outline: none; }" +
    ".input:focus { border-color: " + accent + "; }" +
    ".send { background: " + accent + "; color: #09090B; border: none; border-radius: 10px; padding: 0 14px; font-weight: 700; font-size: 12px; cursor: pointer; }" +
    ".send:disabled { opacity: 0.45; cursor: not-allowed; }";

  var panel = document.createElement("div");
  panel.className = "panel";
  panel.innerHTML =
    '<div class="header">' +
    '<div><div class="title" id="rw-title"></div><div class="subtitle">Grounded Knowledge Assistant</div></div>' +
    '<button class="close-btn" id="rw-close" aria-label="Close">&times;</button>' +
    "</div>" +
    '<div class="messages" id="rw-messages"></div>' +
    '<form class="footer" id="rw-form">' +
    '<input class="input" id="rw-input" type="text" placeholder="Ask a question..." autocomplete="off" />' +
    '<button class="send" id="rw-send" type="submit">Send</button>' +
    "</form>";

  var launcher = document.createElement("button");
  launcher.className = "launcher";
  launcher.setAttribute("aria-label", "Open AI Assistant");
  launcher.innerHTML =
    '<svg width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round">' +
    '<path d="M21 15a2 2 0 0 1-2 2H7l-4 4V5a2 2 0 0 1 2-2h14a2 2 0 0 1 2 2z"></path></svg>';

  shadow.appendChild(style);
  shadow.appendChild(panel);
  shadow.appendChild(launcher);

  var titleEl = shadow.getElementById("rw-title");
  titleEl.textContent = widgetTitle;
  var messagesEl = shadow.getElementById("rw-messages");
  var inputEl = shadow.getElementById("rw-input");
  var sendEl = shadow.getElementById("rw-send");
  var formEl = shadow.getElementById("rw-form");
  var closeEl = shadow.getElementById("rw-close");

  function formatSafeMarkdown(text) {
    var escaped = String(text || "")
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;");
    escaped = escaped.replace(/`([^`]+)`/g, '<code style="background:rgba(255,255,255,0.08);padding:1px 4px;border-radius:4px;font-family:monospace;font-size:12px;">$1</code>');
    escaped = escaped.replace(/\*\*([^*]+)\*\*/g, "<strong>$1</strong>");
    escaped = escaped.replace(/\[([^\]]+)\]\((https?:\/\/[^\s)]+)\)/g, '<a href="$2" target="_blank" rel="noopener noreferrer" style="color:' + accent + ';text-decoration:underline;">$1</a>');
    return escaped;
  }

  function renderMessages(isLoading) {
    messagesEl.innerHTML = "";
    messages.forEach(function (m) {
      var div = document.createElement("div");
      div.className = "msg " + (m.role === "user" ? "user" : "assistant");
      if (m.role === "assistant") {
        div.innerHTML = formatSafeMarkdown(m.content);
      } else {
        div.textContent = m.content;
      }

      if (m.citations && m.citations.length > 0) {
        var citesDiv = document.createElement("div");
        citesDiv.className = "cites";
        m.citations.slice(0, 4).forEach(function (c) {
          var badge = document.createElement("span");
          badge.className = "cite";
          badge.textContent = "[" + c.chunk_id + "] " + (c.source_name || c.title || "Source");
          citesDiv.appendChild(badge);
        });
        div.appendChild(citesDiv);
      }
      messagesEl.appendChild(div);
    });

    if (isLoading) {
      var loadingDiv = document.createElement("div");
      loadingDiv.className = "msg assistant";
      loadingDiv.textContent = "Thinking...";
      messagesEl.appendChild(loadingDiv);
    }
    messagesEl.scrollTop = messagesEl.scrollHeight;
  }

  renderMessages(false);

  launcher.addEventListener("click", function () {
    panel.classList.toggle("open");
    if (panel.classList.contains("open")) {
      inputEl.focus();
    }
  });

  closeEl.addEventListener("click", function () {
    panel.classList.remove("open");
  });

  formEl.addEventListener("submit", function (e) {
    e.preventDefault();
    var text = (inputEl.value || "").trim();
    if (!text) return;

    inputEl.value = "";
    sendEl.disabled = true;

    var historyPayload = messages.slice(-6).map(function (m) {
      return { role: m.role, content: m.content };
    });

    messages.push({ role: "user", content: text });
    saveHistory(messages);
    renderMessages(true);

    fetch(apiBase + "/api/v1/hosted/" + encodeURIComponent(slug) + "/chat", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ message: text, history: historyPayload }),
    })
      .then(function (res) {
        if (!res.ok) {
          return res
            .json()
            .catch(function () { return {}; })
            .then(function (err) {
              throw new Error(err.detail || "Assistant request failed (" + res.status + ")");
            });
        }
        return res.json();
      })
      .then(function (data) {
        if (data.assistant && data.assistant.name && widgetTitle === "AI Assistant") {
          titleEl.textContent = data.assistant.name;
        }
        messages.push({
          role: "assistant",
          content: data.answer || "No answer returned.",
          citations: data.citations || [],
        });
        saveHistory(messages);
      })
      .catch(function (err) {
        messages.push({
          role: "assistant",
          content: (err && err.message) || "Could not reach the assistant server. Please check your connection.",
          citations: [],
        });
      })
      .finally(function () {
        sendEl.disabled = false;
        renderMessages(false);
      });
  });
})();
