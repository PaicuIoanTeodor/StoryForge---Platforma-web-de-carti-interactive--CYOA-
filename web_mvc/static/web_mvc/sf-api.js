// Clientul API folosit de ambele interfețe Vue (aplicația de utilizator și pagina de administrare a planurilor).
// Adresa API-ului vine din <meta name="sf-api"> (gol = același site; altfel gazda WebAPI, ex. http://proiect-api-demo.com), tokenul din <meta name="sf-token">.
const SF = (() => {
  const meta = (n) => (document.querySelector(`meta[name="${n}"]`) || {}).content || "";
  async function call(path, method = "GET", body) {
    let res;
    try {
      res = await fetch(meta("sf-api") + path, {method, headers: {"Content-Type": "application/json", "Authorization": "Bearer " + meta("sf-token")},
                                                 body: body === undefined ? undefined : JSON.stringify(body)});
    } catch (e) { throw Object.assign(new Error("API-ul nu răspunde (verifică adresa și CORS)."), {status: 0, data: {}}); }
    const data = await res.json().catch(() => ({}));
    if (res.status === 401) { location.href = "/login/?next=" + encodeURIComponent(location.pathname); throw new Error("Sesiune expirată."); }
    if (!res.ok) {
      const fields = data.fields ? " " + Object.values(data.fields).flat().join(" ") : "";
      // contul blocat: motivul este în banner, aici mesajul rămâne scurt
      const msg = data.error === "account_banned" ? "Acțiune indisponibilă cât timp contul este blocat." : (data.message || "Eroare") + fields;
      throw Object.assign(new Error(msg), {status: res.status, data});
    }
    return data;
  }
  return {call, uid: () => Number(meta("sf-uid")) || null, api: () => meta("sf-api") || location.origin};
})();
