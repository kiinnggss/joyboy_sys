// static/app.js
let token = localStorage.getItem("antigravity_token") || "";
let conversationId = localStorage.getItem("antigravity_conv_id") || "";
let isAudioEnabled = true;
let recognition = null;
let isRecording = false;

const chatFeed = document.getElementById("chat-feed");
const textInput = document.getElementById("text-input");
const btnMic = document.getElementById("btn-mic");
const btnSend = document.getElementById("btn-send");
const preview = document.getElementById("transcription-preview");
const badgeStatus = document.getElementById("badge-status");
const btnToggleSound = document.getElementById("btn-toggle-sound");
const pinOverlay = document.getElementById("pin-overlay");
const pinInput = document.getElementById("pin-input");
const btnSubmitPin = document.getElementById("btn-submit-pin");
const pinError = document.getElementById("pin-error");

// PWA Service Worker registration
if ("serviceWorker" in navigator) {
  navigator.serviceWorker.register("/sw.js").catch(() => {});
}

// Authentication
btnSubmitPin.onclick = async () => {
  const pin = pinInput.value.trim();
  try {
    const res = await fetch("/api/auth/verify", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ pin })
    });
    if (!res.ok) {
      const err = await res.json();
      pinError.textContent = err.detail || "Invalid PIN";
      pinError.style.display = "block";
      return;
    }
    const data = await res.json();
    token = data.token;
    localStorage.setItem("antigravity_token", token);
    pinOverlay.style.display = "none";
    initApp();
  } catch (e) {
    pinError.textContent = "Network error";
    pinError.style.display = "block";
  }
};

if (token) {
  pinOverlay.style.display = "none";
  initApp();
}

async function initApp() {
  if (!conversationId) {
    const res = await fetch("/api/conversations/new", {
      method: "POST",
      headers: { "Authorization": `Bearer ${token}` }
    });
    const data = await res.json();
    conversationId = data.conversation_id;
    localStorage.setItem("antigravity_conv_id", conversationId);
  }
  setupSpeechRecognition();
  connectSSE();
}

function setupSpeechRecognition() {
  const SpeechRec = window.SpeechRecognition || window.webkitSpeechRecognition;
  if (!SpeechRec) {
    btnMic.style.display = "none";
    return;
  }
  recognition = new SpeechRec();
  recognition.continuous = false;
  recognition.interimResults = true;

  recognition.onstart = () => {
    isRecording = true;
    btnMic.classList.add("recording");
    preview.textContent = "Listening...";
  };

  recognition.onresult = (e) => {
    let transcript = "";
    for (let i = e.resultIndex; i < e.results.length; i++) {
      transcript += e.results[i][0].transcript;
    }
    preview.textContent = transcript;
    textInput.value = transcript;
  };

  recognition.onend = () => {
    isRecording = false;
    btnMic.classList.remove("recording");
    const spoken = textInput.value.trim();
    if (spoken) {
      sendMessage(spoken);
      textInput.value = "";
      preview.textContent = "";
    }
  };

  btnMic.onclick = () => {
    if (isRecording) {
      recognition.stop();
    } else {
      recognition.start();
    }
  };
}

function connectSSE() {
  const es = new EventSource(`/api/chat/stream/${conversationId}?token=${token}`);
  let currentBubble = null;

  es.onmessage = (e) => {
    const event = JSON.parse(e.data);
    if (event.type === "status") {
      badgeStatus.textContent = event.content;
    } else if (event.type === "chat_token") {
      if (!currentBubble) {
        currentBubble = appendBubble("assistant", "");
      }
      currentBubble.textContent += event.content;
      chatFeed.scrollTop = chatFeed.scrollHeight;
    } else if (event.type === "chat_complete") {
      currentBubble = null;
      if (isAudioEnabled && event.speech_text) {
        speakResponse(event.speech_text);
      }
    }
  };
}

function speakResponse(text) {
  if (!window.speechSynthesis) return;
  window.speechSynthesis.cancel();
  const utterance = new SpeechSynthesisUtterance(text);
  window.speechSynthesis.speak(utterance);
}

btnToggleSound.onclick = () => {
  isAudioEnabled = !isAudioEnabled;
  btnToggleSound.textContent = isAudioEnabled ? "🔊" : "🔇";
  if (!isAudioEnabled && window.speechSynthesis) {
    window.speechSynthesis.cancel();
  }
};

async function sendMessage(text) {
  appendBubble("user", text);
  textInput.value = "";
  await fetch("/api/chat", {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      "Authorization": `Bearer ${token}`
    },
    body: JSON.stringify({ conversation_id: conversationId, prompt: text })
  });
}

function appendBubble(role, content) {
  const div = document.createElement("div");
  div.className = `message-bubble ${role}`;
  div.textContent = content;
  chatFeed.appendChild(div);
  chatFeed.scrollTop = chatFeed.scrollHeight;
  return div;
}

textInput.oninput = () => {
  btnSend.style.display = textInput.value.trim() ? "block" : "none";
};

btnSend.onclick = () => {
  const val = textInput.value.trim();
  if (val) {
    sendMessage(val);
    btnSend.style.display = "none";
  }
};

textInput.onkeydown = (e) => {
  if (e.key === "Enter" && textInput.value.trim()) {
    sendMessage(textInput.value.trim());
    btnSend.style.display = "none";
  }
};
