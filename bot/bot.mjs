// جسور الاستجابة — بوت تليجرام
// يعمل داخل GitHub Actions (بلا خادم وبلا بطاقة بنكية):
//   • يقرأ رسائل تليجرام كل 5 دقائق ويجيب على الأوامر.
//   • يقرأ حالة المنصة من Supabase بالمفتاح العام (قراءة فقط).
//   • يكتشف الفجوات الجديدة والتمويلات الجديدة ويرسلها للمشتركين.
//   • يحفظ حالة البوت مشفّرة في فرع GitHub خاص بالحالة (bot-state).
// لا يعتمد على قاعدة بيانات خارجية؛ يتطلب مفتاح تشفير سرياً و GITHUB_TOKEN.

import { createCipheriv, createDecipheriv, randomBytes } from "node:crypto";

const TOKEN = process.env.TELEGRAM_BOT_TOKEN;
const SB_URL = process.env.JUSOOR_SB_URL || "https://qqblgfwujlvvngknaqow.supabase.co";
const SB_KEY = process.env.JUSOOR_SB_KEY || "sb_publishable_DX-RX0_67fsD6Il4KBC_w_oZ2hHjuM";
const STATE_KEY = Buffer.from(process.env.BOT_STATE_ENCRYPTION_KEY || "", "base64");
const GH_TOKEN = process.env.GITHUB_TOKEN || "";
const GH_REPOSITORY = process.env.GITHUB_REPOSITORY || "";
const GH_API = process.env.GITHUB_API_URL || "https://api.github.com";
const STATE_BRANCH = "bot-state";
const STATE_PATH = "bot-state/state.enc.json";
let stateFileSha = null;
const SITE = "https://gymail7800-ai.github.io/jusoor-alistijaba/";
const API = `https://api.telegram.org/bot${TOKEN}`;

if (!TOKEN) {
  console.error("TELEGRAM_BOT_TOKEN غير مضبوط — أضفه في Settings → Secrets and variables → Actions");
  process.exit(1);
}
if (STATE_KEY.length !== 32) {
  console.error("BOT_STATE_ENCRYPTION_KEY يجب أن يكون Base64 لمفتاح عشوائي بطول 32 بايت.");
  process.exit(1);
}
if (!GH_TOKEN || !GH_REPOSITORY) {
  console.error("GITHUB_TOKEN أو GITHUB_REPOSITORY غير متاح — لا يمكن حفظ حالة البوت.");
  process.exit(1);
}

const STATUS_LABEL = {
  verified: "موثّقة — جاهزة للتمويل",
  funded: "ممولة — قيد التوريد",
  delivered: "تم التسليم والتوثيق",
};

const esc = (s) =>
  String(s ?? "").replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;");

const money = (n) =>
  "$" + Number(n || 0).toLocaleString("en-US", { maximumFractionDigits: 0 });

const MAIN_KEYBOARD = {
  inline_keyboard: [
    [{ text: "🌐 فتح المنصة", url: SITE }],
    [
      { text: "📋 الفجوات المتاحة", callback_data: "gaps" },
      { text: "📊 الإحصائيات", callback_data: "stats" },
    ],
  ],
};

/* ---------------- الحالة ---------------- */
const defaultState = () => ({ lastUpdateId: 0, subscribers: [], seenGaps: [], seenFunded: [], bootstrapped: false });
const normalizeState = (s) => ({ lastUpdateId: s?.lastUpdateId || 0, subscribers: Array.isArray(s?.subscribers) ? s.subscribers : [], seenGaps: Array.isArray(s?.seenGaps) ? s.seenGaps : [], seenFunded: Array.isArray(s?.seenFunded) ? s.seenFunded : [], bootstrapped: !!s?.bootstrapped });
function stateHeaders() {
  return {
    Accept: "application/vnd.github+json",
    Authorization: `Bearer ${GH_TOKEN}`,
    "X-GitHub-Api-Version": "2022-11-28",
    "Content-Type": "application/json",
  };
}
function decryptState(envelope) {
  if (envelope?.v !== 1 || !envelope.iv || !envelope.tag || !envelope.data) {
    throw new Error("Encrypted bot state has an invalid format");
  }
  const decipher = createDecipheriv("aes-256-gcm", STATE_KEY, Buffer.from(envelope.iv, "base64"));
  decipher.setAuthTag(Buffer.from(envelope.tag, "base64"));
  const plain = Buffer.concat([
    decipher.update(Buffer.from(envelope.data, "base64")),
    decipher.final(),
  ]);
  return normalizeState(JSON.parse(plain.toString("utf8")));
}
function encryptState(st) {
  const iv = randomBytes(12);
  const cipher = createCipheriv("aes-256-gcm", STATE_KEY, iv);
  const encrypted = Buffer.concat([cipher.update(JSON.stringify(st), "utf8"), cipher.final()]);
  return {
    v: 1,
    iv: iv.toString("base64"),
    tag: cipher.getAuthTag().toString("base64"),
    data: encrypted.toString("base64"),
  };
}
async function loadState() {
  const url = `${GH_API}/repos/${GH_REPOSITORY}/contents/${STATE_PATH}?ref=${STATE_BRANCH}`;
  const res = await fetch(url, { headers: stateHeaders() });
  if (res.status === 404) {
    stateFileSha = null;
    return defaultState();
  }
  if (!res.ok) throw new Error(`GitHub encrypted state read failed: HTTP ${res.status}`);
  const file = await res.json();
  stateFileSha = file.sha;
  const envelope = JSON.parse(Buffer.from(file.content, "base64").toString("utf8"));
  return decryptState(envelope);
}


