(() => {
  const CLP = new Intl.NumberFormat("es-CL", { style: "currency", currency: "CLP", maximumFractionDigits: 0 });
  const MESES = ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto", "septiembre", "octubre", "noviembre", "diciembre"];
  const $ = (id) => document.getElementById(id);
  const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const periodo = (p) => (p ? `${MESES[p[1] - 1]} ${p[0]}` : "—");
  const plano = (s) => (s || "").normalize("NFD").replace(/[̀-ͯ]/g, "").toLowerCase();

  let datos = [];
  let orden = { campo: "gastos_operacionales", asc: false };
  let abierto = null;

  fetch("data/parlamentarios.json", { cache: "no-cache" })
    .then((r) => { if (!r.ok) throw new Error(r.status); return r.json(); })
    .then(iniciar)
    .catch(() => {
      $("actualizado").textContent = "Los datos aún no están disponibles. Vuelve a intentarlo en unos minutos.";
    });

  function iniciar(j) {
    datos = j.parlamentarios;
    const fecha = new Date(j.generado).toLocaleDateString("es-CL", { day: "numeric", month: "long", year: "numeric" });
    $("actualizado").innerHTML =
      `Última revisión: <strong>${fecha}</strong> · Dietas del Senado: ${periodo(j.periodos.senado.dieta)} · ` +
      `Gastos del Senado: ${periodo(j.periodos.senado.gastos)} · Gastos de la Cámara: ${periodo(j.periodos.camara.gastos)}`;

    const suma = (arr, k) => arr.reduce((a, p) => a + (p[k] || 0), 0);
    const dip = datos.filter((p) => p.id.startsWith("D"));
    const sen = datos.filter((p) => p.id.startsWith("S"));
    $("resumen").innerHTML = [
      ["Dieta bruta mensual", CLP.format(j.dieta_bruta), "Igual para diputados y senadores"],
      ["Parlamentarios", datos.length, `${dip.length} diputados · ${sen.length} senadores`],
      ["Gastos operacionales Senado", CLP.format(suma(sen, "gastos_operacionales")), periodo(j.periodos.senado.gastos)],
      ["Gastos operacionales Cámara", CLP.format(suma(dip, "gastos_operacionales")), periodo(j.periodos.camara.gastos)],
    ].map(([e, v, n]) => `<div class="tarjeta"><div class="etiqueta">${e}</div><div class="valor">${v}</div><div class="nota">${esc(n)}</div></div>`).join("");

    const partidos = [...new Set(datos.map((p) => p.partido).filter(Boolean))].sort((a, b) => a.localeCompare(b, "es"));
    $("partido").insertAdjacentHTML("beforeend", partidos.map((p) => `<option>${esc(p)}</option>`).join(""));
    if (!partidos.length) $("partido").closest("label").hidden = true;

    ["buscar", "camara", "partido"].forEach((id) => $(id).addEventListener("input", pintar));
    document.querySelectorAll("thead th").forEach((th) => th.addEventListener("click", () => {
      const c = th.dataset.campo;
      orden = { campo: c, asc: orden.campo === c ? !orden.asc : ["nombre", "camara", "partido"].includes(c) };
      pintar();
    }));
    pintar();
  }

  function filtrados() {
    const q = plano($("buscar").value.trim());
    const cam = $("camara").value, par = $("partido").value;
    return datos.filter((p) =>
      (!q || plano(p.nombre).includes(q)) && (!cam || p.camara === cam) && (!par || p.partido === par));
  }

  function comparar(a, b) {
    const { campo, asc } = orden;
    const clave = campo === "nombre" ? "apellidos" : campo;
    let x = a[clave], y = b[clave];
    if (x == null && y == null) return 0;
    if (x == null) return 1;
    if (y == null) return -1;
    const r = typeof x === "string" ? x.localeCompare(y, "es") : x - y;
    return asc ? r : -r;
  }

  function pintar() {
    const lista = filtrados().sort(comparar);
    $("conteo").textContent = `${lista.length} de ${datos.length} parlamentarios · toca una fila para ver el detalle`;
    document.querySelectorAll("thead th").forEach((th) => {
      th.classList.toggle("activo", th.dataset.campo === orden.campo);
      th.classList.toggle("asc", th.dataset.campo === orden.campo && orden.asc);
    });
    const num = (v, sub) => v == null ? `<span class="sin-dato">sin dato</span>` : CLP.format(v) + (sub ? `<span class="sub">${sub}</span>` : "");
    $("tabla").tBodies[0].innerHTML = lista.map((p) => {
      const senado = p.id.startsWith("S");
      const fila = `<tr class="fila" data-id="${esc(p.id)}">
        <td class="izq"><strong>${esc(p.nombre)}</strong></td>
        <td class="izq"><span class="chip ${senado ? "Senado" : "Camara"}">${senado ? "Senado" : "Cámara"}</span></td>
        <td class="izq ocultar-movil">${esc(p.partido || "—")}</td>
        <td class="num">${num(p.dieta_bruta, p.dieta_liquida != null ? "líquido " + CLP.format(p.dieta_liquida) : "")}</td>
        <td class="num">${num(p.gastos_operacionales)}</td>
        <td class="num ocultar-movil">${p.personal_apoyo == null ? `<span class="sin-dato">${senado ? "no incluido" : "sin dato"}</span>` : num(p.personal_apoyo, `${p.personal_apoyo_n} personas`)}</td>
      </tr>`;
      return fila + (abierto === p.id ? detalle(p) : "");
    }).join("");
    document.querySelectorAll("tr.fila").forEach((tr) => tr.addEventListener("click", () => {
      abierto = abierto === tr.dataset.id ? null : tr.dataset.id;
      pintar();
    }));
  }

  function detalle(p) {
    const filas = (obj, fmt) => Object.entries(obj || {})
      .filter(([, v]) => v)
      .sort((a, b) => b[1] - a[1])
      .map(([k, v]) => `<tr><td>${esc(k.charAt(0) + k.slice(1).toLowerCase())}</td><td>${fmt(v)}</td></tr>`).join("")
      || `<tr><td colspan="2" class="sin-dato">Sin montos informados</td></tr>`;
    const cargos = p.personal_apoyo_cargos && Object.keys(p.personal_apoyo_cargos).length
      ? `<div><h3>Personal de apoyo por cargo</h3><table>${filas(p.personal_apoyo_cargos, (v) => v)}</table></div>` : "";
    return `<tr class="detalle"><td colspan="6"><div class="detalle-grid">
      <div><h3>Gastos operacionales del mes</h3><table>${filas(p.gastos_detalle, CLP.format)}</table></div>
      ${cargos}
      <div><h3>Fuente oficial</h3><p><a href="${esc(p.fuente)}" target="_blank" rel="noopener">Ver en el sitio de ${p.id.startsWith("S") ? "Senado" : "la Cámara"}</a></p></div>
    </div></td></tr>`;
  }
})();
