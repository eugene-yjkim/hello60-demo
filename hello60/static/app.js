"use strict";
const $ = (id) => document.getElementById(id);
const STEPS = ["form", "compare", "chat"];
const NAMES = { as_is: "지금 그대로 살아온 나", changed: "작은 변화를 이어온 나" };
const IDEAS = {
  as_is: ["돈은 얼마나 모았어?", "제일 아쉬운 게 뭐야?", "나 지금 즐기면서 살아도 돼?"],
  changed: ["뭐가 달라졌어?", "투자했다가 잃으면 어떡해?", "중간에 포기하고 싶었던 적 없어?"],
};
// 사진을 올리지 않았거나 아직 그리는 중일 때 쓰는 그림
const FACE = `<svg viewBox="0 0 104 132" aria-hidden="true"><g fill="none" stroke="currentColor" stroke-width="2.5" stroke-linecap="round" stroke-linejoin="round">
<path fill="currentColor" fill-opacity=".16" d="M8 134c2-24 19-34 44-34s42 10 44 34"/><path d="M43 88v13c3 6 15 6 18 0V88"/>
<path fill="#fff" fill-opacity=".75" d="M30 55c0-20 9-29 22-29s22 9 22 29c0 22-9 37-22 37S30 77 30 55z"/>
<path fill="currentColor" fill-opacity=".28" d="M29 56c-6-24 5-40 24-40 18 0 28 14 22 40-2-9-5-15-9-18-10 3-23 3-29-1-4 4-7 10-8 19z"/>
<path d="M38 59c2-2 6-2 8 0M58 59c2-2 6-2 8 0M52 60v9M43 77c5 4 13 4 18 0M33 63l-3-2M71 63l3-2M40 73l-2 4M64 73l2 4"/></g></svg>`;

let life = null;
let result = null;
let who = "as_is";
let talks = { as_is: [], changed: [] };
let busy = false;
let version = 0; // 바뀐 뒤에 도착한 옛 응답을 버리기 위한 번호

// 사진은 이 화면의 메모리에만 둔다. 새로고침하면 사라진다.
let photo = null; // 보낼 원본 (base64 JPEG)
let aged = {}; // who → 60세 사진 (data URL)
let photoRun = 0;
let photoState = "none"; // none | drawing | done | failed
let photoAge = null;

const PHOTO_LABEL = {
  as_is: "AI가 상상한, 지금 그대로 살아온 60살의 내 모습",
  changed: "AI가 상상한, 작은 변화를 이어온 60살의 내 모습",
};
let moving = false;

function paint(el) {
  const whose = el.dataset.portrait || who;
  if (aged[whose] && moving) {
    el.replaceChildren(Living.canvas(whose, PHOTO_LABEL[whose]));
  } else if (aged[whose]) {
    const img = document.createElement("img");
    img.src = aged[whose];
    img.alt = PHOTO_LABEL[whose];
    el.replaceChildren(img);
  } else {
    el.innerHTML = FACE;
  }
  el.classList.toggle("drawing", photoState === "drawing" && !aged[whose]);
  el.parentElement.classList.toggle("by-ai", Boolean(aged[whose]));
}

function setPhotoState(state, message = "") {
  photoState = state;
  $("photo-message").textContent = message;
  $("photo-status").hidden = !message;
  $("photo-retry").hidden = state !== "failed";
  document.querySelectorAll(".portrait").forEach(paint);
}

async function drawOne(whose, mine) {
  const { image } = await post("/api/face", { age: photoAge, who: whose, consent: true, image: photo });
  const img = new Image();
  img.src = image;
  await img.decode();
  const alive = await Living.load(whose, img);
  if (mine !== photoRun) return;
  moving = alive;
  aged[whose] = image;
  document.querySelectorAll(".portrait").forEach(paint);
}

// 두 사람을 따로 그린다. 다시 그릴 때는 아직 없는 사람만 그려서 요금을 아낀다.
async function drawFaces() {
  const mine = ++photoRun;
  if (photoAge !== life.age) aged = {};
  photoAge = life.age;
  setPhotoState("drawing", "두 사람을 그리는 중이에요. 길면 2분쯤 걸려요.");
  const missing = ["as_is", "changed"].filter((name) => !aged[name]);
  const done = await Promise.allSettled(missing.map((name) => drawOne(name, mine)));
  if (mine !== photoRun) return;
  const failed = done.find((one) => one.status === "rejected");
  if (failed) setPhotoState("failed", failed.reason.message);
  else setPhotoState("done");
}
$("photo-retry").addEventListener("click", drawFaces);

