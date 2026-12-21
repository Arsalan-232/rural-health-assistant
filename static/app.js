"use strict";
const $ = (id) => document.getElementById(id);
const el = (tag, props = {}, ...kids) => {
  const n = document.createElement(tag);
  for (const [k, v] of Object.entries(props)) {
    if (k === "text") n.textContent = v;
    else if (k.startsWith("on")) n.addEventListener(k.slice(2), v);
    else n.setAttribute(k, v);
  }
  kids.forEach((c) => n.append(c));
  return n;
};
const state = { cfg: null, lang: localStorage.getItem("lang") || "en", tab: "check", sel: new Set(), age: "adult", village: null, ref: null };
const T = (k) => state.cfg.ui[k][state.lang];

async function getJSON(url, opts) {
  const r = await fetch(url, opts);
  const body = await r.json().catch(() => ({}));
  if (!r.ok) throw Object.assign(new Error("request failed"), { body, status: r.status });
  return body;
}
const post = (url, data) => getJSON(url, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(data) });

function speak(text, lang) {
  if (!("speechSynthesis" in window)) return;
  speechSynthesis.cancel();
  const u = new SpeechSynthesisUtterance(text);
  u.lang = state.cfg.speech[lang];
  speechSynthesis.speak(u);
}
const listenBtn = (text, lang) => el("button", { class: "btn", type: "button", text: "🔊 " + T("listen"), onclick: () => speak(text, lang) });

const TABS = ["check", "talk", "nearby", "aid", "book"];

function renderStatic() {
  document.documentElement.lang = state.lang;
  document.title = T("app_title");
  $("title").textContent = T("app_title");
  $("tagline").textContent = T("tagline");
  $("sos-label").textContent = "⚠ " + T("emergency");
  $("sos-call").textContent = "📞 " + T("call_108");
  $("disclaimer").textContent = T("disclaimer");
  $("h-who").textContent = T("who");
  $("h-symptoms").textContent = T("select_symptoms");
  $("l-pregnant").textContent = T("pregnant");
  $("l-days").textContent = T("days");
  $("go").textContent = T("get_advice");
  $("gemini-consent-label").textContent = T("gemini_consent");
  $("gemini-title").textContent = T("gemini_title");
  $("phrase-hint").textContent = T("phrase_hint");
  $("gps").textContent = "📍 " + T("use_gps");
  $("h-numbers").textContent = T("emergency");
  $("b-name").textContent = T("name");
  $("b-phone").textContent = T("phone");
  $("b-village").textContent = T("village");
  $("b-reason").textContent = T("reason");
  $("b-slot").textContent = T("slot");
  $("b-submit").textContent = T("submit");
  const slot = document.querySelector("#book-form select[name=slot]");
  slot.options[0].textContent = T("slot_morning");
  slot.options[1].textContent = T("slot_afternoon");

  $("langs").replaceChildren(...Object.entries(state.cfg.langs).map(([code, name]) =>
    el("button", { type: "button", text: name, "aria-pressed": String(code === state.lang), lang: code, onclick: () => setLang(code) })));
  $("tabs").replaceChildren(...TABS.map((t) =>
    el("button", { type: "button", role: "tab", text: T("tab_" + (t === "check" ? "check" : t)), "aria-selected": String(t === state.tab), onclick: () => setTab(t) })));

  const ages = [["infant", "age_infant"], ["child", "age_child"], ["adult", "age_adult"], ["elder", "age_elder"]];
  $("ages").replaceChildren(...ages.map(([id, k]) => el("button", { type: "button", class: "seg", text: T(k), "aria-pressed": String(state.age === id), onclick: () => { state.age = id; renderStatic(); } })));
  $("symptoms").replaceChildren(...state.cfg.symptoms.map((s) =>
    el("button", { type: "button", class: "seg" + (s.red ? " red" : ""), text: s.t[state.lang], "aria-pressed": String(state.sel.has(s.id)),
      onclick: (e) => { state.sel.has(s.id) ? state.sel.delete(s.id) : state.sel.add(s.id); e.currentTarget.setAttribute("aria-pressed", String(state.sel.has(s.id))); } })));

  renderPhrases(); renderAid(); renderNumbers();
  $("booking-disabled").textContent = "";
  if (state.lastResult) showResult(state.lastResult);
  if (state.coords) loadFacilities();
  if (state.ref) $("book-ok").textContent = T("booked") + " " + state.ref;
}

