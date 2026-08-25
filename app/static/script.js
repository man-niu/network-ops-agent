"use strict";

// ════════════════════════════════════════
//   DOM refs
// ════════════════════════════════════════

const $ = (id) => document.getElementById(id);
const DOM = {
  chatArea: $("chat-area"),
  inputBox: $("input-box"),
  btnSend: $("btn-send"),
  btnImage: $("btn-image"),
  imageInput: $("image-input"),
  imagePreviewBar: $("image-preview-bar"),
  imageFilename: $("image-filename"),
  btnRemoveImage: $("btn-remove-image"),
  modelSelect: $("model-select"),
  deviceSelect: $("device-select"),
  btnStats: $("btn-stats"),
  statsModal: $("stats-modal"),
  welcome: $("welcome-screen"),
  autoPanel: $("autocomplete-panel"),
  historyList: $("history-list"),
};

// ════════════════════════════════════════
//   State
// ════════════════════════════════════════

let pendingImage = null;
let pendingImageName = "";
let loadingCount = 0;
let historyItems = []; // recent queries
let cmdHistory = []; // command autocomplete database
let autoCompleteIdx = -1;

// ════════════════════════════════════════
//   Command database
// ════════════════════════════════════════

const COMMANDS = {
  cisco: [
    { cmd: "show vlan brief", desc: "查看所有 VLAN 简要信息" },
    { cmd: "show vlan", desc: "查看 VLAN 详细信息" },
    { cmd: "show interfaces", desc: "查看接口状态" },
    { cmd: "show interfaces status", desc: "查看接口状态汇总" },
    { cmd: "show running-config", desc: "查看运行配置" },
    { cmd: "show startup-config", desc: "查看启动配置" },
    { cmd: "show ip interface brief", desc: "查看三层接口状态" },
    { cmd: "show ip route", desc: "查看路由表" },
    { cmd: "show ip ospf neighbor", desc: "查看 OSPF 邻居" },
    { cmd: "show ip bgp summary", desc: "查看 BGP 摘要" },
    { cmd: "show mac address-table", desc: "查看 MAC 地址表" },
    { cmd: "show spanning-tree", desc: "查看 STP 状态" },
    { cmd: "show cdp neighbors", desc: "查看 CDP 邻居" },
    { cmd: "show lldp neighbors", desc: "查看 LLDP 邻居" },
    { cmd: "show logging", desc: "查看系统日志" },
    { cmd: "configure terminal", desc: "进入全局配置模式" },
    { cmd: "interface GigabitEthernet0/1", desc: "进入接口配置" },
    { cmd: "switchport mode access", desc: "设置接口为 Access 模式" },
    { cmd: "switchport mode trunk", desc: "设置接口为 Trunk 模式" },
  ],
  huawei: [
    { cmd: "display vlan", desc: "查看 VLAN 信息" },
    { cmd: "display interface brief", desc: "查看接口状态" },
    { cmd: "display current-configuration", desc: "查看当前配置" },
    { cmd: "display ip interface brief", desc: "查看三层接口" },
    { cmd: "display ip routing-table", desc: "查看路由表" },
    { cmd: "display ospf peer", desc: "查看 OSPF 邻居" },
    { cmd: "display bgp peer", desc: "查看 BGP 邻居" },
    { cmd: "display mac-address", desc: "查看 MAC 地址表" },
    { cmd: "display stp", desc: "查看 STP 状态" },
    { cmd: "system-view", desc: "进入系统视图" },
  ],
  h3c: [
    { cmd: "display vlan", desc: "查看 VLAN" },
    { cmd: "display interface brief", desc: "查看接口状态" },
    { cmd: "display current-configuration", desc: "查看配置" },
    { cmd: "display ip routing-table", desc: "查看路由表" },
    { cmd: "system-view", desc: "进入系统视图" },
  ],
};

// ════════════════════════════════════════
//   Auto-resize textarea
// ════════════════════════════════════════

DOM.inputBox.addEventListener("input", () => {
  DOM.inputBox.style.height = "auto";
  DOM.inputBox.style.height = Math.min(DOM.inputBox.scrollHeight, 120) + "px";
  handleAutoComplete();
});

