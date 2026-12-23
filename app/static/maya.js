(() => {
  const root = document.getElementById("maya-root");
  if (!root) return;
  if (window.self !== window.top) { root.remove(); return; }

  const launcher = document.getElementById("maya-launcher");
  const panel = document.getElementById("maya-panel");
  const closeBtn = document.getElementById("maya-close");
  const form = document.getElementById("maya-form");
  const input = document.getElementById("maya-input");
  const messages = document.getElementById("maya-messages");
  const chips = document.getElementById("maya-chips");
  const channelEls = [...root.querySelectorAll(".maya-channel")];
  let seeded = false;

  function scrollEnd() { messages.scrollTop = messages.scrollHeight; }

  function bubble(text, who, tag) {
    const el = document.createElement("div");
    el.className = "maya-msg " + (who === "user" ? "from-user" : "from-maya");
    el.textContent = text;
    if (tag) {
      const t = document.createElement("span");
      t.className = "maya-tag";
      t.textContent = tag;
      el.appendChild(t);
    }
    messages.appendChild(el);
    scrollEnd();
    return el;
  }

  function typingBubble() {
    const el = document.createElement("div");
    el.className = "maya-msg from-maya";
    el.innerHTML = '<span class="maya-typing" aria-label="Maya is typing"><i></i><i></i><i></i></span>';
    messages.appendChild(el);
    scrollEnd();
    return el;
  }

  function flashChannels() {
    channelEls.forEach((el, i) => {
      el.classList.remove("is-sent");
      setTimeout(() => el.classList.add("is-sent"), 250 + i * 280);
    });
    setTimeout(() => channelEls.forEach((el) => el.classList.remove("is-sent")), 5200);
  }

  function replyFor(raw) {
    const q = raw.toLowerCase();
    if (/\b(hi|hello|hey|who are you|what can you do|help)\b/.test(q)) {
      return {
        text: "Hi, I'm Maya, your demo operations assistant. I can assess what's going on across the forecast and healthcare demos, explain the validation metrics, or draft a mock reminder for Chat, Email and Microsoft Teams.\n\nTry: \"what's going on?\" or \"send a reminder to the team\"."
      };
    }
    if (/(remind|reminder|notify|email|teams|message|ping|alert|send|schedule)/.test(q)) {
      flashChannels();
      return {
        text: "Reminder drafted (mock): \"Review today's forecast and capacity plan before the afternoon huddle.\"\n\nI would deliver this to Chat, Email and Microsoft Teams. Nothing was actually sent - these are mock channel icons.",
        tag: "MOCK REMINDER · CHAT · EMAIL · TEAMS",
        channels: true
      };
    }
    if (/(forecast|backtest|model|champion|accuracy|rmse|coverage|workbench|sarimax|histgb)/.test(q)) {
      return {
        text: "Forecasting check: every adapter is ranked on the same expanding-window rolling-origin h-step backtests. Backtest folds carry covariates forward from each origin, and interval coverage is scored leave-one-origin-out so it is out-of-sample.\n\nOpen the Forecasting Workbench tab to upload a CSV and run the 3-step approval flow.",
        tag: "MOCK ASSESSMENT"
      };
    }
    if (/(health|capacity|chair|infusion|clinic|patient|hospital|utilization)/.test(q)) {
      return {
        text: "Healthcare check: the command centre forecasts scheduled appointments, attended visits, cancellations and chair-hours on deterministic synthetic infusion data. It shows an 80% prediction interval, a capacity-risk panel with flagged dates, a seasonal-naive comparison and methodology disclosures.\n\nOpen the Healthcare Command Centre tab to explore it.",
        tag: "SYNTHETIC DATA ONLY"
      };
    }
    if (/(assess|going on|status|summary|overview|report|brief|everything|happening|what.*up)/.test(q)) {
      return {
        text: "Assessment (demo snapshot):\n- Forecasting: rolling-origin h-step metrics, carry-forward covariates and out-of-sample interval coverage are in place.\n- Healthcare: 14-day visit and chair-hour forecasts with 80% confidence bands, capacity-risk signals and an accuracy comparison on synthetic data.\n- Reminders: Chat, Email and Teams are mock channels only - no real messages are sent.\n\nAsk me about forecast quality, healthcare capacity, or send a mock reminder.",
        tag: "MOCK ASSESSMENT"
      };
    }
    if (/(login|sign in|password|credential|google)/.test(q)) {
      return {
        text: "Use the simple demo sign-in with username test and password test. No Google account is required; after signing in you land back on the main page."
      };
    }
    return {
      text: "I can assess what's going on, summarize the forecast or healthcare demos, or draft a mock reminder for Chat, Email and Microsoft Teams. Tap a quick action or ask me in your own words.",
      tag: "MOCK ONLY"
    };
  }

  function respondTo(text) {
    bubble(text, "user");
    root.classList.add("is-thinking");
    const typing = typingBubble();
    const reply = replyFor(text);
    const delay = 650 + Math.min(900, text.length * 18);
    setTimeout(() => {
      typing.remove();
      root.classList.remove("is-thinking");
      if (reply.channels) flashChannels();
      bubble(reply.text, "maya", reply.tag);
    }, delay);
  }

  function openPanel() {
    panel.hidden = false;
    launcher.setAttribute("aria-expanded", "true");
    if (!seeded) {
      seeded = true;
      bubble(
        "Hi, I'm Maya. I can assess what's going on, explain the forecasting and healthcare demos, and prepare mock reminders for Chat, Email and Microsoft Teams. How can I help?",
        "maya",
        "DEMO ASSISTANT"
      );
    }
    setTimeout(() => input.focus(), 60);
  }

  function closePanel() {
    panel.hidden = true;
    launcher.setAttribute("aria-expanded", "false");
    launcher.focus();
  }

  launcher.addEventListener("click", openPanel);
  closeBtn.addEventListener("click", closePanel);
  document.addEventListener("keydown", (event) => {
    if (event.key === "Escape" && !panel.hidden) closePanel();
  });
  form.addEventListener("submit", (event) => {
    event.preventDefault();
    const value = input.value.trim();
    if (!value) return;
    input.value = "";
    respondTo(value);
  });
  chips.addEventListener("click", (event) => {
    const btn = event.target.closest("button[data-q]");
    if (!btn) return;
    respondTo(btn.dataset.q);
  });
})();
