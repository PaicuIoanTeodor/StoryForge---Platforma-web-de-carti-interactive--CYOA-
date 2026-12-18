// Aplicația de utilizator (Vue 3, fără build): meniu + pagini. Fiecare pagină apelează doar API-ul (/api/...); logica de business rămâne pe server.
const {createApp, reactive, ref, computed, watch, onMounted, onUnmounted, nextTick} = Vue;
const api = SF.call, uid = SF.uid();

const store = reactive({me: null, route: parse(), toast: null, unread: 0});
function parse() { const h = location.hash.replace(/^#\/?/, ""); const [path, q] = h.split("?"); return {parts: path.split("/").filter(Boolean), query: Object.fromEntries(new URLSearchParams(q || ""))}; }
window.addEventListener("hashchange", () => { store.route = parse(); window.scrollTo(0, 0); });
const go = (h) => { location.hash = h; };
let toastTimer;
function toast(text, kind = "success") { store.toast = {text, kind}; clearTimeout(toastTimer); toastTimer = setTimeout(() => store.toast = null, 6000); }
async function loadMe() { store.me = await api(`/api/users/${uid}`); try { store.unread = (await api(`/api/users/${uid}/notifications`)).unread; } catch (e) {} }
const money = (p) => `${p.price.toFixed(2)} ${p.currency}`;
const date = (s) => new Date(s).toLocaleString("ro-RO", {dateStyle: "medium", timeStyle: "short"});
async function safe(fn) { try { return await fn(); } catch (e) { toast(e.message + (e.data && e.data.reason ? " Motiv: " + e.data.reason : ""), "danger"); loadMe(); } }

const Stars = {props: ["value"], template: `<span class="text-warning" :title="value + ' / 5'">{{ '★'.repeat(Math.round(value)) }}<span class="text-muted">{{ '★'.repeat(5 - Math.round(value)) }}</span></span>`};

// ---------- Descoperă: căutare, filtre, paginare ----------
const Browse = {components: {Stars}, setup() {
  const f = reactive({q: "", language: "", sort: "new", page: 1}), data = ref({items: [], pages: 1, total: 0}), favs = ref([]);
  const load = () => safe(async () => { const p = new URLSearchParams({...f, page_size: 6}); data.value = await api("/api/stories?" + p); });
  const loadFavs = () => safe(async () => favs.value = (await api(`/api/users/${uid}/favorites`)).ids);
  const toggle = (s) => safe(async () => { const on = favs.value.includes(s.id); await api(`/api/users/${uid}/favorites/${s.id}`, on ? "DELETE" : "PUT"); await loadFavs(); toast(on ? "Eliminată din favorite." : "Adăugată la favorite."); });
  watch(() => [f.language, f.sort], () => { f.page = 1; load(); });
  const search = () => { f.page = 1; load(); };
  const to = (n) => { f.page = n; load(); };
  onMounted(() => { load(); loadFavs(); });
  return {f, data, favs, toggle, search, to, me: computed(() => store.me)};
}, template: `
<div><h1 class="h4 mb-3">Descoperă povești</h1>
<form class="row g-2 mb-3" @submit.prevent="search">
  <div class="col-md-5"><input v-model="f.q" class="form-control" placeholder="Caută după titlu, autor sau sinopsis"></div>
  <div class="col-md-2"><select v-model="f.language" class="form-select"><option value="">Toate limbile</option><option value="ro">română</option><option value="en">engleză</option></select></div>
  <div class="col-md-3"><select v-model="f.sort" class="form-select"><option value="new">Cele mai noi</option><option value="rating">Cel mai bine cotate</option><option value="title">După titlu</option></select></div>
  <div class="col-md-2"><button class="btn btn-primary w-100">Caută</button></div></form>
<div v-if="!data.items.length" class="text-muted">Nu s-a găsit nicio poveste.</div>
<div class="row g-3"><div class="col-md-6 col-xl-4" v-for="s in data.items" :key="s.id"><div class="card h-100 shadow-sm"><div class="card-body d-flex flex-column">
  <div class="d-flex justify-content-between"><a :href="'#/poveste/' + s.slug" class="fw-semibold fs-5 text-decoration-none">{{ s.title }}</a>
    <button class="btn btn-sm" :class="favs.includes(s.id) ? 'btn-warning' : 'btn-outline-warning'" @click="toggle(s)" :title="favs.includes(s.id) ? 'Scoate din favorite' : 'Adaugă la favorite'">★</button></div>
  <div class="small text-muted">de {{ s.author }} · {{ s.language }} · {{ s.maturity }}<span v-if="s.author_id === me.id" class="badge text-bg-info ms-1">povestea ta</span></div>
  <p class="small mt-2 flex-grow-1">{{ s.synopsis }}</p>
  <div class="d-flex justify-content-between small"><span><stars :value="s.rating"/> {{ s.rating.toFixed(1) }}</span><span>{{ s.chapter_cost }} tokenuri / capitol</span></div></div></div></div></div>
<nav v-if="data.pages > 1" class="mt-3 d-flex align-items-center" style="gap:.5rem"><button class="btn btn-sm btn-outline-secondary" :disabled="f.page <= 1" @click="to(f.page - 1)">‹ Înapoi</button>
  <span class="small">Pagina {{ f.page }} din {{ data.pages }} ({{ data.total }} povești)</span><button class="btn btn-sm btn-outline-secondary" :disabled="f.page >= data.pages" @click="to(f.page + 1)">Înainte ›</button></nav></div>`};

// ---------- Povestea: capitole, recenzii, raportare ----------
const StoryPage = {components: {Stars}, props: ["slug"], setup(props) {
  const story = ref(null), reviews = ref([]), fav = ref(false), rev = reactive({rating: 5, comment: ""}), rep = reactive({open: false, reason: ""}), err = ref("");
  const mine = computed(() => story.value && story.value.author_id === store.me.id);
  const myReview = computed(() => reviews.value.find((r) => r.user_id === store.me.id));
  const load = async () => {
    try {
      story.value = await api(`/api/stories/${props.slug}`);
      reviews.value = await api(`/api/stories/${story.value.id}/reviews`);
      fav.value = (await api(`/api/users/${uid}/favorites`)).ids.includes(story.value.id);
      if (myReview.value) Object.assign(rev, {rating: myReview.value.rating, comment: myReview.value.comment || ""});
    } catch (e) { err.value = e.message + (e.data && e.data.reason ? " Motiv: " + e.data.reason : ""); }
  };
  const toggleFav = () => safe(async () => { await api(`/api/users/${uid}/favorites/${story.value.id}`, fav.value ? "DELETE" : "PUT"); fav.value = !fav.value; });
  const saveReview = () => safe(async () => { await api(`/api/users/${uid}/stories/${story.value.id}/review`, "PUT", {...rev}); toast("Recenzia a fost salvată."); await load(); });
  const delReview = () => safe(async () => { await api(`/api/users/${uid}/stories/${story.value.id}/review`, "DELETE"); rev.comment = ""; toast("Recenzia a fost ștearsă."); await load(); });
  const report = () => safe(async () => { await api(`/api/users/${uid}/stories/${story.value.id}/report`, "POST", {reason: rep.reason}); rep.open = false; rep.reason = ""; toast("Mulțumim! Administratorul va analiza raportarea."); });
  watch(() => props.slug, load); onMounted(load);
  return {story, reviews, fav, rev, rep, err, mine, myReview, toggleFav, saveReview, delReview, report, date, me: computed(() => store.me)};
}, template: `
<div v-if="err" class="alert alert-warning">{{ err }} <a href="#/">Înapoi la povești</a></div>
<div v-else-if="story"><a href="#/" class="small">‹ Toate poveștile</a>
  <div class="d-flex justify-content-between align-items-start mt-1"><div><h1 class="h3 mb-0">{{ story.title }}</h1>
    <div class="text-muted small">de {{ story.author }} · {{ story.language }} · {{ story.maturity }} · <stars :value="story.rating"/> {{ story.rating.toFixed(1) }}</div></div>
    <div><button class="btn btn-sm me-1" :class="fav ? 'btn-warning' : 'btn-outline-warning'" @click="toggleFav">★ {{ fav ? 'La favorite' : 'Adaugă la favorite' }}</button>
      <a class="btn btn-sm btn-outline-secondary" :href="'#/forum/nou?story=' + story.id + '&title=' + encodeURIComponent(story.title)">Discută în forum</a></div></div>
  <p class="mt-3">{{ story.synopsis }}</p>
  <h2 class="h5">Capitole</h2>
  <div class="list-group mb-4"><a v-for="c in story.chapters" :key="c.id" :href="'#/citeste/' + c.id" class="list-group-item list-group-item-action d-flex justify-content-between">
    <span>{{ c.number }}. {{ c.title }}</span><span class="small"><span v-if="c.unlocked" class="badge text-bg-success">deblocat</span><span v-else class="text-muted">{{ c.cost }} tokenuri</span></span></a></div>
  <h2 class="h5">Recenzii</h2>
  <div v-if="!reviews.length" class="text-muted small mb-2">Nicio recenzie încă.</div>
  <div v-for="r in reviews" :key="r.id" class="card card-body py-2 mb-2"><div class="d-flex justify-content-between"><span><b>{{ r.user }}</b> <stars :value="r.rating"/></span><span class="small text-muted">{{ date(r.created_at) }}</span></div><div class="small">{{ r.comment }}</div></div>
  <div v-if="!mine" class="card card-body mt-3"><div class="fw-semibold mb-2">{{ myReview ? 'Modifică recenzia ta' : 'Scrie o recenzie' }} <span class="small text-muted fw-normal">(după ce citești cel puțin un capitol)</span></div>
    <form @submit.prevent="saveReview"><div class="row g-2"><div class="col-md-2"><select v-model.number="rev.rating" class="form-select"><option v-for="n in 5" :key="n" :value="n">{{ n }} ★</option></select></div>
      <div class="col-md-7"><input v-model="rev.comment" class="form-control" maxlength="1000" placeholder="Comentariu (opțional)"></div>
      <div class="col-md-3"><button class="btn btn-primary me-1">Salvează</button><button v-if="myReview" type="button" class="btn btn-outline-danger" @click="delReview">Șterge</button></div></div></form>
    <div class="mt-3"><button v-if="!rep.open" class="btn btn-sm btn-outline-danger" @click="rep.open = true">Raportează povestea</button>
      <form v-else @submit.prevent="report" class="d-flex" style="gap:.5rem"><input v-model="rep.reason" class="form-control" placeholder="Motivul raportării" required><button class="btn btn-danger">Trimite</button><button type="button" class="btn btn-outline-secondary" @click="rep.open = false">Renunță</button></form></div></div>
  <div v-else class="alert alert-info mt-3 py-2">Aceasta este povestea ta: o poți edita din <a href="#/povestile-mele">Poveștile mele</a>.</div></div>
<div v-else class="text-muted">Se încarcă…</div>`};

// ---------- Cititorul de capitole ----------
const Reader = {props: ["id"], setup(props) {
  const d = ref(null), err = ref(null);
  const open = async (id) => { err.value = null; try { d.value = await api(`/api/users/${uid}/chapters/${id}/open`, "POST"); if (d.value.charged) toast(`${d.value.charged} tokenuri au fost scăzute. Sold: ${d.value.balance}.`, "info"); loadMe(); }
    catch (e) { d.value = null; err.value = e; loadMe(); } };
  watch(() => props.id, (v) => open(v)); onMounted(() => open(props.id));
  return {d, err, go};
}, template: `
<div v-if="err" class="alert" :class="err.data.error === 'insufficient_tokens' ? 'alert-warning' : 'alert-danger'">{{ err.message }}
  <span v-if="err.data.error === 'insufficient_tokens'"> <a href="#/magazin">Cumpără tokenuri sau un abonament</a>.</span> <a href="javascript:history.back()">Înapoi</a></div>
<div v-else-if="d"><a :href="'#/poveste/' + d.story.slug" class="small">‹ {{ d.story.title }}</a>
  <h1 class="h4 mt-1">{{ d.chapter.number }}. {{ d.chapter.title }}</h1>
  <div class="card card-body my-3" style="white-space:pre-wrap;line-height:1.7">{{ d.chapter.content }}</div>
  <div v-if="d.choices.length"><div class="fw-semibold mb-2">Ce alegi?</div>
    <div class="d-grid gap-2" style="max-width:520px"><template v-for="(c, i) in d.choices" :key="i">
      <a v-if="c.chapter_id" class="btn btn-outline-primary text-start" :href="'#/citeste/' + c.chapter_id">{{ c.text }}</a>
      <div v-else class="btn btn-outline-secondary text-start disabled">{{ c.text }} <small>(final)</small></div></template></div></div>
  <div v-else class="alert alert-secondary">Sfârșitul poveștii. <a :href="'#/poveste/' + d.story.slug">Lasă o recenzie</a>.</div></div>`};

// ---------- Favorite / Continuă lectura ----------
const Favorites = {setup() {
  const items = ref(null);
  const load = () => safe(async () => items.value = (await api(`/api/users/${uid}/favorites`)).stories);
  const remove = (s) => safe(async () => { await api(`/api/users/${uid}/favorites/${s.id}`, "DELETE"); toast("Eliminată din favorite."); load(); });
  onMounted(load); return {items, remove};
}, template: `<div><h1 class="h4 mb-3">Povești favorite</h1><div v-if="items && !items.length" class="text-muted">Nu ai povești favorite. Apasă ★ pe o poveste din <a href="#/">Descoperă</a>.</div>
<div class="list-group"><div v-for="s in items" :key="s.id" class="list-group-item d-flex justify-content-between align-items-center"><div><a :href="'#/poveste/' + s.slug" class="fw-semibold text-decoration-none">{{ s.title }}</a><div class="small text-muted">de {{ s.author }} · {{ s.rating.toFixed(1) }} ★</div></div>
<button class="btn btn-sm btn-outline-secondary" @click="remove(s)">Scoate</button></div></div></div>`};

const Continue = {setup() {
  const items = ref(null); onMounted(() => safe(async () => items.value = await api(`/api/users/${uid}/continue`))); return {items, date};
}, template: `<div><h1 class="h4 mb-3">Continuă lectura</h1><div v-if="items && !items.length" class="text-muted">Nu ai început nicio poveste. <a href="#/">Alege una</a>.</div>
<div class="list-group"><a v-for="p in items" :key="p.story.slug" :href="'#/citeste/' + p.chapter.id" class="list-group-item list-group-item-action d-flex justify-content-between"><span><b>{{ p.story.title }}</b> · capitolul {{ p.chapter.number }}: {{ p.chapter.title }}</span><span class="small text-muted">{{ date(p.updated_at) }}</span></a></div></div>`};

// ---------- Magazin: abonamente și pachete de tokenuri ----------
const Shop = {setup() {
  const plans = ref([]), packs = ref([]), pay = reactive({item: null, kind: "", card: ""});
  const load = () => safe(async () => { plans.value = await api("/api/plans"); packs.value = await api("/api/token-packs"); await loadMe(); });
  const start = (kind, item) => { pay.item = item; pay.kind = kind; pay.card = ""; };
  const confirm = () => safe(async () => { const path = pay.kind === "plan" ? `/api/users/${uid}/upgrade/${pay.item.id}` : `/api/users/${uid}/token-packs/${pay.item.id}/buy`;
    const r = await api(path, "POST", {card_number: pay.card}); toast(r.message); pay.item = null; load(); });
  const downgrade = (p) => safe(async () => { toast((await api(`/api/users/${uid}/downgrade/${p.id}`, "POST")).message); load(); });
  onMounted(load);
  return {plans, packs, pay, start, confirm, downgrade, money, me: computed(() => store.me)};
}, template: `
<div><h1 class="h4 mb-1">Magazin</h1><p class="text-muted">Soldul tău: <b>{{ me.wallet_balance }}</b> tokenuri.</p>
<div v-if="pay.item" class="card card-body border-primary mb-3"><div class="fw-semibold mb-2">{{ pay.kind === 'plan' ? 'Abonament ' + pay.item.name + ': ' + money(pay.item) + ' / ' + pay.item.interval_label : 'Pachet ' + pay.item.name + ': ' + pay.item.tokens + ' tokenuri pentru ' + money(pay.item) }}</div>
  <form @submit.prevent="confirm" class="d-flex" style="gap:.5rem;max-width:560px"><input v-model="pay.card" class="form-control" placeholder="Număr card (16 cifre)" inputmode="numeric" required><button class="btn btn-primary">Plătește</button><button type="button" class="btn btn-outline-secondary" @click="pay.item = null">Renunță</button></form>
  <div class="form-text">Card de test: 4242 4242 4242 4242 · se termină în 0002 = refuzat · 9995 = fonduri insuficiente.</div></div>
<h2 class="h5 mt-3">Abonamente</h2><div class="row g-3"><div class="col-md-4" v-for="p in plans" :key="p.id"><div class="card h-100 shadow-sm" :class="{'border-primary': me.subscription && me.subscription.plan === p.name}"><div class="card-body">
  <div class="fw-semibold">{{ p.name }}</div><div class="fs-5">{{ money(p) }} / {{ p.interval_label }}</div><div class="small text-muted mb-2">{{ p.description }}<br>{{ p.unlimited_reading ? 'Citire nelimitată' : p.tokens_per_period + ' tokenuri / perioadă' }}</div>
  <span v-if="me.subscription && me.subscription.plan === p.name" class="badge text-bg-primary">Planul tău</span>
  <div v-else><button class="btn btn-sm btn-primary me-1" @click="start('plan', p)">Upgrade</button><button class="btn btn-sm btn-outline-secondary" @click="downgrade(p)">Downgrade</button></div></div></div></div></div>
<h2 class="h5 mt-4">Pachete de tokenuri <span class="small text-muted fw-normal">(plată unică, fără abonament)</span></h2>
<div class="row g-3"><div class="col-md-4" v-for="k in packs" :key="k.id"><div class="card shadow-sm"><div class="card-body"><div class="fw-semibold">{{ k.name }}</div><div class="fs-5">{{ k.tokens }} tokenuri</div><div class="mb-2">{{ money(k) }}</div><button class="btn btn-sm btn-primary" @click="start('pack', k)">Cumpără</button></div></div></div></div></div>`};

// ---------- Contul meu ----------
const Account = {setup() {
  const payments = ref([]), tx = ref([]), notes = ref({items: [], unread: 0});
  const load = () => safe(async () => { await loadMe(); payments.value = await api(`/api/users/${uid}/payments`); tx.value = await api(`/api/users/${uid}/transactions`); notes.value = await api(`/api/users/${uid}/notifications`); });
  const cancel = () => safe(async () => { toast((await api(`/api/users/${uid}/cancel`, "POST")).message); load(); });
  const read = () => safe(async () => { await api(`/api/users/${uid}/notifications/read`, "POST"); load(); });
  onMounted(load);
  return {payments, tx, notes, cancel, read, date, me: computed(() => store.me)};
}, template: `
<div><h1 class="h4 mb-3">Contul meu</h1>
<div class="card card-body mb-3"><div class="row"><div class="col-md-4"><div class="small text-muted">Nume</div><div class="fw-semibold">{{ me.name }}</div></div>
  <div class="col-md-3"><div class="small text-muted">Sold tokenuri</div><div class="fw-semibold">{{ me.wallet_balance }}</div></div>
  <div class="col-md-5"><div class="small text-muted">Abonament</div><div class="fw-semibold">{{ me.subscription ? me.subscription.plan + ' (' + (me.subscription.status === 'active' ? 'activ' : 'anulat') + ') până la ' + date(me.subscription.period_end) : 'Fără abonament' }}</div>
    <button v-if="me.subscription && me.subscription.status === 'active'" class="btn btn-sm btn-outline-danger mt-1" @click="cancel">Anulează reînnoirea</button> <a href="#/magazin" class="btn btn-sm btn-outline-primary mt-1">Magazin</a></div></div></div>
<div class="row g-3"><div class="col-lg-6"><div class="d-flex justify-content-between"><h2 class="h5">Notificări <span v-if="notes.unread" class="badge text-bg-danger">{{ notes.unread }}</span></h2><button class="btn btn-sm btn-link" @click="read">Marchează citite</button></div>
  <div v-if="!notes.items.length" class="text-muted small">Nicio notificare.</div><div v-for="n in notes.items" :key="n.id" class="border-bottom py-1 small" :class="{'fw-semibold': !n.is_read}">{{ n.message }} <span class="text-muted">· {{ date(n.created_at) }}</span></div></div>
  <div class="col-lg-6"><h2 class="h5">Tranzacții tokenuri</h2><div v-if="!tx.length" class="text-muted small">Nicio tranzacție.</div>
  <div v-for="t in tx" :key="t.id" class="border-bottom py-1 small d-flex justify-content-between"><span>{{ t.description }}</span><span :class="t.amount > 0 ? 'text-success' : 'text-danger'">{{ t.amount > 0 ? '+' : '' }}{{ t.amount }}</span></div></div>
  <div class="col-12"><h2 class="h5">Plăți</h2><div v-if="!payments.length" class="text-muted small">Nicio plată.</div>
  <div v-for="p in payments" :key="p.id" class="border-bottom py-1 small d-flex justify-content-between"><span>{{ p.description }} · card ****{{ p.card_last4 }} <span v-if="p.failure_reason" class="text-danger">({{ p.failure_reason }})</span></span><span>{{ p.amount.toFixed(2) }} {{ p.currency }} · <span :class="p.status === 'succeeded' ? 'text-success' : 'text-danger'">{{ p.status }}</span></span></div></div></div></div>`};

// ---------- Poveștile mele (zona de autor) ----------
const MyStories = {setup() {
  const items = ref(null), stats = ref({stories: [], totals: {}}), form = ref(null), ch = ref(null);
  const load = () => safe(async () => {
    const list = await api(`/api/users/${uid}/stories`);
    items.value = await Promise.all(list.map((s) => api(`/api/users/${uid}/stories/${s.id}`)));
    stats.value = await api(`/api/users/${uid}/author-stats`);
  });
  const newStory = () => { form.value = {id: null, title: "", synopsis: "", language: "ro", maturity_rating: "all", status: "draft", default_chapter_cost: 1}; };
  const editStory = (s) => { form.value = {id: s.id, title: s.title, synopsis: s.synopsis || "", language: s.language, maturity_rating: s.maturity_rating, status: s.status, default_chapter_cost: s.chapter_cost}; };
  const saveStory = () => safe(async () => { const f = form.value; const body = {title: f.title, synopsis: f.synopsis, language: f.language, maturity_rating: f.maturity_rating, status: f.status, default_chapter_cost: f.default_chapter_cost};
    await api(f.id ? `/api/users/${uid}/stories/${f.id}` : `/api/users/${uid}/stories`, f.id ? "PUT" : "POST", body); toast(f.id ? "Povestea a fost modificată." : "Povestea a fost creată."); form.value = null; load(); });
  const delStory = (s) => confirm(`Ștergi povestea „${s.title}”?`) && safe(async () => { await api(`/api/users/${uid}/stories/${s.id}`, "DELETE"); toast("Povestea a fost ștearsă."); load(); });
  const newChapter = (s) => { ch.value = {story: s.id, id: null, number: s.chapters.length + 1, title: "", content: "", choices_text: ""}; };
  const editChapter = (s, c) => safe(async () => { const d = await api(`/api/users/${uid}/stories/${s.id}/chapters/${c.id}`);
    ch.value = {story: s.id, id: d.id, number: d.number, title: d.title, content: d.content, choices_text: d.choices.map((x) => `${x.text} => ${x.next || "final"}`).join("\n")}; });
  const saveChapter = () => safe(async () => { const c = ch.value; const body = {number: c.number, title: c.title, content: c.content, choices_text: c.choices_text};
    await api(`/api/users/${uid}/stories/${c.story}/chapters` + (c.id ? "/" + c.id : ""), c.id ? "PUT" : "POST", body); toast("Capitolul a fost salvat."); ch.value = null; load(); });
  const delChapter = (s, c) => confirm(`Ștergi capitolul ${c.number}?`) && safe(async () => { const r = await api(`/api/users/${uid}/stories/${s.id}/chapters/${c.id}`, "DELETE"); toast(r.message, r.mode === "soft" ? "info" : "success"); load(); });
  onMounted(load);
  return {items, stats, form, ch, newStory, editStory, saveStory, delStory, newChapter, editChapter, saveChapter, delChapter, me: computed(() => store.me)};
}, template: `
<div><div class="d-flex justify-content-between align-items-center mb-1"><h1 class="h4 mb-0">Poveștile mele</h1><button class="btn btn-primary btn-sm" @click="newStory" :disabled="me.is_banned">+ Scrie o poveste</button></div>
<p class="text-muted small">Doar tu vezi ciornele tale; poveștile publicate apar în Descoperă. Poți citi liniștit fără să scrii nimic.</p>
<form v-if="form" @submit.prevent="saveStory" class="card card-body shadow-sm mb-3"><div class="fw-semibold mb-2">{{ form.id ? 'Editează povestea' : 'Poveste nouă' }}</div>
  <div class="row g-2"><div class="col-md-6"><input v-model="form.title" class="form-control" placeholder="Titlu" required></div>
  <div class="col-md-2"><select v-model="form.language" class="form-select"><option value="ro">română</option><option value="en">engleză</option></select></div>
  <div class="col-md-2"><select v-model="form.maturity_rating" class="form-select"><option value="all">Toate vârstele</option><option value="teen">Adolescenți</option><option value="mature">Adulți</option></select></div>
  <div class="col-md-2"><select v-model="form.status" class="form-select"><option value="draft">ciornă</option><option value="published">publicată</option></select></div>
  <div class="col-md-10"><textarea v-model="form.synopsis" class="form-control" rows="2" placeholder="Sinopsis"></textarea></div>
  <div class="col-md-2"><input v-model.number="form.default_chapter_cost" type="number" min="0" max="100" class="form-control" title="Cost implicit per capitol (tokenuri)"></div></div>
  <div class="mt-2"><button class="btn btn-primary btn-sm me-1">Salvează</button><button type="button" class="btn btn-outline-secondary btn-sm" @click="form = null">Renunță</button></div></form>
<form v-if="ch" @submit.prevent="saveChapter" class="card card-body shadow-sm mb-3"><div class="fw-semibold mb-2">{{ ch.id ? 'Editează capitolul' : 'Capitol nou' }}</div>
  <div class="row g-2"><div class="col-md-2"><input v-model.number="ch.number" type="number" min="1" class="form-control" required></div><div class="col-md-10"><input v-model="ch.title" class="form-control" placeholder="Titlul capitolului" required></div>
  <div class="col-12"><textarea v-model="ch.content" rows="6" class="form-control" placeholder="Textul capitolului" required></textarea></div>
  <div class="col-12"><textarea v-model="ch.choices_text" rows="3" class="form-control" placeholder="Alegeri, câte una pe linie: text => numărul capitolului următor (sau final)"></textarea></div></div>
  <div class="mt-2"><button class="btn btn-primary btn-sm me-1">Salvează capitolul</button><button type="button" class="btn btn-outline-secondary btn-sm" @click="ch = null">Renunță</button></div></form>
<div v-if="items && !items.length" class="text-muted">Nu ai scris nicio poveste.</div>
<div v-for="s in items" :key="s.id" class="card shadow-sm mb-2"><div class="card-body"><div class="d-flex justify-content-between align-items-start"><div><span class="fw-semibold">{{ s.title }}</span>
  <span v-if="s.is_blocked" class="badge text-bg-danger ms-2">blocată</span><span v-else class="badge ms-2" :class="s.status === 'published' ? 'text-bg-success' : 'text-bg-secondary'">{{ s.status === 'published' ? 'publicată' : 'ciornă' }}</span></div>
  <div><button class="btn btn-sm btn-outline-primary me-1" @click="editStory(s)">Editează</button><button class="btn btn-sm btn-outline-success me-1" @click="newChapter(s)">+ Capitol</button><button class="btn btn-sm btn-outline-danger" @click="delStory(s)">Șterge</button></div></div>
  <div v-if="s.is_blocked" class="small text-danger mt-1">Motiv blocare: {{ s.block_reason }}</div>
  <div v-for="c in s.chapters" :key="c.id" class="d-flex justify-content-between border-top small py-1 mt-1"><span>{{ c.number }}. {{ c.title }} ({{ c.cost }} tokenuri)</span><span><a href="#" class="me-2" @click.prevent="editChapter(s, c)">editează</a><a href="#" class="text-danger" @click.prevent="delChapter(s, c)">șterge</a></span></div></div></div>
<h2 class="h5 mt-4">Statistici</h2><div class="table-responsive"><table class="table table-sm bg-white"><thead><tr><th>Poveste</th><th>Capitole</th><th>Cititori</th><th>Deblocări</th><th>Tokenuri câștigate</th><th>Favorite</th><th>Recenzii</th><th>Nota</th><th>Cel mai citit</th></tr></thead><tbody>
  <tr v-for="r in stats.stories" :key="r.story_id"><td>{{ r.title }}</td><td>{{ r.chapters }}</td><td>{{ r.readers }}</td><td>{{ r.unlocks }}</td><td>{{ r.tokens_earned }}</td><td>{{ r.favorites }}</td><td>{{ r.reviews }}</td><td>{{ r.rating.toFixed(1) }}</td><td>{{ r.top_chapter || '–' }}</td></tr>
  <tr v-if="!stats.stories.length"><td colspan="9" class="text-muted">Nu ai încă povești.</td></tr></tbody></table></div></div>`};

// ---------- Forum ----------
const Forum = {setup() {
  const cats = ref([]), threads = ref([]), cat = ref("");
  const load = () => safe(async () => { const d = await api("/api/forum/threads" + (cat.value ? "?category=" + cat.value : "")); cats.value = d.categories; threads.value = d.threads; });
  watch(cat, load); onMounted(load);
  return {cats, threads, cat, date};
}, template: `
<div><div class="d-flex justify-content-between align-items-center mb-2"><h1 class="h4 mb-0">Forum</h1><a href="#/forum/nou" class="btn btn-primary btn-sm">+ Subiect nou</a></div>
<div class="mb-3 d-flex flex-wrap" style="gap:.4rem"><button class="btn btn-sm" :class="cat === '' ? 'btn-primary' : 'btn-outline-primary'" @click="cat = ''">Toate</button>
  <button v-for="c in cats" :key="c.key" class="btn btn-sm" :class="cat === c.key ? 'btn-primary' : 'btn-outline-primary'" @click="cat = c.key">{{ c.name }}</button></div>
<div v-if="!threads.length" class="text-muted">Niciun subiect în această categorie.</div>
<div class="list-group"><a v-for="t in threads" :key="t.id" :href="'#/forum/' + t.id" class="list-group-item list-group-item-action"><div class="d-flex justify-content-between"><span class="fw-semibold">{{ t.title }}</span><span class="badge text-bg-light border">{{ t.category_name }}</span></div>
  <div class="small text-muted">de {{ t.author }} · {{ date(t.created_at) }} · {{ t.replies }} mesaje<span v-if="t.story"> · despre „{{ t.story.title }}”</span></div></a></div></div>`};

const NewThread = {props: ["query"], setup(props) {
  const cats = ref([]), f = reactive({title: props.query.title ? "Despre „" + props.query.title + "”" : "", category: props.query.story ? "recenzii" : "general", body: "", story_id: props.query.story ? Number(props.query.story) : null});
  onMounted(() => safe(async () => cats.value = (await api("/api/forum/threads")).categories));
  const save = () => safe(async () => { const t = await api(`/api/users/${uid}/forum/threads`, "POST", {...f}); toast("Subiectul a fost creat."); go("/forum/" + t.id); });
  return {cats, f, save};
}, template: `
<div><a href="#/forum" class="small">‹ Forum</a><h1 class="h4 mt-1">Subiect nou</h1>
<form @submit.prevent="save" class="card card-body shadow-sm" style="max-width:720px"><div class="row g-2"><div class="col-md-8"><input v-model="f.title" class="form-control" placeholder="Titlu" maxlength="150" required></div>
  <div class="col-md-4"><select v-model="f.category" class="form-select"><option v-for="c in cats" :key="c.key" :value="c.key">{{ c.name }}</option></select></div>
  <div class="col-12"><textarea v-model="f.body" rows="5" maxlength="2000" class="form-control" placeholder="Mesajul tău" required></textarea></div></div>
  <div v-if="f.story_id" class="small text-muted mt-1">Subiectul va fi legat de povestea selectată.</div><div class="mt-2"><button class="btn btn-primary btn-sm">Publică</button></div></form></div>`};

const Thread = {props: ["id"], setup(props) {
  const t = ref(null), body = ref(""), err = ref("");
  const load = async () => { try { t.value = await api(`/api/forum/threads/${props.id}`); } catch (e) { err.value = e.message; } };
  const reply = () => safe(async () => { await api(`/api/users/${uid}/forum/threads/${props.id}/posts`, "POST", {body: body.value}); body.value = ""; load(); });
  const delPost = (p) => confirm("Ștergi mesajul?") && safe(async () => { await api(`/api/forum/posts/${p.id}`, "DELETE"); load(); });
  const delThread = () => confirm("Ștergi tot subiectul?") && safe(async () => { await api(`/api/forum/threads/${props.id}`, "DELETE"); toast("Subiectul a fost șters."); go("/forum"); });
  const can = (authorId) => store.me.id === authorId || store.me.role === "admin";
  onMounted(load);
  return {t, body, err, reply, delPost, delThread, can, date};
}, template: `
<div v-if="err" class="alert alert-warning">{{ err }} <a href="#/forum">Înapoi la forum</a></div>
<div v-else-if="t"><a href="#/forum" class="small">‹ Forum</a>
  <div class="d-flex justify-content-between align-items-start mt-1"><div><h1 class="h4 mb-0">{{ t.title }}</h1><div class="small text-muted">{{ t.category_name }}<span v-if="t.story"> · <a :href="'#/poveste/' + t.story.slug">{{ t.story.title }}</a></span></div></div>
    <button v-if="can(t.author_id)" class="btn btn-sm btn-outline-danger" @click="delThread">Șterge subiectul</button></div>
  <div v-for="p in t.posts" :key="p.id" class="card card-body py-2 my-2"><div class="d-flex justify-content-between small text-muted"><span><b class="text-body">{{ p.author }}</b> · {{ date(p.created_at) }}</span>
    <a v-if="can(p.author_id)" href="#" class="text-danger" @click.prevent="delPost(p)">șterge</a></div><div style="white-space:pre-wrap">{{ p.body }}</div></div>
  <form @submit.prevent="reply" class="mt-3"><textarea v-model="body" rows="3" maxlength="2000" class="form-control mb-2" placeholder="Scrie un răspuns" required></textarea><button class="btn btn-primary btn-sm">Răspunde</button></form></div>`};

// ---------- aplicația ----------
const MENU = [["", "Descoperă"], ["continua", "Continuă lectura"], ["favorite", "Favorite"], ["magazin", "Magazin"], ["forum", "Forum"], ["povestile-mele", "Poveștile mele"], ["cont", "Contul meu"]];
const App = {components: {Browse, StoryPage, Reader, Favorites, Continue, Shop, Account, MyStories, Forum, NewThread, Thread}, setup() {
  onMounted(loadMe);
  const key = computed(() => store.route.parts[0] || "");
  const view = computed(() => {
    const [a, b] = store.route.parts;
    if (!a) return ["browse"]; if (a === "poveste") return ["story-page", {slug: b}]; if (a === "citeste") return ["reader", {id: b}];
    if (a === "favorite") return ["favorites"]; if (a === "continua") return ["continue"]; if (a === "magazin") return ["shop"]; if (a === "cont") return ["account"];
    if (a === "povestile-mele") return ["my-stories"]; if (a === "forum") return b === "nou" ? ["new-thread", {query: store.route.query}] : b ? ["thread", {id: b}] : ["forum"];
    return ["browse"];
  });
  return {store, key, view, MENU, go};
}, template: `
<div v-if="store.me"><div v-if="store.me.is_banned" class="alert alert-danger py-2">Contul tău este blocat. Motiv: {{ store.me.ban_reason }}</div>
<div class="row"><aside class="col-md-3 col-xl-2 mb-3"><div class="list-group shadow-sm">
  <a v-for="m in MENU" :key="m[0]" :href="'#/' + m[0]" class="list-group-item list-group-item-action d-flex justify-content-between align-items-center" :class="{active: key === m[0] || (m[0] === '' && ['poveste','citeste'].includes(key))}">{{ m[1] }}
    <span v-if="m[0] === 'cont' && store.unread" class="badge text-bg-danger">{{ store.unread }}</span><span v-if="m[0] === 'magazin'" class="badge text-bg-light border">{{ store.me.wallet_balance }} ⛁</span></a></div></aside>
  <section class="col-md-9 col-xl-10"><div v-if="store.toast" class="alert py-2" :class="'alert-' + store.toast.kind">{{ store.toast.text }}</div>
    <component :is="view[0]" v-bind="view[1] || {}" :key="store.route.parts.join('/')"></component></section></div></div>
<div v-else class="text-muted">Se încarcă…</div>`};
createApp(App).mount("#app");
