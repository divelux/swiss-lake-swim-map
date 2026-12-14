/*!
 * Swiss Lake & River Swim Map
 * (c) 2026 DIVELUX Inc. MIT License.
 * Data: FOEN (Bathing water quality) and the cantons of Zurich, Zug, Thurgau and Geneva, via opendata.swiss.
 * Reads data/snapshot.json, saved by update.py.
 */
(function () {
  "use strict";
  var MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
  var STEP = ["na", "ex", "go", "su", "po"];
  var EEA = ["Not classifiable", "Excellent", "Good", "Sufficient", "Poor"];
  var EEA_DE = ["nicht klassierbar", "ausgezeichnet", "gut", "ausreichend", "mangelhaft"];
  var LAB = { "Ausgezeichnet": "Excellent", "Gut": "Good", "Ausreichend": "Sufficient", "Mangelhaft": "Poor",
    "Bonne": "Good (bonne)", "Moyenne": "Average (moyenne)", "Peut être momentanément polluée": "May be temporarily polluted",
    "Mauvaise": "Poor (mauvaise)", "A": "Class A", "B": "Class B", "C": "Class C", "D": "Class D" };
  var CANTON = { ZH: "Zurich", ZG: "Zug", TG: "Thurgau", GE: "Geneva" };
  var S = null, map = null, group = null, markers = {}, colourBy = "eea";
  var F = { q: "", canton: "", cat: "", cant: false };
  var out = function (k) { return document.querySelector('[data-o="' + k + '"]'); };

  function esc(s) {
    return String(s == null ? "" : s).replace(/[&<>"']/g, function (c) { return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]; });
  }
  function fmtDate(d) {
    if (!d) return "—";
    var p = String(d).slice(0, 10).split("-");
    return (+p[2]) + " " + MONTHS[+p[1] - 1] + " " + p[0];
  }
  function lab(l) { return LAB[l] || l || "—"; }
  function eeaStep(w) { return w.eea == null ? 0 : w.eea; }
  function lastStep(w) { return w.last && w.last.st ? w.last.st : 0; }
  function colourOf(w) { return STEP[colourBy === "eea" ? eeaStep(w) : lastStep(w)]; }
  function srcName(k) { return k === "bafu" ? "FOEN" : "Canton of " + (CANTON[k.toUpperCase()] || k.toUpperCase()); }
  function sampleDate(L) { return L.sd || L.d; }
  function oldYear(d) { return d && +d.slice(0, 4) < +String(S.newestSample).slice(0, 4) - 1; }

  function eeaHtml(w, small) {
    if (w.eea == null) return '<span class="ism-mut">not a FOEN bathing water</span>';
    return '<i class="ism-sw q-' + STEP[w.eea] + '"></i>' + esc(EEA[w.eea]) + (small ? " <small>" + esc(w.eeaYear) + "</small>" : "");
  }
  function lastHtml(w) {
    var L = w.last;
    if (!L) return '<span class="ism-mut">none</span>';
    var h = '<i class="ism-sw q-' + STEP[L.st || 0] + '"></i>' + esc(lab(L.lab));
    h += " <small" + (oldYear(L.d) ? ' class="ism-old"' : "") + ">" + esc(fmtDate(L.d)) + (oldYear(L.d) ? " (old)" : "") + "</small>";
    return h;
  }

  /* ---------- status line ---------- */
  function status() {
    var n = S.waters.length, f = S.waters.filter(function (w) { return w.eea != null; }).length;
    out("status").innerHTML = '<span class="ism-live ism-live--off">Saved copy</span>Data saved ' + esc(fmtDate(S.generated)) +
      ". Newest cantonal sample in the data: " + esc(fmtDate(S.newestSample)) + ". " + f + " FOEN bathing waters and " + (n - f) + " further cantonal sites.";
    var m = new Date().getMonth() + 1;
    out("season").innerHTML = m >= 6 && m <= 9
      ? "<strong>Bathing season.</strong> Cantons sample from about June to September; new results appear on the cantonal websites first."
      : "<strong>Outside the bathing season.</strong> Most places are sampled from June to September, so the newest results are from the last summer. <span lang=\"de\">Ausserhalb der Badesaison.</span>";
  }

  /* ---------- map ---------- */
  function popup(w) {
    var L = w.last, h = [];
    h.push('<div class="ism-pop">');
    h.push('<p class="ism-pop-k">' + esc([w.canton, w.muni, w.water].filter(Boolean).join(" · ")) + (w.cat ? " · " + (w.cat === "river" ? "River" : "Lake") : "") + "</p>");
    h.push('<p class="ism-pop-n">' + esc(w.name) + "</p>");
    if (w.cname && w.cname !== w.name) h.push('<p class="ism-pop-c">Cantonal sampling point: ' + esc(w.cname) + "</p>");
    h.push('<dl class="ism-pop-d">');
    h.push("<div><dt>EEA rating (FOEN)</dt><dd>" + (w.eea == null ? "None" : '<i class="ism-sw q-' + STEP[w.eea] + '"></i>' + esc(EEA[w.eea]) + " <small>season " + esc(w.eeaYear) + "</small>") + "</dd></div>");
    h.push("<div><dt>Latest cantonal result</dt><dd>" + (L ? '<i class="ism-sw q-' + STEP[L.st || 0] + '"></i>' + esc(lab(L.lab)) + " <small>" + (w.src.indexOf("zg") >= 0 ? "assessed " : "") + esc(fmtDate(L.d)) + "</small>" : "None") + "</dd></div>");
    h.push("</dl>");
    if (L && L.ec !== undefined) h.push('<p class="ism-pop-c">Latest sample ' + esc(fmtDate(sampleDate(L))) + ": <em>E. coli</em> " + esc(L.ec) + ", enterococci " + esc(L.ie) + " per 100 mL.</p>");
    var hs = (w.hist || []).slice(0, 5);
    if (hs.length > 1) {
      var counts = hs[0].ec !== undefined;
      h.push('<table class="ism-mini"><thead><tr><th>Date</th>' + (counts ? "<th>E. coli</th><th>Enteroc.</th>" : "<th>Result</th>") + "</tr></thead><tbody>");
      hs.forEach(function (s) {
        h.push("<tr><td>" + esc(fmtDate(s.d)) + "</td>" + (counts ? "<td>" + esc(s.ec) + "</td><td>" + esc(s.ie) + "</td>" : '<td><i class="ism-sw q-' + STEP[s.st || 0] + '"></i>' + esc(lab(s.lab)) + "</td>") + "</tr>");
      });
      h.push("</tbody></table>" + (counts ? '<p class="ism-pop-c">Per 100 mL. n.d. = not detected.</p>' : ""));
    }
    var links = [];
    if (w.office) links.push('<a href="' + esc(w.office) + '" target="_blank" rel="noopener">Cantonal office</a>');
    w.src.forEach(function (k) { if (S.sources[k]) links.push('<a href="' + esc(S.sources[k].url) + '" target="_blank" rel="noopener">Data: ' + esc(srcName(k)) + "</a>"); });
    h.push('<p class="ism-pop-l">' + links.join("") + "</p></div>");
    return h.join("");
  }
  function icon(w) {
    var cls = "ism-dot q-" + colourOf(w) + (w.eea == null ? " ism-dot--c" : w.cat === "river" ? " ism-dot--riv" : "");
    return L.divIcon({ className: "ism-pin", iconSize: [24, 24], iconAnchor: [12, 12], popupAnchor: [0, -10], html: '<span class="' + cls + '"></span>' });
  }
  function buildMap() {
    var el = document.getElementById("ism-map");
    el.innerHTML = "";
    map = L.map(el, { scrollWheelZoom: false, zoomSnap: 0.5, minZoom: 6, maxBounds: [[45.2, 5.2], [48.4, 11.2]] }).setView([46.8, 8.2], 8);
    var tiles = L.tileLayer("https://tile.openstreetmap.org/{z}/{x}/{y}.png", {
      maxZoom: 18, attribution: '© <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> · Data: FOEN, cantons ZH ZG TG GE via opendata.swiss'
    }).addTo(map);
    tiles.on("tileerror", function () { el.classList.add("ism-map--notiles"); });
    map.on("focus click", function () { map.scrollWheelZoom.enable(); });
    map.on("blur mouseout", function () { map.scrollWheelZoom.disable(); });
    group = L.featureGroup().addTo(map);
    S.waters.forEach(function (w) {
      var m = L.marker([w.lat, w.lon], { icon: icon(w), title: w.name, alt: w.name, keyboard: true, riseOnHover: true, zIndexOffset: w.eea == null ? 0 : 200 });
      m.bindPopup(function () { return popup(w); }, { maxWidth: 320, minWidth: 240, autoPanPaddingTopLeft: [56, 16], autoPanPaddingBottomRight: [16, 16] });
      markers[w.id] = m;
    });
    home();
  }
  function home() { map.fitBounds(L.latLngBounds(S.waters.map(function (w) { return [w.lat, w.lon]; })), { padding: [12, 12] }); }
  function recolour() { S.waters.forEach(function (w) { markers[w.id].setIcon(icon(w)); }); }

  /* ---------- filters ---------- */
  function visible(w) {
    if (F.canton && w.canton !== F.canton) return false;
    if (F.cat && w.cat !== F.cat) return false;
    if (F.cant && !w.last) return false;
    if (F.q) {
      var t = [w.name, w.cname, w.canton, w.muni, w.water].join(" ").toLowerCase();
      if (F.q.split(/\s+/).some(function (x) { return t.indexOf(x) < 0; })) return false;
    }
    return true;
  }
  function apply(fit) {
    var shown = S.waters.filter(visible);
    group.clearLayers();
    shown.forEach(function (w) { group.addLayer(markers[w.id]); });
    rows(shown);
    if (fit && shown.length && (F.canton || F.q || F.cat || F.cant)) map.fitBounds(group.getBounds(), { padding: [30, 30], maxZoom: 12 });
    else if (fit) home();
  }

  /* ---------- lists ---------- */
  function show(id) {
    var w = S.waters.find(function (x) { return x.id === id; }), m = markers[id];
    if (!w || !m) return;
    if (!group.hasLayer(m)) group.addLayer(m);
    document.getElementById("ism-map").scrollIntoView({ behavior: "smooth", block: "center" });
    map.setView([w.lat, w.lon], Math.max(map.getZoom(), 12));
    setTimeout(function () { m.openPopup(); }, 350);
  }
  function rows(list) {
    out("count").textContent = list.length === S.waters.length
      ? S.waters.length + " places. Select a name to see it on the map."
      : list.length + " of " + S.waters.length + " places match the filters.";
    out("rows").innerHTML = list.map(function (w) {
      return '<tr><th scope="row"><button type="button" class="ism-link" data-show="' + esc(w.id) + '">' + esc(w.name) + "</button>" +
        "<small>" + esc([w.muni, w.water].filter(Boolean).join(" · ")) + "</small></th>" +
        "<td>" + esc(w.canton) + "</td><td>" + eeaHtml(w, true) + "</td><td>" + lastHtml(w) + "</td></tr>";
    }).join("") || '<tr><td colspan="4">Nothing matches. Clear the search or pick another canton.</td></tr>';
  }
  function poor() {
    var list = S.waters.filter(function (w) { return w.eea === 4 || w.eea === 3; }).sort(function (a, b) { return b.eea - a.eea || a.canton.localeCompare(b.canton) || a.name.localeCompare(b.name); });
    out("poorintro").textContent = list.length
      ? list.length + " FOEN bathing waters had a Poor or Sufficient EEA rating in the saved data. A rating covers several seasons; a recent cantonal result, where there is one, is shown next to it."
      : "No FOEN bathing water had a Poor or Sufficient rating in the saved data.";
    out("poor").innerHTML = list.map(function (w) {
      return "<li><strong>" + esc(w.name) + "</strong> · " + esc([w.canton, w.muni, w.water].filter(Boolean).join(", ")) +
        "<br><small>EEA: " + esc(EEA[w.eea]) + " (season " + esc(w.eeaYear) + ")" + (w.last ? " · latest cantonal result: " + esc(lab(w.last.lab)) + ", " + esc(fmtDate(w.last.d)) : "") + "</small>" +
        ' <button type="button" class="ism-link" data-show="' + esc(w.id) + '">Show on map</button></li>';
    }).join("");
  }
  function sources() {
    var order = ["bafu", "zh", "zg", "tg", "tgsites", "ge"], h = [];
    order.forEach(function (k) {
      var s = S.sources[k];
      if (!s) return;
      h.push('<tr><td><a href="' + esc(s.url) + '">' + esc(s.title || s.url) + "</a></td><td>" + esc(s.publisher || "") + "</td><td>" +
        (s.termsUrl ? '<a href="' + esc(s.termsUrl) + '">' + esc(s.terms) + "</a>" : esc(s.terms || "")) + "</td><td>" + esc(fmtDate(s.modified)) + (s.dataStatus ? "<small>data status " + esc(fmtDate(s.dataStatus)) + "</small>" : "") + "</td></tr>");
    });
    if (h.length) out("sources").innerHTML = h.join("");
  }
  function legend() {
    var e = colourBy === "eea";
    out("legendt").textContent = e ? "EEA water quality rating (FOEN)" : "Latest cantonal result (ZH, ZG, TG, GE)";
    var t = e ? EEA : ["No cantonal result", "Excellent, class A or bonne", "Good, class B or moyenne", "Sufficient, class C", "Poor, class D"];
    for (var i = 0; i <= 4; i++) out("l" + i).textContent = t[i];
    for (var j = 1; j <= 4; j++) out("d" + j).textContent = e ? EEA_DE[j] : "";
  }

  /* ---------- start ---------- */
  function init(data) {
    S = data;
    status();
    var sel = document.querySelector('[data-f="canton"]');
    S.waters.map(function (w) { return w.canton; }).filter(function (c, i, a) { return c && a.indexOf(c) === i; }).sort().forEach(function (c) {
      var o = document.createElement("option"); o.value = c; o.textContent = c; sel.appendChild(o);
    });
    buildMap();
    poor();
    sources();
    apply(false);
    sel.addEventListener("change", function () { F.canton = sel.value; apply(true); });
    var cs = document.querySelector('[data-f="cat"]');
    cs.addEventListener("change", function () { F.cat = cs.value; apply(true); });
    var qi = document.querySelector('[data-f="q"]'), tm;
    qi.addEventListener("input", function () { clearTimeout(tm); tm = setTimeout(function () { F.q = qi.value.trim().toLowerCase(); apply(true); }, 200); });
    document.querySelector('[data-f="cant"]').addEventListener("change", function (e) { F.cant = e.target.checked; apply(true); });
    document.querySelectorAll('input[name="colour"]').forEach(function (r) {
      r.addEventListener("change", function () { colourBy = r.value; legend(); recolour(); });
    });
    document.addEventListener("click", function (e) {
      var b = e.target.closest("[data-show]");
      if (b) show(b.getAttribute("data-show"));
    });
  }

  fetch("data/snapshot.json", { cache: "no-cache" })
    .then(function (r) { if (!r.ok) throw new Error(r.status); return r.json(); })
    .then(init)
    .catch(function () {
      out("status").textContent = "The saved data could not be loaded. Try reloading the page.";
      document.getElementById("ism-map").classList.add("ism-map--off");
    });
})();