function renderVillages() {
  for (const sel of [$("village"), $("b-village-sel")]) {
    const cur = sel.value;
    const options = state.cfg.villages.length
      ? state.cfg.villages.map((v) => el("option", { value: v.id, text: v.name }))
      : [el("option", { value: "", text: T("village_unavailable") })];
    sel.replaceChildren(...options);
    if (cur) sel.value = cur;
  }
}

function renderPhrases() {
  const from = $("from"), to = $("to");
  if (!from.options.length) {
    for (const s of [from, to]) s.replaceChildren(...Object.entries(state.cfg.langs).map(([c, n]) => el("option", { value: c, text: n })));
    from.value = "en"; to.value = state.lang === "en" ? "hi" : state.lang;
    from.onchange = to.onchange = renderPhrases;
  }
  $("phrases").replaceChildren(...state.cfg.phrases.map((p) => el("li", {},
    el("div", { class: "a", lang: from.value, text: p[from.value] }),
    el("div", { class: "b", lang: to.value, text: p[to.value] }),
    listenBtn(p[to.value], to.value))));
}

function renderAid() {
  $("aid").replaceChildren(...state.cfg.first_aid.map((g) => el("article", { class: "aid" },
    el("h3", { text: g.title[state.lang] }),
    el("ol", {}, ...g.steps[state.lang].map((s) => el("li", { text: s }))),
    listenBtn(g.title[state.lang] + ". " + g.steps[state.lang].join(" "), state.lang))));
}

function renderNumbers() {
  $("numbers").replaceChildren(...state.cfg.numbers.map((n) => el("a", { class: "btn", href: "tel:" + n.number, text: n.number + " · " + n.label[state.lang] })));
}

function showResult(r) {
  state.lastResult = r;
  const box = $("result");
  box.hidden = false;
  box.className = "result " + r.level;
  const kids = [el("h3", { text: r.headline })];
  if (r.condition) kids.push(el("div", { class: "tag", text: T("likely") + ": " + r.condition }));
  kids.push(el("p", { text: r.advice }));
  if (r.extras.length) kids.push(el("ul", {}, ...r.extras.map((x) => el("li", { text: x }))));
  const speech = [r.headline, r.advice, ...r.extras].join(". ");
  kids.push(listenBtn(speech, state.lang));
  if (r.level === "emergency") kids.push(" ", el("a", { class: "btn danger", href: "tel:108", text: "📞 108" }));
  box.replaceChildren(...kids);
  if (r.level === "emergency") box.scrollIntoView({ block: "center" });
}

let facilityMap = null;
let facilityLayer = null;

function showFacilityMap(lat, lon, facilities) {
  const mapBox = $("facility-map");
  if (!window.L) {
    mapBox.textContent = "Map could not load. Use the map links in the facility cards.";
    return;
  }
  if (!facilityMap) {
    facilityMap = L.map(mapBox).setView([lat, lon], 12);
    L.tileLayer("https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png", {
      maxZoom: 19,
      attribution: '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors'
    }).addTo(facilityMap);
    facilityLayer = L.layerGroup().addTo(facilityMap);
  } else {
    facilityLayer.clearLayers();
    facilityMap.setView([lat, lon], 12);
    setTimeout(() => facilityMap.invalidateSize(), 100);
  }
  L.marker([lat, lon]).addTo(facilityLayer).bindPopup("Your selected location");
  facilities.forEach((f) => {
    const popup = document.createElement("div");
    const title = document.createElement("strong");
    title.textContent = f.name;
    popup.append(title, document.createElement("br"));
    const distance = document.createElement("span");
    distance.textContent = f.km + " km away";
    popup.append(distance);
    if (f.phone) {
      popup.append(document.createElement("br"));
      const phone = document.createElement("a");
      phone.href = "tel:" + f.phone.replace(/[^+\d]/g, "");
      phone.textContent = "Call " + f.phone;
      popup.append(phone);
    }
    L.marker([f.lat, f.lon]).addTo(facilityLayer).bindPopup(popup);
  });
  if (facilities.length) {
    const points = [[lat, lon], ...facilities.map(f => [f.lat, f.lon])];
    facilityMap.fitBounds(points, { padding: [24, 24], maxZoom: 13 });
  }
}