function clearPhoto() {
  photoRun++;
  photo = null;
  aged = {};
  $("photo").value = "";
  $("photo-preview").removeAttribute("src");
  $("photo-label").textContent = "사진 고르기";
  $("photo-preview").hidden = $("photo-clear").hidden = $("consent-row").hidden = true;
  $("consent").checked = false;
  setPhotoState("none");
}
$("photo-clear").addEventListener("click", () => { clearPhoto(); $("photo").focus(); });

$("photo").addEventListener("change", async (event) => {
  const file = event.target.files[0];
  if (!file) return;
  clearPhoto();
  $("form-error").textContent = "";
  try {
    // 줄여서 다시 저장하면 사진에 숨은 위치·기기 정보도 함께 지워진다
    const bitmap = await createImageBitmap(file);
    const scale = Math.min(1, 1024 / Math.max(bitmap.width, bitmap.height));
    const canvas = document.createElement("canvas");
    canvas.width = Math.round(bitmap.width * scale);
    canvas.height = Math.round(bitmap.height * scale);
    const context = canvas.getContext("2d");
    context.fillStyle = "#fff";
    context.fillRect(0, 0, canvas.width, canvas.height);
    context.drawImage(bitmap, 0, 0, canvas.width, canvas.height);
    const url = canvas.toDataURL("image/jpeg", 0.9);
    photo = url.split(",")[1];
    $("photo-preview").src = url;
    $("photo-label").textContent = "바꾸기";
    $("photo-preview").hidden = $("photo-clear").hidden = $("consent-row").hidden = false;
  } catch {
    $("form-error").textContent = "이 파일은 열 수 없어요. JPG나 PNG 사진으로 해주세요.";
  }
});

document.querySelectorAll("[data-portrait]").forEach((el) => {
  paint(el);
});

function show(step) {
  STEPS.forEach((name) => { $(`step-${name}`).hidden = name !== step; });
  window.scrollTo(0, 0);
  $(`${step}-title`).focus();
}

async function post(path, body) {
  let response;
  try {
    response = await fetch(path, {
      method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body),
    });
  } catch {
    throw new Error("서버에 연결하지 못했어요. 인터넷을 확인하고 다시 시도해주세요.");
  }
  const data = await response.json().catch(() => ({}));
  if (!response.ok) {
    throw new Error(typeof data.detail === "string" ? data.detail : "입력한 값을 다시 확인해주세요.");
  }
  return data;
}

async function refresh() {
  const mine = ++version;
  const data = await post("/api/compare", life);
  if (mine !== version) return false;
  result = data;
  talks = { as_is: [], changed: [] }; // 숫자가 바뀌면 이전 통화 내용은 더 이상 맞지 않는다
  document.querySelectorAll("[data-out]").forEach((el) => {
    el.textContent = el.dataset.out.split(".").reduce((value, key) => value[key], result);
  });
  const max = Math.max(result.as_is.high.real, result.changed.high.real, 1);
  document.querySelectorAll("[data-range]").forEach((el) => {
    const { low, base, high } = result[el.dataset.range];
    const pct = (row) => (row.real / max) * 100;
    el.firstElementChild.style.left = `${pct(low)}%`;
    el.firstElementChild.style.width = `${pct(high) - pct(low)}%`;
    el.lastElementChild.style.left = `${pct(base)}%`;
  });
  const a = result.assumptions;
  $("assumptions").textContent =
    `큰 숫자는 60세 자산(중간 가정), 막대는 낮은 경우부터 높은 경우까지예요. 모두 오늘 물가 기준이고 예측이 아닌 예시예요. ` +
    `물가 ${a.inflation}, 예금형 ${a.deposit}, 투자형 ${a.invested}(낮으면 ${a.invested_low}, 높으면 ${a.invested_high})로 계산했어요. ` +
    `투자형은 원금을 잃을 수 있어요. 국민연금, 세금, 수수료는 빠져 있어요.`;
  return true;
}