async function saveState(st) {
  // سقف الذاكرة حتى لا يتضخم سجل المعرفات.
  st.seenGaps = st.seenGaps.slice(-400);
  st.seenFunded = st.seenFunded.slice(-400);
  const body = {
    message: "chore(bot): update encrypted Telegram bot state",
    branch: STATE_BRANCH,
    content: Buffer.from(JSON.stringify(encryptState(st))).toString("base64"),
    ...(stateFileSha ? { sha: stateFileSha } : {}),
  };
  const res = await fetch(`${GH_API}/repos/${GH_REPOSITORY}/contents/${STATE_PATH}`, {
    method: "PUT",
    headers: stateHeaders(),
    body: JSON.stringify(body),
  });
  if (!res.ok) throw new Error(`GitHub encrypted state write failed: HTTP ${res.status} — ${(await res.text()).slice(0, 300)}`);
  const result = await res.json();
  stateFileSha = result.content?.sha || stateFileSha;
}

/* ---------------- تليجرام ---------------- */
async function tg(method, payload) {
  const res = await fetch(`${API}/${method}`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
  return res.json().catch(() => ({ ok: false }));
}

const send = (chatId, text, extra = {}) =>
  tg("sendMessage", {
    chat_id: chatId,
    text,
    parse_mode: "HTML",
    disable_web_page_preview: true,
    ...extra,
  });

/* ---------------- المنصة ---------------- */
async function loadGaps() {
  const url = `${SB_URL}/rest/v1/jusoor_state?id=eq.main&select=data`;
  const res = await fetch(url, {
    headers: { apikey: SB_KEY, Authorization: `Bearer ${SB_KEY}` },
  });
  if (!res.ok) throw new Error("Supabase " + res.status);
  const rows = await res.json();
  const gaps = rows?.[0]?.data?.gaps;
  return Array.isArray(gaps) ? gaps : [];
}

const openGaps = (gaps) =>
  gaps.filter((g) => g.status === "verified").sort((a, b) => Number(b.estCost) - Number(a.estCost));

function gapLine(g, i) {
  const price = g.funding?.price ?? g.estCost;
  return (
    `${i + 1}. <b>${esc(g.ref)}</b> — ${esc(g.need)}\n` +
    `   📍 ${esc(g.governorate)} / ${esc(g.district)} — ${esc(g.site)}\n` +
    `   👥 ${esc(g.families)} أسرة · 💵 ${esc(money(price))} · ${esc(STATUS_LABEL[g.status] || g.status)}`
  );
}

/* ---------------- الأوامر ---------------- */
async function cmdGaps(chatId) {
  let gaps;
  try {
    gaps = await loadGaps();
  } catch {
    return send(chatId, "⚠️ تعذّر جلب بيانات المنصة الآن. افتح الموقع مباشرة:", { reply_markup: MAIN_KEYBOARD });
  }
  const open = openGaps(gaps);
  if (!open.length) {
    return send(chatId, "لا توجد فجوات جاهزة للتمويل حاليًا. ستصلك أي فجوة جديدة فور تسجيلها.", {
      reply_markup: MAIN_KEYBOARD,
    });
  }
  const top = open.slice(0, 8);
  const total = open.reduce((s, g) => s + Number(g.estCost || 0), 0);
  return send(
    chatId,
    `📋 <b>الفجوات الجاهزة للتمويل (${open.length})</b>\n` +
      `إجمالي التقدير الميداني: <b>${esc(money(total))}</b>\n\n` +
      top.map(gapLine).join("\n\n") +
      (open.length > top.length ? `\n\n… و${open.length - top.length} فجوة أخرى على المنصة.` : ""),
    { reply_markup: MAIN_KEYBOARD },
  );
}

async function cmdLatest(chatId) {
  let all;
  try {
    all = await loadGaps();
  } catch {
    return send(chatId, "⚠️ تعذّر جلب بيانات المنصة الآن.", { reply_markup: MAIN_KEYBOARD });
  }
  const gaps = all.slice(-3).reverse();
  if (!gaps.length) return send(chatId, "لا توجد سجلات بعد.");
  return send(chatId, "🆕 <b>أحدث الفجوات</b>\n\n" + gaps.map(gapLine).join("\n\n"), {
    reply_markup: MAIN_KEYBOARD,
  });
}

async function cmdStats(chatId) {
  let gaps;
  try {
    gaps = await loadGaps();
  } catch {
    return send(chatId, "⚠️ تعذّر جلب إحصائيات المنصة الآن.", { reply_markup: MAIN_KEYBOARD });
  }
  const funded = gaps.filter((g) => g.funding);
  const delivered = gaps.filter((g) => g.status === "delivered");
  const fundedValue = funded.reduce((s, g) => s + Number(g.funding?.price || 0), 0);
  const fees = funded.reduce((s, g) => s + Number(g.funding?.fee || 0), 0);
  const families = delivered.reduce((s, g) => s + Number(g.delivery?.recipients || 0), 0);
  return send(
    chatId,
    `📊 <b>لوحة الأثر</b>\n\n` +
      `• الفجوات الموثّقة: <b>${gaps.length}</b> (${openGaps(gaps).length} جاهزة للتمويل)\n` +
      `• قيمة التدخلات الممولة: <b>${esc(money(fundedValue))}</b> عبر ${funded.length} تدخل\n` +
      `• رسوم التشغيل والتوثيق (7%): <b>${esc(money(fees))}</b>\n` +
      `• أسر استلمت فعليًا: <b>${families}</b> في ${delivered.length} تسليم موثّق`,
    { reply_markup: MAIN_KEYBOARD },
  );
}

const HELP =
  "الأوامر المتاحة:\n" +
  "/gaps — الفجوات الجاهزة للتمويل\n" +
  "/latest — أحدث الفجوات\n" +
  "/stats — لوحة الأثر والأرقام\n" +
  "/subscribe — تفعيل التنبيهات\n" +
  "/stop — إيقاف التنبيهات\n" +
  "/id — معرّف المحادثة";

function upsertSubscriber(st, chat) {
  const id = Number(chat.id);
  const existing = st.subscribers.find((s) => Number(s.id) === id);
  const row = {
    id,
    name: chat.first_name || chat.title || chat.username || "",
    type: chat.type || "private",
    subscribed: true,
    at: new Date().toISOString(),
  };
  if (existing) Object.assign(existing, row);
  else st.subscribers.push(row);
}

function setSubscribed(st, chatId, value) {
  const s = st.subscribers.find((x) => Number(x.id) === Number(chatId));
  if (s) s.subscribed = value;
  else if (value) st.subscribers.push({ id: Number(chatId), name: "", type: "private", subscribed: true, at: new Date().toISOString() });
}

async function handleUpdate(update, st) {
  if (update.callback_query) {
    const cb = update.callback_query;
    const chatId = cb.message?.chat?.id;
    if (cb.data === "gaps") await cmdGaps(chatId);
    else if (cb.data === "stats") await cmdStats(chatId);
    await tg("answerCallbackQuery", { callback_query_id: cb.id });
    return;
  }

  const msg = update.message || update.channel_post;
  if (!msg?.chat?.id) return;
  const chat = msg.chat;
  const chatId = chat.id;
  const text = (msg.text || "").trim();

  if (!text.startsWith("/")) {
    await send(chatId, "اكتب /help لعرض الأوامر المتاحة.", { reply_markup: MAIN_KEYBOARD });
    return;
  }

  const cmd = text.split(/[\s@]/)[0].toLowerCase();

  switch (cmd) {
    case "/start":
      upsertSubscriber(st, chat);
      await send(
        chatId,
        `أهلًا ${esc(chat.first_name || "بك")} في <b>جسور الاستجابة</b> 🤝\n\n` +
          `منصة تربط احتياجات الأسر الموثّقة ميدانيًا في اليمن بالمانحين والموردين المحليين، ` +
          `برسوم تشغيل وتوثيق ثابتة 7% وسجل شفافية مفتوح.\n\n` +
          `ستصلك هنا تنبيهات فورية عند تسجيل فجوة جديدة وعند تمويل أي تدخل.\n\n` +
          HELP,
        { reply_markup: MAIN_KEYBOARD },
      );
      break;
    case "/subscribe":
      upsertSubscriber(st, chat);
      await send(chatId, "✅ تم تفعيل التنبيهات لهذه المحادثة.", { reply_markup: MAIN_KEYBOARD });
      break;
    case "/stop":
    case "/unsubscribe":
      setSubscribed(st, chatId, false);
      await send(chatId, "🔕 تم إيقاف التنبيهات. اكتب /subscribe لتفعيلها مجددًا.");
      break;
    case "/gaps":
      await cmdGaps(chatId);
      break;
    case "/latest":
      await cmdLatest(chatId);
      break;
    case "/stats":
      await cmdStats(chatId);
      break;
    case "/id":
      await send(chatId, `معرّف هذه المحادثة: <code>${chatId}</code>`);
      break;
    default:
      await send(chatId, HELP, { reply_markup: MAIN_KEYBOARD });
  }
}

/* ---------------- التنبيهات ---------------- */
async function broadcast(st, text) {
  let sent = 0;
  for (const s of st.subscribers.filter((x) => x.subscribed)) {
    const r = await send(Number(s.id), text);
    if (r?.ok) sent++;
    await new Promise((r) => setTimeout(r, 45));
  }
  console.log(`أُرسل ${sent} من ${st.subscribers.length}`);
}

async function detectAndAnnounce(st) {
  let gaps;
  try {
    gaps = await loadGaps();
  } catch (e) {
    console.error("تعذّر قراءة بيانات المنصة:", e.message);
    return false;
  }
  const gapIds = gaps.map((g) => g.id);
  const fundedIds = gaps.filter((g) => g.funding).map((g) => g.id);

  if (!st.bootstrapped) {
    st.seenGaps = gapIds;
    st.seenFunded = fundedIds;
    st.bootstrapped = true;
    return true; // أول تشغيل: نبدأ من الوضع الحالي بلا إغراق المشتركين
  }

  const newGaps = gaps.filter((g) => !st.seenGaps.includes(g.id));
  const newFunded = gaps.filter((g) => g.funding && !st.seenFunded.includes(g.id));

  for (const g of newGaps) {
    const text =
      `📍 <b>فجوة جديدة موثّقة</b>\n\n` +
      `${gapLine(g, 0).replace(/^1\. /, "")}\n\n` +
      `<a href="${SITE}">تبنّي هذا التدخل</a>`;
    await broadcast(st, text);
  }

  for (const g of newFunded) {
    const f = g.funding;
    const text =
      `🤝 <b>تمويل جديد</b>\n\n` +
      `<b>${esc(g.ref)}</b> — ${esc(g.need)}\n` +
      `📍 ${esc(g.governorate)} / ${esc(g.site)}\n` +
      `👥 ${esc(g.families)} أسرة · 💵 ${esc(money(f.price))}\n` +
      `🏦 المانح: ${esc(f.donor)}\n\n` +
      `<a href="${SITE}">متابعة التنفيذ</a>`;
    await broadcast(st, text);
  }

  st.seenGaps = [...new Set([...st.seenGaps, ...gapIds])];
  st.seenFunded = [...new Set([...st.seenFunded, ...fundedIds])];
  return newGaps.length + newFunded.length > 0;
}

/* ---------------- التشغيل ---------------- */
async function main() {
  const st =await  loadState();

  const updates = await tg("getUpdates", {
    offset: st.lastUpdateId + 1,
    timeout: 0,
    allowed_updates: ["message", "channel_post", "callback_query"],
  });

  if (updates.ok && Array.isArray(updates.result)) {
    for (const u of updates.result) {
      try {
        await handleUpdate(u, st);
      } catch (e) {
        console.error("update", e.message);
      }
      st.lastUpdateId = Math.max(st.lastUpdateId, u.update_id);
    }
  } else {
    console.error("getUpdates:", JSON.stringify(updates).slice(0, 300));
  }

  await detectAndAnnounce(st);
  await saveState(st);
}

main().catch((e) => {
  console.error(e);
  process.exit(1);
});