async function loadFacilities() {
  const { lat, lon } = state.coords;
  $("facilities").replaceChildren(el("li", { class: "facility-empty", text: "Searching nearby hospitals and health facilities…" }));
  // Render the user's location immediately, so a slow/unavailable directory
  // does not leave an empty map.
  showFacilityMap(lat, lon, []);
  try {
    const res = await getJSON(`/api/facilities?lat=${lat}&lon=${lon}&lang=${state.lang}`);
    showFacilityMap(lat, lon, res.facilities);
    if (!res.facilities.length) {
      $("facilities").replaceChildren(el("li", { class: "facility-empty", text: "No mapped health facilities were found within 20 km. This does not mean no hospital exists nearby. Try a wider area or use the official directories below." }));
      return;
    }
    $("facilities").replaceChildren(
      el("li", { class: "hint", text: res.notice || "Community-mapped results; verify before travelling." }),
      ...res.facilities.map((f) => {
        const card = el("li", {},
          el("div", { class: "k", text: f.kind_label }),
          el("div", { class: "n", text: f.name }),
          el("div", { class: "facility-meta", text: `${f.km} ${T("km_away")}${f.address ? " · " + f.address : ""}` })
        );
        const contacts = el("div", { class: "facility-contact" });
        if (f.phone) contacts.append(el("a", { class: "btn", href: "tel:" + f.phone.replace(/[^+\d]/g, ""), text: "📞 " + f.phone }));
        else contacts.append(el("span", { class: "facility-meta", text: "No phone number listed in map data" }));
        if (f.website && (f.website.startsWith("https://") || f.website.startsWith("http://"))) contacts.append(el("a", { class: "btn", href: f.website, target: "_blank", rel: "noopener", text: "Website" }));
        if (f.opening_hours) contacts.append(el("div", { class: "facility-meta", text: "Hours listed: " + f.opening_hours }));
        contacts.append(el("a", { class: "btn", href: f.map_url, target: "_blank", rel: "noopener", text: "Open map" }));
        card.append(contacts);
        return card;
      })
    );
  } catch (err) {
    showFacilityMap(lat, lon, []);
    $("facilities").replaceChildren(el("li", { class: "facility-empty", text: err.status === 503 ? "Your location is shown on the map, but the nearby facility directory did not respond. Please retry or use the official directories below." : "Your location is shown on the map, but nearby facilities could not be loaded. Check your internet connection and retry." }));
  }
}
function setVillage() {
  const v = state.cfg.villages.find((x) => x.id === $("village").value);
  state.coords = { lat: v.lat, lon: v.lon };
  loadFacilities();
}

function setTab(t) {
  state.tab = t;
  for (const id of TABS) $("tab-" + id).hidden = id !== t;
  document.querySelectorAll("#tabs button").forEach((b, i) => b.setAttribute("aria-selected", String(TABS[i] === t)));
  if (t === "nearby" && !state.coords) {
    $("facilities").replaceChildren(el("li", { class: "facility-empty", text: "Tap Use my location to search for nearby health places." }));
  }
}

function setLang(l) {
  state.lang = l;
  try { localStorage.setItem("lang", l); } catch {}
  state.lastResult = null; $("result").hidden = true;
  const to = $("to"); if (to.options.length) to.value = l === "en" ? "hi" : l;
  renderStatic();
}