// ════════════════════════════════════════
//   Image upload
// ════════════════════════════════════════

DOM.btnImage.addEventListener("click", () => DOM.imageInput.click());

DOM.imageInput.addEventListener("change", (e) => {
  const file = e.target.files[0];
  if (!file) return;
  pendingImage = file;
  pendingImageName = file.name;
  DOM.imageFilename.textContent = "📎 " + file.name;
  DOM.imagePreviewBar.classList.remove("hidden");
});

DOM.btnRemoveImage.addEventListener("click", clearImage);

function clearImage() {
  pendingImage = null;
  pendingImageName = "";
  DOM.imageInput.value = "";
  DOM.imagePreviewBar.classList.add("hidden");
}

// ── Paste image ──
document.addEventListener("paste", (e) => {
  let imgFile = null;
  const items = e.clipboardData?.items;
  if (items) {
    for (const item of items) {
      if (item.type.startsWith("image/")) { imgFile = item.getAsFile(); break; }
    }
  }
  if (!imgFile && e.clipboardData?.files?.length) {
    for (const f of e.clipboardData.files) {
      if (f.type.startsWith("image/")) { imgFile = f; break; }
    }
  }
  if (imgFile) {
    e.preventDefault();
    pendingImage = imgFile;
    pendingImageName = imgFile.name || "粘贴图片.png";
    DOM.imageFilename.textContent = "📋 " + pendingImageName;
    DOM.imagePreviewBar.classList.remove("hidden");
  }
});

// ════════════════════════════════════════
//   Auto-complete
// ════════════════════════════════════════

function handleAutoComplete() {
  const text = DOM.inputBox.value;
  const cursor = DOM.inputBox.selectionStart;
  const beforeCursor = text.slice(0, cursor);

  // # trigger
  const hashIdx = beforeCursor.lastIndexOf("#");
  if (hashIdx >= 0) {
    const query = beforeCursor.slice(hashIdx + 1).toLowerCase();
    showSuggestions(query, "#");
    return;
  }

  // General command suggestions (2+ chars)
  const trimmed = text.trim().toLowerCase();
  if (trimmed.length >= 2 && !text.includes("#")) {
    showSuggestions(trimmed, "");
    return;
  }

  DOM.autoPanel.classList.add("hidden");
}

function showSuggestions(query, mode) {
  if (!query) { DOM.autoPanel.classList.add("hidden"); return; }

  const vendor = DOM.deviceSelect.value;
  const allCmds = vendor === "auto"
    ? Object.values(COMMANDS).flat()
    : COMMANDS[vendor] || [];

  const matches = allCmds.filter(c => c.cmd.toLowerCase().includes(query));

  if (matches.length === 0 || matches.length > 15) {
    DOM.autoPanel.classList.add("hidden");
    return;
  }

  autoCompleteIdx = -1;
  DOM.autoPanel.innerHTML = matches.map(c =>
    `<div class="autocomplete-item" data-cmd="${escHtml(c.cmd)}">
      <span class="cmd-name">${escHtml(c.cmd)}</span>
      <span class="cmd-desc">${escHtml(c.desc)}</span>
    </div>`
  ).join("");
  DOM.autoPanel.classList.remove("hidden");

  // Click handler
  DOM.autoPanel.querySelectorAll(".autocomplete-item").forEach(el => {
    el.addEventListener("click", () => {
      insertCommand(el.dataset.cmd);
    });
  });
}

function insertCommand(cmd) {
  const text = DOM.inputBox.value;
  const cursor = DOM.inputBox.selectionStart;
  const hashIdx = text.lastIndexOf("#", cursor);
  if (hashIdx >= 0) {
    // Replace #query with command
    const before = text.slice(0, hashIdx);
    const after = text.slice(cursor);
    DOM.inputBox.value = before + cmd + after;
  } else {
    DOM.inputBox.value = cmd + " ";
  }
  DOM.inputBox.focus();
  DOM.autoPanel.classList.add("hidden");
}

