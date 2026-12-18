// Administrarea planurilor prin operațiile CRUD ale API-ului (Laborator 7): GET /api/plans, POST, PUT, DELETE (dezactivare logică).
const {createApp, reactive, ref, onMounted} = Vue;
const api = SF.call;
const blank = () => ({id: null, name: "", description: "", billing_interval: "month", currency: "RON", price: 0, tokens_per_period: 0, unlimited_reading: false, provider_price_id: "", is_active: true});

createApp({setup() {
  const plans = ref([]), form = ref(null), msg = reactive({text: "", kind: "success"}), fieldErrors = ref({}), apiUrl = SF.api();
  const say = (text, kind = "success") => Object.assign(msg, {text, kind});
  const load = async () => { try { plans.value = await api("/api/plans?all=1"); } catch (e) { say(e.message, "danger"); } };
  const add = () => { form.value = blank(); fieldErrors.value = {}; };
  const edit = (p) => { form.value = {id: p.id, name: p.name, description: p.description || "", billing_interval: p.interval, currency: p.currency, price: p.price,
                                       tokens_per_period: p.tokens_per_period, unlimited_reading: p.unlimited_reading, provider_price_id: "", is_active: p.is_active}; fieldErrors.value = {}; };
  const save = async () => {
    const f = form.value; fieldErrors.value = {};
    try {
      const saved = await api(f.id ? `/api/plans/${f.id}` : "/api/plans", f.id ? "PUT" : "POST", {...f, id: undefined});
      say(f.id ? `Planul „${saved.name}” a fost modificat (PUT).` : `Planul „${saved.name}” a fost creat (POST).`); form.value = null; load();
    } catch (e) { fieldErrors.value = (e.data && e.data.fields) || {}; say(e.status === 422 ? "Date invalide – vezi câmpurile marcate." : e.message, "danger"); }
  };
  const deactivate = async (p) => {
    if (!confirm(`Dezactivezi planul „${p.name}”? Abonamentele existente rămân, dar clienții nu îl mai pot alege.`)) return;
    try { await api(`/api/plans/${p.id}`, "DELETE"); say(`Planul „${p.name}” a fost dezactivat (DELETE logic).`); load(); } catch (e) { say(e.message, "danger"); }
  };
  onMounted(load);
  return {plans, form, msg, fieldErrors, apiUrl, add, edit, save, deactivate};
}, template: `
<div><div class="d-flex justify-content-between align-items-center mb-1"><h1 class="h4 mb-0">Planuri de abonament – prin API</h1><button class="btn btn-primary btn-sm" @click="add">+ Plan nou</button></div>
<p class="text-muted small">Interfață Vue care folosește operațiile CRUD ale WebAPI-ului de la <code>{{ apiUrl }}</code>: <code>GET/POST /api/plans</code>, <code>GET/PUT/DELETE /api/plans/&lt;id&gt;</code>.</p>
<div v-if="msg.text" class="alert py-2" :class="'alert-' + msg.kind">{{ msg.text }}</div>
<form v-if="form" @submit.prevent="save" class="card card-body shadow-sm mb-3"><div class="fw-semibold mb-2">{{ form.id ? 'Editează planul #' + form.id : 'Plan nou' }}</div>
  <div class="row g-2">
    <div class="col-md-4"><label class="form-label small">Nume</label><input v-model="form.name" class="form-control" :class="{'is-invalid': fieldErrors.name}"><div class="invalid-feedback">{{ (fieldErrors.name || []).join(' ') }}</div></div>
    <div class="col-md-8"><label class="form-label small">Descriere</label><input v-model="form.description" class="form-control" :class="{'is-invalid': fieldErrors.description}"><div class="invalid-feedback">{{ (fieldErrors.description || []).join(' ') }}</div></div>
    <div class="col-md-2"><label class="form-label small">Perioada</label><select v-model="form.billing_interval" class="form-select"><option value="month">lunar</option><option value="year">anual</option></select></div>
    <div class="col-md-2"><label class="form-label small">Moneda</label><select v-model="form.currency" class="form-select"><option>RON</option><option>EUR</option></select></div>
    <div class="col-md-2"><label class="form-label small">Preț</label><input v-model.number="form.price" type="number" step="0.01" class="form-control" :class="{'is-invalid': fieldErrors.price}"><div class="invalid-feedback">{{ (fieldErrors.price || []).join(' ') }}</div></div>
    <div class="col-md-3"><label class="form-label small">Tokenuri pe perioadă</label><input v-model.number="form.tokens_per_period" type="number" class="form-control" :class="{'is-invalid': fieldErrors.tokens_per_period}"><div class="invalid-feedback">{{ (fieldErrors.tokens_per_period || []).join(' ') }}</div></div>
    <div class="col-md-3 d-flex flex-column justify-content-end"><div class="form-check"><input v-model="form.unlimited_reading" type="checkbox" class="form-check-input" id="ul"><label for="ul" class="form-check-label">Citire nelimitată</label></div>
      <div class="form-check"><input v-model="form.is_active" type="checkbox" class="form-check-input" id="ac"><label for="ac" class="form-check-label">Plan activ</label></div></div></div>
  <div class="mt-3"><button class="btn btn-primary btn-sm me-1">Salvează</button><button type="button" class="btn btn-outline-secondary btn-sm" @click="form = null">Renunță</button></div></form>
<table class="table table-sm bg-white align-middle"><thead><tr><th>#</th><th>Nume</th><th>Preț</th><th>Perioada</th><th>Tokenuri</th><th>Stare</th><th></th></tr></thead><tbody>
  <tr v-for="p in plans" :key="p.id" :class="{'text-muted': !p.is_active}"><td>{{ p.id }}</td><td>{{ p.name }}</td><td>{{ p.price.toFixed(2) }} {{ p.currency }}</td><td>{{ p.interval_label }}</td><td>{{ p.unlimited_reading ? 'nelimitat' : p.tokens_per_period }}</td>
    <td><span class="badge" :class="p.is_active ? 'text-bg-success' : 'text-bg-secondary'">{{ p.is_active ? 'activ' : 'dezactivat' }}</span></td>
    <td class="text-end"><button class="btn btn-sm btn-outline-primary me-1" @click="edit(p)">Editează</button><button class="btn btn-sm btn-outline-danger" :disabled="!p.is_active" @click="deactivate(p)">Dezactivează</button></td></tr>
  <tr v-if="!plans.length"><td colspan="7" class="text-muted">Niciun plan.</td></tr></tbody></table></div>`}).mount("#app");
