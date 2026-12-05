(() => {
  const CLP = new Intl.NumberFormat("es-CL", { style: "currency", currency: "CLP", maximumFractionDigits: 0 });
  const $ = (id) => document.getElementById(id);
  const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const plano = (s) => (s || "").normalize("NFD").replace(/[̀-ͯ]/g, "").toLowerCase();
  const fechaLarga = (s) => new Date(s.length === 10 ? s + "T12:00:00" : s)
    .toLocaleDateString("es-CL", { day: "numeric", month: "long", year: "numeric" });

  let datos = [];
  let orden = { campo: "nombre", asc: true };

  fetch("data/parlamentarios.json", { cache: "no-cache" })
    .then((r) => { if (!r.ok) throw new Error(r.status); return r.json(); })
    .then(iniciar)
    .catch(() => {
      $("actualizado").textContent = "Los datos aún no están disponibles. Vuelve a intentarlo en unos minutos.";
    });

  function iniciar(j) {
    datos = j.parlamentarios;
    const d = j.dieta;
    $("actualizado").innerHTML =
      `Lista de diputados revisada el <strong>${fechaLarga(j.generado)}</strong> · ` +
      `Dieta vigente desde el ${fechaLarga(d.vigente_desde)} (<a href="${esc(d.fuente)}" target="_blank" rel="noopener">fuente</a>)`;

    const dip = datos.filter((p) => p.id.startsWith("D")).length;
    const sen = datos.length - dip;
    $("resumen").innerHTML = [
      ["Dieta bruta mensual", CLP.format(d.monto), "Igual para diputados y senadores"],
      ["Dieta bruta anual", CLP.format(d.monto * 12), "Por parlamentario"],
      ["Parlamentarios", datos.length, `${dip} diputados · ${sen} senadores`],
      ["Total en dietas al año", CLP.format(d.monto * 12 * datos.length), "Solo dietas, sin asignaciones"],
    ].map(([e, v, n]) => `<div class="tarjeta"><div class="etiqueta">${e}</div><div class="valor">${v}</div><div class="nota">${esc(n)}</div></div>`).join("");

    const partidos = [...new Set(datos.map((p) => p.partido).filter(Boolean))].sort((a, b) => a.localeCompare(b, "es"));
    $("partido").insertAdjacentHTML("beforeend", partidos.map((p) => `<option>${esc(p)}</option>`).join(""));

    ["buscar", "camara", "partido"].forEach((id) => $(id).addEventListener("input", pintar));
    document.querySelectorAll("thead th[data-campo]").forEach((th) => th.addEventListener("click", () => {
      const c = th.dataset.campo;
      orden = { campo: c, asc: orden.campo === c ? !orden.asc : true };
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
    const clave = orden.campo === "nombre" ? "apellidos" : orden.campo;
    const r = String(a[clave] ?? "").localeCompare(String(b[clave] ?? ""), "es");
    return orden.asc ? r : -r;
  }

  function pintar() {
    const lista = filtrados().sort(comparar);
    $("conteo").textContent = `${lista.length} de ${datos.length} parlamentarios`;
    document.querySelectorAll("thead th[data-campo]").forEach((th) => {
      th.classList.toggle("activo", th.dataset.campo === orden.campo);
      th.classList.toggle("asc", th.dataset.campo === orden.campo && orden.asc);
    });
    $("tabla").tBodies[0].innerHTML = lista.map((p) => {
      const senado = p.id.startsWith("S");
      const enlaces = Object.entries(p.enlaces || {})
        .map(([t, u]) => `<a href="${esc(u)}" target="_blank" rel="noopener">${esc(t)}</a>`).join("");
      return `<tr>
        <td class="izq"><strong>${esc(p.nombre)}</strong>${p.territorio ? `<span class="sub">${esc(p.territorio)}</span>` : ""}</td>
        <td class="izq"><span class="chip ${senado ? "Senado" : "Camara"}">${senado ? "Senado" : "Cámara"}</span></td>
        <td class="izq ocultar-movil">${esc(p.partido || "—")}</td>
        <td class="num">${CLP.format(p.dieta_bruta)}</td>
        <td class="izq enlaces">${enlaces}</td>
      </tr>`;
    }).join("");
  }
})();
