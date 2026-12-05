(() => {
  const CLP = new Intl.NumberFormat("es-CL", { style: "currency", currency: "CLP", maximumFractionDigits: 0 });
  const MESES = ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto", "septiembre", "octubre", "noviembre", "diciembre"];
  const $ = (id) => document.getElementById(id);
  const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const plano = (s) => (s || "").normalize("NFD").replace(/[̀-ͯ]/g, "").toLowerCase();
  const fecha = (s) => new Date(s.length === 10 ? s + "T12:00:00" : s).toLocaleDateString("es-CL", { day: "numeric", month: "long", year: "numeric" });
  const mes = (p) => (p ? `${MESES[p[1] - 1]} ${p[0]}` : "");
  const plata = (v) => (v == null ? `<span class="sin-dato">sin dato</span>` : CLP.format(v));
  const enlace = (u, t) => `<a href="${esc(u)}" target="_blank" rel="noopener">${esc(t)}</a>`;
  const promedio = (a) => (a.length ? a.reduce((x, y) => x + y, 0) / a.length : null);
  const tarjeta = ([e, v, n]) => `<div class="tarjeta"><div class="etiqueta">${e}</div><div class="valor">${v}</div><div class="nota">${n || ""}</div></div>`;

  const cache = {};
  const cargar = (archivo) => (cache[archivo] ||= fetch(`data/${archivo}`, { cache: "no-cache" })
    .then((r) => (r.ok ? r.json() : null)).catch(() => null));

  // ------------------------------------------------------------------ vistas

  const VISTAS = {
    parlamentarios: {
      archivo: "parlamentarios.json",
      cifra: (j) => `${j.parlamentarios.length} parlamentarios`,
      filas: (j) => j.parlamentarios,
      orden: { campo: "apellidos", asc: true },
      buscarEn: (p) => p.nombre,
      filtros: (j) => [
        { id: "camara", etiqueta: "Cámara", valor: (p) => p.camara, opciones: ["Senado", "Cámara de Diputadas y Diputados"] },
        { id: "partido", etiqueta: "Partido", valor: (p) => p.partido },
      ],
      encabezado: (j) => `
        <h2>Parlamentarios</h2>
        <p class="vista-intro">La dieta es la remuneración de diputados y senadores, y es la misma para ambos.
        Los gastos operacionales, el personal de apoyo y las asesorías se revisan en la ficha oficial de cada parlamentario.</p>
        <p class="actualizado">Lista de diputados revisada el <strong>${fecha(j.generado)}</strong> ·
        Dieta vigente desde el ${fecha(j.dieta.vigente_desde)} (${enlace(j.dieta.fuente, "fuente")})</p>`,
      resumen: (j) => {
        const d = j.dieta.monto, n = j.parlamentarios.length;
        const dip = j.parlamentarios.filter((p) => p.id[0] === "D").length;
        return [
          ["Dieta bruta mensual", CLP.format(d), "Igual para diputados y senadores"],
          ["Dieta bruta anual", CLP.format(d * 12), "Por parlamentario"],
          ["Parlamentarios", n, `${dip} diputados · ${n - dip} senadores`],
          ["Total en dietas al año", CLP.format(d * 12 * n), "Solo dietas, sin asignaciones"],
        ];
      },
      columnas: [
        { t: "Nombre", campo: "apellidos", izq: true, html: (p) => `<strong>${esc(p.nombre)}</strong>${p.territorio ? `<span class="sub">${esc(p.territorio)}</span>` : ""}` },
        { t: "Cámara", campo: "camara", izq: true, html: (p) => p.id[0] === "S" ? `<span class="chip senado">Senado</span>` : `<span class="chip camara">Cámara</span>` },
        { t: "Partido", campo: "partido", izq: true, movil: false, html: (p) => esc(p.partido || "—") },
        { t: "Dieta bruta mensual", campo: "dieta_bruta", html: (p) => plata(p.dieta_bruta) },
        { t: "Gastos y personal (fuente oficial)", izq: true, clase: "enlaces", html: (p) => Object.entries(p.enlaces || {}).map(([t, u]) => enlace(u, t)).join("") },
      ],
      notas: `
        <li><strong>Dieta parlamentaria:</strong> por el artículo 62 de la Constitución es la misma para diputados y senadores. El monto es el que publica el Senado en su página de transparencia.</li>
        <li><strong>Gastos operacionales, personal de apoyo y asesorías:</strong> son asignaciones parlamentarias. Según la Resolución N°12 del Consejo Resolutivo de Asignaciones Parlamentarias, son recursos para el ejercicio de la función parlamentaria y no ingresan al patrimonio del parlamentario. Cada cámara los publica mes a mes en la ficha enlazada.</li>
        <li>La lista de diputados y su militancia se actualizan cada mes desde los datos abiertos de la Cámara (opendata.camara.cl). La lista de senadores se revisa a mano desde senado.cl.</li>`,
    },

    alcaldes: {
      archivo: "alcaldes.json",
      cifra: (j) => `${j.alcaldes.length} comunas con datos`,
      filas: (j) => j.alcaldes,
      orden: { campo: "bruta", asc: false },
      buscarEn: (p) => `${p.comuna} ${p.nombre}`,
      filtros: () => [{ id: "region", etiqueta: "Región", valor: (p) => p.region }],
      encabezado: (j) => `
        <h2>Alcaldes</h2>
        <p class="vista-intro">Remuneración bruta mensual informada por cada municipalidad. Varía entre comunas según el grado de la escala municipal y las asignaciones de cada una.</p>
        <p class="actualizado">Datos revisados el <strong>${fecha(j.generado)}</strong> ·
        Fuente: ${enlace(j.fuente, "datos abiertos del Portal de Transparencia")}</p>`,
      resumen: (j) => {
        const ok = j.alcaldes.filter((a) => a.bruta && !a.revisar);
        const v = ok.map((a) => a.bruta);
        const max = ok.reduce((a, b) => (b.bruta > (a?.bruta || 0) ? b : a), null);
        const min = ok.reduce((a, b) => (b.bruta < (a?.bruta || Infinity) ? b : a), null);
        return [
          ["Comunas con datos", `${j.alcaldes.length} de ${j.total_comunas}`, "Las demás no publican el dato en el Portal"],
          ["Promedio bruto mensual", CLP.format(promedio(v)), "Entre las comunas con datos"],
          ["Más alto", CLP.format(max.bruta), esc(max.comuna)],
          ["Más bajo", CLP.format(min.bruta), esc(min.comuna)],
        ];
      },
      columnas: [
        { t: "Comuna", campo: "comuna", izq: true, html: (p) => `<strong>${esc(p.comuna)}</strong><span class="sub">${esc(p.region)}</span>` },
        { t: "Alcalde o alcaldesa", campo: "nombre", izq: true, html: (p) => `${esc(p.nombre)}<span class="sub">${esc(p.cargo)}${p.grado ? ` · grado ${esc(p.grado)}` : ""}</span>` },
        { t: "Bruto mensual", campo: "bruta", html: (p) => `${plata(p.bruta)}<span class="sub">${mes(p.periodo)}</span>${p.revisar ? `<span class="aviso" title="Monto bajo el mínimo legal de un alcalde: probablemente un pago parcial o un error en lo informado por el municipio">posible pago parcial</span>` : ""}` },
        { t: "Líquido", campo: "liquida", movil: false, html: (p) => plata(p.liquida) },
        { t: "Fuente", izq: true, clase: "enlaces", html: (p) => enlace(p.fuente, "Transparencia del municipio") },
      ],
      notas: `
        <li><strong>Remuneración bruta:</strong> es el total antes de impuestos y cotizaciones, e incluye las asignaciones del cargo. El líquido es lo que efectivamente se recibe.</li>
        <li>Cada fila muestra el mes más reciente que publicó esa municipalidad. Algunas publican con atraso, por eso los meses pueden diferir.</li>
        <li>Los montos marcados como «posible pago parcial» están bajo el mínimo legal de un alcalde. Suelen ser pagos de una parte del mes o errores en lo que informó el municipio, y no se consideran en el promedio, el máximo ni el mínimo.</li>
        <li>Si una comuna no aparece, es porque su municipalidad no informó la remuneración del alcalde en los datos abiertos del Portal de Transparencia.</li>
        <li>Los datos vienen de lo que cada municipalidad publica por Ley de Transparencia y se actualizan cada mes. Si ves un error, la fuente enlazada es la referencia oficial.</li>`,
    },

    concejales: {
      archivo: "concejales.json",
      cifra: (j) => `${j.concejales.length} concejales en ${j.comunas} comunas`,
      filas: (j) => j.concejales,
      orden: { campo: "comuna", asc: true },
      buscarEn: (p) => `${p.comuna} ${p.nombre}`,
      filtros: () => [
        { id: "region", etiqueta: "Región", valor: (p) => p.region },
        { id: "comuna", etiqueta: "Comuna", valor: (p) => p.comuna, depende: "region" },
      ],
      encabezado: (j) => `
        <h2>Concejales</h2>
        <p class="vista-intro">Los concejales no tienen sueldo: reciben una dieta mensual que fija cada concejo municipal dentro del rango que permite la Ley 18.695.</p>
        <p class="actualizado">Datos revisados el <strong>${fecha(j.generado)}</strong> ·
        Fuente: ${enlace(j.fuente, "datos abiertos del Portal de Transparencia")}</p>`,
      resumen: (j) => {
        const v = j.concejales.filter((a) => a.bruta && !a.revisar).map((a) => a.bruta);
        return [
          ["Concejales con datos", j.concejales.length, `${j.comunas} de 345 comunas`],
          ["Dieta bruta promedio", CLP.format(promedio(v)), "Mensual"],
          ["Más alta", CLP.format(Math.max(...v)), "Mensual"],
          ["Más baja", CLP.format(Math.min(...v)), "Mensual"],
        ];
      },
      columnas: [
        { t: "Nombre", campo: "nombre", izq: true, html: (p) => `<strong>${esc(p.nombre)}</strong><span class="sub">${esc(p.cargo)}</span>` },
        { t: "Comuna", campo: "comuna", izq: true, html: (p) => `${esc(p.comuna)}<span class="sub">${esc(p.region)}</span>` },
        { t: "Dieta bruta", campo: "bruta", html: (p) => p.revisar
          ? `<span class="sin-dato">${plata(p.bruta)}</span><span class="aviso" title="El municipio informó un monto que no corresponde a una dieta real">monto mal informado</span>`
          : `${plata(p.bruta)}<span class="sub">${mes(p.periodo)}</span>` },
        { t: "Líquido", campo: "liquida", movil: false, html: (p) => p.revisar ? `<span class="sin-dato">—</span>` : plata(p.liquida) },
        { t: "Fuente", izq: true, clase: "enlaces", html: (p) => enlace(p.fuente, "Transparencia del municipio") },
      ],
      notas: `
        <li>Algunos municipios informaron montos imposibles (por ejemplo, $16). Se muestran como «monto mal informado» y no se consideran en el promedio, el máximo ni el mínimo; la fuente enlazada es la referencia oficial.</li>
        <li><strong>Dieta:</strong> según el artículo 88 de la Ley 18.695, los concejales reciben una dieta mensual de entre 7,8 y 15,6 UTM, que fija cada concejo. Además, en enero reciben 7,8 UTM adicionales si asistieron al menos al 75% de las sesiones del año anterior.</li>
        <li>Por eso la dieta varía entre comunas y, en algunos casos, de un mes a otro. Cada fila muestra el mes más reciente que publicó la municipalidad.</li>
        <li>Si una comuna o un concejal no aparece, es porque la municipalidad no lo informó en los datos abiertos del Portal de Transparencia.</li>`,
    },

    consejeros: {
      archivo: "consejeros.json",
      cifra: (j) => `${j.consejeros.length} consejeros con datos`,
      filas: (j) => j.consejeros,
      orden: { campo: "region", asc: true },
      buscarEn: (p) => p.nombre,
      filtros: () => [{ id: "region", etiqueta: "Región", valor: (p) => p.region }],
      encabezado: (j) => `
        <h2>Consejeros regionales</h2>
        <p class="vista-intro">Los consejeros regionales no tienen sueldo: reciben una dieta fijada por la Ley 19.175, que depende de su asistencia a sesiones del consejo y de comisiones.</p>
        <p class="actualizado">Datos revisados el <strong>${fecha(j.generado)}</strong> ·
        Fuente: ${enlace(j.fuente, "datos abiertos del Portal de Transparencia")}</p>`,
      resumen: (j) => {
        const v = j.consejeros.map((a) => a.bruta).filter(Boolean);
        const regiones = new Set(j.consejeros.map((c) => c.region)).size;
        return [
          ["Consejeros con datos", j.consejeros.length, `${regiones} regiones`],
          ["Dieta bruta promedio", CLP.format(promedio(v)), "Mensual, según asistencia"],
          ["Más alta", CLP.format(Math.max(...v)), "Mensual"],
          ["Más baja", CLP.format(Math.min(...v)), "Mensual"],
        ];
      },
      columnas: [
        { t: "Nombre", campo: "nombre", izq: true, html: (p) => `<strong>${esc(p.nombre)}</strong><span class="sub">${esc(p.cargo)}</span>` },
        { t: "Región", campo: "region", izq: true, html: (p) => esc(p.region) },
        { t: "Dieta bruta", campo: "bruta", html: (p) => `${plata(p.bruta)}<span class="sub">${mes(p.periodo)}</span>` },
        { t: "Líquido", campo: "liquida", movil: false, html: (p) => plata(p.liquida) },
        { t: "Fuente", izq: true, clase: "enlaces", html: (p) => enlace(p.fuente, "Transparencia del gobierno regional") },
      ],
      notas: `
        <li><strong>Dieta:</strong> según el artículo 39 de la Ley 19.175, corresponde a 20 UTM mensuales por asistir a las sesiones del consejo, más 4 UTM por cada sesión de comisión, con un máximo de 12 UTM al mes. El presidente del consejo recibe un 20% más.</li>
        <li>Por eso la dieta cambia de un mes a otro según la asistencia. Cada fila muestra el mes más reciente que publicó el gobierno regional.</li>
        <li>Si falta algún consejero, es porque su gobierno regional no lo informó en los datos abiertos del Portal de Transparencia.</li>`,
    },
  };

  // ------------------------------------------------------------------ cifras del selector

  Object.entries(VISTAS).forEach(([clave, v]) => cargar(v.archivo).then((j) => {
    $(`cifra-${clave}`).textContent = j ? v.cifra(j) : "Datos en preparación";
  }));

  // ------------------------------------------------------------------ navegación

  window.addEventListener("hashchange", () => {
    mostrar();
    if (window.innerWidth < 760) $("vista").scrollIntoView({ behavior: "smooth", block: "start" });
  });
  mostrar();

  function mostrar() {
    const clave = location.hash.slice(1);
    document.querySelectorAll(".opcion").forEach((a) => {
      const activa = a.dataset.vista === clave;
      a.classList.toggle("activa", activa);
      a.setAttribute("aria-selected", activa);
    });
    const v = VISTAS[clave];
    if (!v) {
      $("vista").innerHTML = `<p class="vista-vacia">Elige una de las opciones de arriba para ver el detalle.</p>`;
      return;
    }
    $("vista").innerHTML = `<p class="vista-vacia">Cargando…</p>`;
    cargar(v.archivo).then((j) => {
      if (location.hash.slice(1) !== clave) return;
      if (!j) {
        $("vista").innerHTML = `<p class="vista-vacia">Estos datos todavía se están preparando. Vuelve a intentarlo más tarde.</p>`;
        return;
      }
      pintarVista(v, j);
    });
  }

  function pintarVista(v, j) {
    const filas = v.filas(j);
    const filtros = v.filtros(j).map((f) => ({
      ...f,
      opciones: f.opciones || [...new Set(filas.map(f.valor).filter(Boolean))].sort((a, b) => a.localeCompare(b, "es")),
    }));
    let orden = { ...v.orden };

    $("vista").innerHTML = `
      <div class="vista-encabezado">${v.encabezado(j)}</div>
      <div class="resumen">${v.resumen(j).map(tarjeta).join("")}</div>
      <div class="filtros">
        <label class="buscar"><span>Buscar</span><input id="f-buscar" type="search" placeholder="Escribe un nombre${v === VISTAS.alcaldes || v === VISTAS.concejales ? " o una comuna" : ""}" autocomplete="off"></label>
        ${filtros.map((f) => `<label><span>${f.etiqueta}</span><select id="f-${f.id}"><option value="">Todas</option>${f.opciones.map((o) => `<option>${esc(o)}</option>`).join("")}</select></label>`).join("")}
      </div>
      <p class="conteo" id="conteo"></p>
      <div class="tabla-contenedor"><table>
        <thead><tr>${v.columnas.map((c, i) => `<th data-i="${i}" class="${c.izq ? "izq" : ""} ${c.movil === false ? "ocultar-movil" : ""} ${c.campo ? "ordenable" : ""}">${c.t}</th>`).join("")}</tr></thead>
        <tbody id="cuerpo"></tbody>
      </table></div>
      <section class="notas"><h3>Cómo leer estos datos</h3><ul>${v.notas}</ul></section>`;

    const pintarFilas = () => {
      const q = plano($("f-buscar").value.trim());
      const lista = filas.filter((p) => (!q || plano(v.buscarEn(p)).includes(q))
        && filtros.every((f) => { const s = $(`f-${f.id}`).value; return !s || f.valor(p) === s; }));
      lista.sort((a, b) => {
        const x = a[orden.campo], y = b[orden.campo];
        if (x == null) return 1;
        if (y == null) return -1;
        const r = typeof x === "number" ? x - y : String(x).localeCompare(String(y), "es");
        return orden.asc ? r : -r;
      });
      $("conteo").textContent = `${lista.length} de ${filas.length} resultados`;
      document.querySelectorAll("#vista th").forEach((th) => {
        const c = v.columnas[th.dataset.i];
        th.classList.toggle("activo", c.campo === orden.campo);
        th.classList.toggle("asc", c.campo === orden.campo && orden.asc);
      });
      $("cuerpo").innerHTML = lista.map((p) => `<tr>${v.columnas.map((c) =>
        `<td class="${c.izq ? "izq" : "num"} ${c.movil === false ? "ocultar-movil" : ""} ${c.clase || ""}">${c.html(p)}</td>`).join("")}</tr>`).join("")
        || `<tr><td colspan="${v.columnas.length}" class="izq sin-dato">No hay resultados con esos filtros.</td></tr>`;
    };

    $("f-buscar").addEventListener("input", pintarFilas);
    filtros.forEach((f) => $(`f-${f.id}`).addEventListener("input", () => {
      // un filtro dependiente (comuna) solo ofrece opciones del filtro padre (región)
      filtros.filter((h) => h.depende === f.id).forEach((h) => {
        const padre = $(`f-${f.id}`).value;
        const ops = [...new Set(filas.filter((p) => !padre || f.valor(p) === padre).map(h.valor))].sort((a, b) => a.localeCompare(b, "es"));
        $(`f-${h.id}`).innerHTML = `<option value="">Todas</option>` + ops.map((o) => `<option>${esc(o)}</option>`).join("");
      });
      pintarFilas();
    }));
    document.querySelectorAll("#vista th.ordenable").forEach((th) => th.addEventListener("click", () => {
      const c = v.columnas[th.dataset.i];
      orden = orden.campo === c.campo ? { campo: c.campo, asc: !orden.asc } : { campo: c.campo, asc: typeof filas[0]?.[c.campo] !== "number" };
      pintarFilas();
    }));
    pintarFilas();
  }
})();