// Arrow keys for autocomplete
DOM.inputBox.addEventListener("keydown", (e) => {
  const items = DOM.autoPanel.querySelectorAll(".autocomplete-item");
  if (items.length === 0 || DOM.autoPanel.classList.contains("hidden")) return;

  if (e.key === "ArrowDown") {
    e.preventDefault();
    autoCompleteIdx = Math.min(autoCompleteIdx + 1, items.length - 1);
    updateActive(items);
  } else if (e.key === "ArrowUp") {
    e.preventDefault();
    autoCompleteIdx = Math.max(autoCompleteIdx - 1, -1);
    updateActive(items);
  } else if (e.key === "Enter" || e.key === "Tab") {
    if (autoCompleteIdx >= 0 && items[autoCompleteIdx]) {
      e.preventDefault();
      insertCommand(items[autoCompleteIdx].dataset.cmd);
    }
  }
});

function updateActive(items) {
  items.forEach((el, i) => el.classList.toggle("active", i === autoCompleteIdx));
  if (autoCompleteIdx >= 0 && items[autoCompleteIdx]) {
    items[autoCompleteIdx].scrollIntoView({ block: "nearest" });
  }
}

// ════════════════════════════════════════
//   Sidebar interactions
// ════════════════════════════════════════

// Brand buttons
document.querySelectorAll(".brand-btn").forEach(btn => {
  btn.addEventListener("click", () => {
    const vendor = btn.dataset.vendor;
    DOM.deviceSelect.value = vendor;
    sendQuickQuery(`请输入 ${vendor} 设备的相关命令`);
  });
});

// Category buttons
document.querySelectorAll(".category-btn").forEach(btn => {
  btn.addEventListener("click", () => {
    const query = btn.dataset.query;
    DOM.inputBox.value = "";
    sendQuickQuery(query);
  });
});

function sendQuickQuery(query) {
  DOM.inputBox.value = query;
  sendMessage();
}

// ════════════════════════════════════════
//   Send message
// ════════════════════════════════════════

async function sendMessage() {
  const text = DOM.inputBox.value.trim();
  if (!text && !pendingImage) return;

  DOM.btnSend.disabled = true;
  hideWelcome();
  addUserMessage(text, pendingImageName || null);

  // Add to history
  if (text) addHistory(text);

  DOM.inputBox.value = "";
  DOM.inputBox.style.height = "auto";
  DOM.autoPanel.classList.add("hidden");

  const imageFile = pendingImage;
  const imgName = pendingImageName;
  clearImage();

  const loadingId = addLoadingMessage();

  try {
    const model = DOM.modelSelect.value;
    const device = DOM.deviceSelect.value;
    let fullText = device !== "auto" ? `[${device}] ${text}` : text;
    if (imageFile && !fullText.trim()) fullText = "请分析这张图片中的配置或信息";

    let data;
    if (imageFile) {
      const formData = new FormData();
      formData.append("question", fullText);
      formData.append("model", model);
      formData.append("image", imageFile, imgName || "image.png");

      const resp = await fetch("/api/chat/with-image", { method: "POST", body: formData });
      if (!resp.ok) {
        const body = await resp.json().catch(() => null);
        const error = new Error("HTTP " + resp.status);
        error.userMessage = formatApiError(body);
        throw error;
      }
      data = await resp.json();
    } else {
      const resp = await fetch("/api/chat", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ messages: [{ role: "user", content: fullText }], model }),
      });
      if (!resp.ok) {
        const body = await resp.json().catch(() => null);
        const error = new Error("HTTP " + resp.status);
        error.userMessage = formatApiError(body);
        throw error;
      }
      data = await resp.json();
    }

    removeLoadingMessage(loadingId);
    updateAgentStatus(data);
    addAssistantMessage(data.reply || "(空回复)", data.sources || [], data);
  } catch (err) {
    removeLoadingMessage(loadingId);
    const message = err.userMessage || err.message;
    addAssistantMessage("**请求失败**: " + message, []);
  } finally {
    DOM.btnSend.disabled = false;
    DOM.inputBox.focus();
  }
}

DOM.btnSend.addEventListener("click", sendMessage);