$("life-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  const form = event.target;
  $("form-error").textContent = "";
  const bad = [...form.elements].find((el) => el.willValidate && !el.checkValidity());
  if (bad) {
    $("form-error").textContent = bad.id === "age"
      ? "나이는 19세부터 59세까지 넣을 수 있어요." : "금액은 만 원 단위의 0 이상 정수로 넣어주세요.";
    bad.focus();
    return;
  }
  if (photo && !$("consent").checked) {
    $("form-error").textContent = "사진을 쓰려면 전송에 동의해주세요. 원하지 않으면 사진을 빼고 계속할 수 있어요.";
    $("consent").focus();
    return;
  }
  const value = (name) => Number(form.elements[name].value);
  const room = Math.max(0, value("income") - value("saving"));
  const invested = form.elements.pension_allocation.value === "invested";
  $("extra").max = Math.min(50, Math.floor(room / 5) * 5);
  $("extra").value = 10;
  $("extra-out").textContent = `${$("extra").value}만 원`;
  $("switch-row").hidden = invested;
  $("switch").checked = !invested;
  life = {
    age: value("age"), income: value("income"), saving: value("saving"),
    savings_balance: value("savings_balance"), pension_balance: value("pension_balance"),
    pension_allocation: form.elements.pension_allocation.value,
    extra: Number($("extra").value), switch_to_invested: !invested,
  };
  const button = form.querySelector("[type=submit]");
  button.disabled = true;
  try {
    if (await refresh()) {
      show("compare");
      const ready = photoAge === life.age && ["drawing", "done"].includes(photoState);
      if (photo && !ready) drawFaces();
    }
  } catch (error) {
    $("form-error").textContent = error.message;
  } finally {
    button.disabled = false;
  }
});

async function changed() {
  $("extra-out").textContent = `${$("extra").value}만 원`;
  life.extra = Number($("extra").value);
  life.switch_to_invested = $("switch").checked;
  $("compare-error").textContent = "";
  try { await refresh(); } catch (error) { $("compare-error").textContent = error.message; }
}
$("extra").addEventListener("input", changed);
$("switch").addEventListener("change", changed);

function bubble(role, text) {
  const p = document.createElement("p");
  p.className = `msg ${role === "user" ? "me" : "old"}`;
  p.textContent = text;
  $("log").append(p);
  $("log").scrollTop = p.offsetTop - 64; // 긴 답도 첫 줄부터 읽히게 한다
  return p;
}

function say(text, whose) {
  if ($("voice").value === "off") {
    Voice.stop();
    Living.speak(text);
  } else {
    Voice.say(text, whose, $("voice").value);
  }
}
$("voice").value = localStorage.getItem("voice") || "high";
$("voice").addEventListener("change", () => {
  localStorage.setItem("voice", $("voice").value);
  Voice.stop();
});

function openCall(next) {
  Voice.unlock();
  who = next;
  const other = who === "as_is" ? "changed" : "as_is";
  $("step-chat").className = who;
  $("chat-title").textContent = NAMES[who];
  $("chat-sub").textContent = `60살, 한 달 ${result[who].base.monthly_text} (중간 가정)`;
  paint($("chat-portrait"));
  $("swap").onclick = () => { if (!busy) openCall(other); };
  $("chat-error").textContent = "";
  $("log").replaceChildren();
  bubble("assistant", result[who].opener);
  if (talks[who].length) Voice.stop(); else say(result[who].opener, who);
  talks[who].forEach((m) => bubble(m.role, m.content));
  if (!talks[who].length) $("log").scrollTop = 0;
  $("ideas").replaceChildren(...IDEAS[who].map((text) => {
    const button = document.createElement("button");
    button.type = "button";
    button.textContent = text;
    button.onclick = () => send(text);
    return button;
  }));
  $("ideas").hidden = talks[who].length > 0;
  show("chat");
}
document.querySelectorAll("[data-call]").forEach((el) => {
  el.addEventListener("click", () => openCall(el.dataset.call));
});

async function send(text) {
  if (busy || !text) return;
  Voice.unlock();
  Voice.stop();
  const speaker = who;
  const talk = talks[speaker];
  busy = true;
  $("swap").disabled = $("back").disabled = $("home").disabled = true;
  $("chat-form").querySelector("button").disabled = true;
  $("chat-error").textContent = "";
  $("ideas").hidden = true;
  $("text").value = "";
  const mine = bubble("user", text);
  const waiting = bubble("assistant", "생각하는 중");
  waiting.classList.add("wait");
  try {
    const { reply } = await post("/api/chat", { life, who: speaker, history: talk.slice(-40), text });
    talk.push({ role: "user", content: text }, { role: "assistant", content: reply });
    waiting.remove();
    bubble("assistant", reply);
    say(reply, speaker);
  } catch (error) {
    waiting.remove();
    mine.remove();
    $("text").value = text;
    $("chat-error").textContent = error.message;
  } finally {
    busy = false;
    $("swap").disabled = $("back").disabled = $("home").disabled = false;
    $("chat-form").querySelector("button").disabled = false;
    $("text").focus();
  }
}
$("chat-form").addEventListener("submit", (event) => {
  event.preventDefault();
  send($("text").value.trim());
});
$("back").addEventListener("click", () => { Voice.stop(); show("compare"); });
$("home").addEventListener("click", () => { Voice.stop(); show("form"); });