async function init() {
  state.cfg = await getJSON("/api/config");
  if (!state.cfg.langs[state.lang]) state.lang = "en";
  renderStatic();
  $("place-search").addEventListener("click", async () => {
    const query = $("place-query").value.trim();
    $("place-status").textContent = "Finding that place…";
    if (query.length < 3) { $("place-status").textContent = "Enter village, district and state (at least 3 characters)."; return; }
    try {
      const place = await getJSON("/api/geocode?q=" + encodeURIComponent(query));
      state.coords = { lat: place.lat, lon: place.lon };
      $("place-status").textContent = "Showing nearby facilities around: " + place.label;
      loadFacilities();
    } catch (err) {
      $("place-status").textContent = err.body?.error || "Could not find that place. Try adding district and state.";
    }
  });
  $("place-query").addEventListener("keydown", (e) => {
    if (e.key === "Enter") { e.preventDefault(); $("place-search").click(); }
  });
  $("gps").addEventListener("click", () => {
    if (!navigator.geolocation) {
      $("facilities").replaceChildren(el("li", { class: "facility-empty", text: "This browser does not support location. Open this page in a modern browser over HTTPS, or use the official directories below." }));
      return;
    }
    $("facilities").replaceChildren(el("li", { class: "facility-empty", text: "Requesting your location permission…" }));
    navigator.geolocation.getCurrentPosition(
      (p) => { state.coords = { lat: p.coords.latitude, lon: p.coords.longitude }; loadFacilities(); },
      (err) => {
        const msg = err.code === 1
          ? "Location permission was denied. Allow location access for this site in your browser settings, then tap Use my location again."
          : err.code === 2
            ? "Your device could not determine your location. Turn on device location/GPS and try again."
            : "Location request timed out. Check that device location is on and try again.";
        $("facilities").replaceChildren(el("li", { class: "facility-empty", text: msg }));
      },
      { enableHighAccuracy: false, timeout: 20000, maximumAge: 300000 }
    );
  });
  $("go").addEventListener("click", async () => {
    $("check-error").textContent = "";
    $("gemini-result").hidden = true;
    $("gemini-text").textContent = "";
    if (!state.sel.size) { $("check-error").textContent = T("pick_one"); return; }
    const requestData = { symptoms: [...state.sel], age: state.age, pregnant: $("pregnant").checked, days: $("days").value || 0, lang: state.lang };
    try {
      const r = await post("/api/triage", requestData);
      state.lastResult = null;
      showResult(r);
      if ($("gemini-consent").checked && r.level !== "emergency") {
        $("gemini-result").hidden = false;
        $("gemini-text").textContent = T("gemini_loading");
        try {
          const ai = await post("/api/gemini-suggestion", {
            symptoms: requestData.symptoms, age: requestData.age,
            pregnant: requestData.pregnant, days: requestData.days, lang: requestData.lang
          });
          $("gemini-text").textContent = ai.suggestion;
        } catch {
          $("gemini-text").textContent = T("gemini_unavailable");
        }
      }
    } catch { $("check-error").textContent = T("form_error"); }
  });
  $("gemini-consent").addEventListener("change", () => {
    $("gemini-result").hidden = true;
    $("gemini-text").textContent = "";
  });
  $("book-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    const f = e.target; $("book-error").textContent = ""; $("book-ok").textContent = "";
    f.querySelectorAll("[aria-invalid]").forEach((n) => n.removeAttribute("aria-invalid"));
    const d = Object.fromEntries(new FormData(f)); d.lang = state.lang;
    try {
      const r = await post("/api/appointments", d);
      state.ref = r.ref; $("book-ok").textContent = T("booked") + " " + r.ref; f.reset();
    } catch (err) {
      $("book-error").textContent = T("form_error");
      Object.keys(err.body?.errors || {}).forEach((k) => f.elements[k]?.setAttribute("aria-invalid", "true"));
    }
  });
}
init();