DOM.inputBox.addEventListener("keydown", (e) => {
  if (e.key === "Enter" && !e.shiftKey && !e.ctrlKey) {
    e.preventDefault();
    sendMessage();
  }
});

// ════════════════════════════════════════
//   Chat UI helpers
// ════════════════════════════════════════

function hideWelcome() {
  const w = DOM.chatArea.querySelector(".welcome");
  if (w) w.remove();
}

function addUserMessage(text, imageName) {
  const div = createEl("div", "message user");
  let inner = "";
  if (imageName) inner += `<div style="font-size:12px;opacity:.7;margin-bottom:4px;">📷 ${escHtml(imageName)}</div>`;
  if (text) inner += `<div>${escHtml(text)}</div>`;
  div.innerHTML = `<div class="message-avatar">U</div><div class="message-content">${inner}</div>`;
  DOM.chatArea.appendChild(div);
  scrollBottom();
}

function addAssistantMessage(text, sources, agentData = {}) {
  const div = createEl("div", "message assistant");
  const html = renderMarkdown(text);
  let srcHtml = "";
  if (sources && sources.length) {
    srcHtml = `<div class="message-sources">📖 来源: ${sources.map(s => `<span>${escHtml(s)}</span>`).join(" ")}</div>`;
  }
  const statusHtml = formatAgentStatus(agentData);
  div.innerHTML = `<div class="message-avatar">A</div><div class="message-content">${html}${statusHtml}${srcHtml}</div>`;

  // After render, wire up interactive elements
  DOM.chatArea.appendChild(div);
  wireMessageInteractions(div);
  scrollBottom();
}

let loadingCounter = 0;

function addLoadingMessage() {
  const id = "load-" + (++loadingCounter);
  const div = createEl("div", "message assistant");
  div.id = id;
  div.innerHTML = `<div class="message-avatar">A</div><div class="message-content"><div class="loading-dots"><span></span><span></span><span></span></div></div>`;
  DOM.chatArea.appendChild(div);
  scrollBottom();
  return id;
}

function removeLoadingMessage(id) {
  const el = document.getElementById(id);
  if (el) el.remove();
}

function formatApiError(response) {
  const error = response?.error;
  if (!error) return "服务请求失败";
  return error.trace_id ? `${error.message}（追踪 ID: ${error.trace_id}）` : error.message;
}

function formatAgentStatus(data) {
  if (!data || (!data.steps && data.evidence_score === undefined && !data.risk_level)) return "";
  const steps = (data.steps || [])
    .map(step => `<span class="agent-step ${escHtml(step.status || "completed")}">${escHtml(step.name || "处理中")}</span>`)
    .join("");
  const evidence = data.evidence_score === undefined ? "" : `证据 ${Math.round(data.evidence_score * 100)}%`;
  const risk = data.risk_level ? `风险 ${data.risk_level}` : "";
  const fallback = (data.fallbacks || []).length ? `已降级 ${data.fallbacks.length} 次` : "";
  const trace = data.trace_id ? `追踪 ${escHtml(data.trace_id)}` : "";
  return `<div class="agent-result"><div class="agent-step-list">${steps}</div><div class="agent-result-meta">${[evidence, risk, fallback, trace].filter(Boolean).map(escHtml).join(" · ")}</div></div>`;
}

function updateAgentStatus(data) {
  const panel = $("agent-status");
  if (!panel) return;
  const emptyEl = document.getElementById("agent-empty");
  const hasData = data && (data.steps?.length || data.evidence_score !== undefined || data.risk_level);
  if (!hasData) {
    panel.classList.add("hidden");
    if (emptyEl) emptyEl.classList.remove("hidden");
    return;
  }
  $("agent-steps").innerHTML = (data.steps || [])
    .map(step => `<span class="agent-step ${escHtml(step.status || "completed")}">${escHtml(step.name || "处理中")}</span>`)
    .join("");
  $("agent-evidence").textContent = data.evidence_score === undefined ? "" : `证据 ${Math.round(data.evidence_score * 100)}%`;
  $("agent-risk").textContent = data.risk_level ? `风险 ${data.risk_level}` : "";
  $("agent-fallbacks").textContent = data.fallbacks?.length ? `已降级 ${data.fallbacks.length} 次` : "";
  panel.classList.remove("hidden");
  if (emptyEl) emptyEl.classList.add("hidden");
}

function scrollBottom() {
  DOM.chatArea.scrollTop = DOM.chatArea.scrollHeight;
}

// ════════════════════════════════════════
//   Markdown renderer
// ════════════════════════════════════════

function renderMarkdown(text) {
  let html = escHtml(text);

  // Code blocks → with copy button
  html = html.replace(/```(\w*)\n([\s\S]*?)```/g, (_, lang, code) => {
    const langAttr = lang ? ` class="language-${escHtml(lang)}"` : "";
    const codeTrim = code.trim();
    const btnId = "cb-" + (++loadingCounter);
    return `<pre><button class="copy-btn" onclick="copyCode('${escHtml(codeTrim.replace(/'/g, "\\'"))}', this)">📋 复制</button><code${langAttr}>${escHtml(codeTrim)}</code></pre>`;
  });

  // Inline code → make clickable for commands
  html = html.replace(/`([^`]+)`/g, (_, code) => {
    const c = code.trim();
    if (c.includes(" ") || c.startsWith("/")) {
      return `<code>${c}</code>`;
    }
    return `<span class="cmd-pill" onclick="insertCommand('${c.replace(/'/g, "\\'")}')">${c}</span>`;
  });

  // Bold
  html = html.replace(/\*\*(.+?)\*\*/g, "<strong>$1</strong>");
  html = html.replace(/_(.+?)_/g, "<em>$1</em>");

  // Lines starting with # → step headers
  html = html.replace(/^##\s+(.+)$/gm, '<div class="step-block"><div class="step-header"><span class="step-arrow">▼</span> $1</div><div class="step-body">');
  
  // Close any open step blocks
  // (Simple approach: just replace closing context with step body end)
  // Actually, let's handle steps differently in the wire function

  // Unordered lists
  html = html.replace(/^- (.+)$/gm, "<li>$1</li>");
  html = html.replace(/(<li>.*?<\/li>\n?)+/g, "<ul>$&</ul>");

  // Ordered lists
  html = html.replace(/^\d+\. (.+)$/gm, "<li>$1</li>");
  html = html.replace(/(?:^<li>.*?<\/li>$\n?)+/gm, match => {
    if (!match.startsWith("<ol>")) return "<ol>" + match + "</ol>";
    return match;
  });

  // Line breaks
  html = html.replace(/\n\n/g, "</p><p>");
  html = html.replace(/\n/g, "<br>");

  return "<p>" + html + "</p>";
}

// ════════════════════════════════════════
//   Wire message interactions
// ════════════════════════════════════════

function wireMessageInteractions(container) {
  // Expand/collapse for long replies
  const textContent = container.textContent.length;
  if (textContent > 500) {
    const content = container.querySelector(".message-content");
    if (!content) return;
    const wrapper = createEl("div", "reply-collapsed");
    while (content.firstChild) wrapper.appendChild(content.firstChild);
    content.appendChild(wrapper);

    const btn = createEl("button", "expand-btn");
    btn.textContent = "展开全文 ▼";
    btn.addEventListener("click", () => {
      const collapsed = content.querySelector(".reply-collapsed");
      if (collapsed) {
        collapsed.classList.remove("reply-collapsed");
        collapsed.style.maxHeight = "none";
        btn.textContent = "收起 ▲";
        btn.addEventListener("click", () => {
          collapsed.classList.add("reply-collapsed");
          btn.textContent = "展开全文 ▼";
        }, { once: true });
      }
    });
    content.appendChild(btn);
  }

  // Convert step-like patterns to collapsible blocks
  container.querySelectorAll("strong").forEach(el => {
    if (/^步骤\s*\d/i.test(el.textContent) || /^Step\s*\d/i.test(el.textContent)) {
      const parent = el.closest("p");
      if (!parent || parent.querySelector(".step-block")) return;
      const block = createEl("div", "step-block");
      const header = createEl("div", "step-header");
      header.innerHTML = '<span class="step-arrow">▼</span> ' + el.textContent;
      header.dataset.expanded = "true";
      header.addEventListener("click", () => {
        const body = block.querySelector(".step-body");
        const arrow = header.querySelector(".step-arrow");
        if (body) {
          body.classList.toggle("hidden");
          arrow.style.transform = body.classList.contains("hidden") ? "rotate(-90deg)" : "";
        }
      });
      block.appendChild(header);
      const body = createEl("div", "step-body");
      // Move remaining siblings into body
      let next = parent.nextElementSibling;
      const siblings = [];
      while (next && next.tagName !== "STRONG" && !(/^步骤\s*\d/i.test(next.textContent) || /^Step\s*\d/i.test(next.textContent))) {
        siblings.push(next);
        next = next.nextElementSibling;
      }
      siblings.forEach(s => body.appendChild(s.cloneNode(true)));
      if (siblings.length === 0) body.innerHTML = parent.innerHTML.replace(el.outerHTML, "").trim();
      block.appendChild(body);
      parent.replaceWith(block);
    }
  });
}

// ════════════════════════════════════════
//   Clipboard helper
// ════════════════════════════════════════

window.copyCode = function(code, btn) {
  navigator.clipboard.writeText(code).then(() => {
    btn.textContent = "✓ 已复制";
    btn.classList.add("copied");
    setTimeout(() => {
      btn.textContent = "📋 复制";
      btn.classList.remove("copied");
    }, 2000);
  });
};

// ════════════════════════════════════════
//   History
// ════════════════════════════════════════

function addHistory(text) {
  const short = text.length > 30 ? text.slice(0, 30) + "…" : text;
  // Avoid duplicates
  if (historyItems.includes(short)) return;
  historyItems.unshift(short);
  if (historyItems.length > 20) historyItems.pop();
  renderHistory();
}

function renderHistory() {
  if (historyItems.length === 0) {
    DOM.historyList.innerHTML = '<div class="history-empty">暂无对话记录</div>';
    return;
  }
  DOM.historyList.innerHTML = historyItems.map(h =>
    `<div class="history-item" onclick="DOM.inputBox.value='${escHtml(h).replace(/'/g, "\\'")}'">${escHtml(h)}</div>`
  ).join("");
}

// ════════════════════════════════════════
//   Device selector
// ════════════════════════════════════════

DOM.deviceSelect.addEventListener("change", () => {
  // Update placeholder text
  const device = DOM.deviceSelect.value;
  if (device === "auto") {
    DOM.inputBox.placeholder = "输入命令或描述故障… (# 速查命令)";
  } else {
    DOM.inputBox.placeholder = `${device} 设备 — 输入命令或描述故障…`;
  }
});

// ════════════════════════════════════════
//   Stats modal
// ════════════════════════════════════════

DOM.btnStats.addEventListener("click", async () => {
  DOM.statsModal.classList.remove("hidden");
  try {
    const resp = await fetch("/api/stats");
    if (resp.ok) {
      const data = await resp.json();
      $("stat-docs").textContent = data.documents_in_knowledge_base;
      $("stat-ocr").textContent = data.ocr_enabled ? "已启用" : "已禁用";
      $("stat-model").textContent = data.default_model;
    }
  } catch {
    $("stat-docs").textContent = "连接失败";
  }
});

DOM.statsModal.querySelector(".modal-close").addEventListener("click", () => {
  DOM.statsModal.classList.add("hidden");
});
DOM.statsModal.querySelector(".modal-backdrop").addEventListener("click", () => {
  DOM.statsModal.classList.add("hidden");
});

// ════════════════════════════════════════
//   Utilities
// ════════════════════════════════════════

function createEl(tag, cls) {
  const el = document.createElement(tag);
  if (cls) el.className = cls;
  return el;
}

function escHtml(text) {
  const d = document.createElement("div");
  d.textContent = text;
  return d.innerHTML;
}

// ════════════════════════════════════════
//   Init
// ════════════════════════════════════════

(async function init() {
  // Load models
  try {
    const resp = await fetch("/api/models");
    if (resp.ok) {
      const data = await resp.json();
      DOM.modelSelect.innerHTML = "";
      data.models.forEach(model => {
        const option = document.createElement("option");
        option.value = model;
        option.textContent = model;
        DOM.modelSelect.appendChild(option);
      });
      if (data.default) DOM.modelSelect.value = data.default;
      DOM.modelSelect.disabled = data.models.length === 0;
    }
  } catch {}

  // Load device brand from URL hash
  if (location.hash) {
    const vendor = location.hash.slice(1);
    if ([...DOM.deviceSelect.options].some(o => o.value === vendor)) {
      DOM.deviceSelect.value = vendor;
    }
  }

  // ── New console features ──
  initConsoleFeatures();
})();

// ══════════════════════════════════════════
//   Console enhancements (clear / cmd-ref / status)
// ══════════════════════════════════════════

let welcomeTemplate = "";

function initConsoleFeatures() {
  welcomeTemplate = DOM.chatArea.querySelector(".welcome")?.outerHTML || "";

  // Clear chat
  const btnClear = document.getElementById("btn-clear");
  if (btnClear) btnClear.addEventListener("click", clearChat);

  // Command reference by vendor
  renderCmdRef();
  DOM.deviceSelect.addEventListener("change", () => {
    renderCmdRef();
    const dev = DOM.deviceSelect.value;
    const label = DOM.deviceSelect.options[DOM.deviceSelect.selectedIndex].text;
    const devEl = document.getElementById("monitor-device");
    const tagEl = document.getElementById("cmd-ref-vendor");
    if (devEl) devEl.textContent = dev === "auto" ? "自动" : label;
    if (tagEl) tagEl.textContent = dev === "auto" ? "自动" : label;
  });

  // Live system status
  loadSystemStatus();
}

function clearChat() {
  DOM.chatArea.querySelectorAll(".message").forEach(m => m.remove());
  if (welcomeTemplate && !DOM.chatArea.querySelector(".welcome")) {
    DOM.chatArea.insertAdjacentHTML("afterbegin", welcomeTemplate);
  }
  DOM.chatArea.scrollTop = 0;
}

function renderCmdRef() {
  const refEl = document.getElementById("cmd-ref");
  if (!refEl) return;
  const vendor = DOM.deviceSelect.value;
  const cmds = vendor === "auto"
    ? Object.values(COMMANDS).flat()
    : (COMMANDS[vendor] || []);
  if (!cmds.length) {
    refEl.innerHTML = '<div class="ref-empty">该设备暂无比对命令</div>';
    return;
  }
  refEl.innerHTML = cmds.map(c =>
    `<button class="cmd-ref-item" data-cmd="${escHtml(c.cmd)}">
       <span class="ref-cmd">${escHtml(c.cmd)}</span>
       <span class="ref-desc">${escHtml(c.desc)}</span>
     </button>`
  ).join("");
  refEl.querySelectorAll(".cmd-ref-item").forEach(el => {
    el.addEventListener("click", () => insertCommand(el.dataset.cmd));
  });
}

async function loadSystemStatus() {
  try {
    const resp = await fetch("/api/stats");
    if (!resp.ok) return;
    const d = await resp.json();
    const ocr = d.ocr_enabled ? "已启用" : "已禁用";
    const docs = d.documents_in_knowledge_base ?? "-";
    const model = d.default_model ?? "-";

    setText("status-ocr", ocr);
    setText("status-kb", docs);
    setText("status-model", model);
    setText("monitor-ocr", ocr);
    setText("monitor-kb", docs);
    setText("monitor-model", model);

    // sync modal stats too
    const sd = document.getElementById("stat-docs");
    const so = document.getElementById("stat-ocr");
    const sm = document.getElementById("stat-model");
    if (sd) sd.textContent = docs;
    if (so) so.textContent = ocr;
    if (sm) sm.textContent = model;
  } catch {}
}

function setText(id, val) {
  const el = document.getElementById(id);
  if (el) el.textContent = val;
}
