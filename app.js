(() => {
  const CLP = new Intl.NumberFormat("es-CL", { style: "currency", currency: "CLP", maximumFractionDigits: 0 });
  const MESES = ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto", "septiembre", "octubre", "noviembre", "diciembre"];
  const $ = (id) => document.getElementById(id);
  const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const plano = (s) => (s || "").normalize("NFD").replace(/[̀-ͯ]/g, "").toLowerCase();
  const fecha = (s) => new Date(s.length === 10 ? s + "T12:00:00" : s).toLocaleDateString("es-CL", { day: "numeric", month: "long", year: "numeric" });
  // fechas del Portal: «2026/03/11 00:00:00.000» en los datos abiertos o «11/03/2026» en la ficha
  const diaMesAnio = (t) => {
    const m = String(t || "").match(/(\d{4})[\/-](\d{1,2})[\/-](\d{1,2})/) || String(t || "").match(/(\d{1,2})[\/-](\d{1,2})[\/-](\d{4})/);
    if (!m) return null;
    const [a, me, d] = m[1].length === 4 ? [m[1], m[2], m[3]] : [m[3], m[2], m[1]];
    return { anio: a, texto: `${d.padStart(2, "0")}/${me.padStart(2, "0")}/${a}` };
  };
  const mes = (p) => (p ? `${MESES[p[1] - 1]} ${p[0]}` : "");
  const plata = (v) => (v == null ? `<span class="sin-dato">sin dato</span>` : CLP.format(v));
  const enlace = (u, t) => `<a href="${esc(u)}" target="_blank" rel="noopener">${esc(t)}</a>`;
  const promedio = (a) => (a.length ? a.reduce((x, y) => x + y, 0) / a.length : null);
  const millones = (v) => `$${(v / 1e6).toLocaleString("es-CL", { maximumFractionDigits: 1 })} M`;
  // Datos faltantes: siempre se dice por qué falta, con la misma regla para todas las personas
  const FALTA_LIQUIDO = "El organismo dejó este campo vacío o en $0 en su planilla de Transparencia Activa. El enlace «Fuente» lleva a la publicación oficial.";
  const FALTA_PARTIDO = "No se encontró a esta persona entre los electos de 2024 según el Servel. Suele tratarse de reemplazos o subrogancias, o de un nombre escrito distinto en ambas fuentes.";
  const falta = (texto, motivo) => `<span class="falta" title="${esc(motivo)}">${texto}</span>`;
  const liquidoHtml = (p) => (p.liquida == null ? falta("no informado por el organismo", FALTA_LIQUIDO) : `<strong>${CLP.format(p.liquida)}</strong>`);
  const partidoHtml = (p) => p.partido
    ? `${esc(p.partido)}${p.pacto && p.pacto !== p.partido ? `<span class="sub">${esc(p.pacto)}</span>` : ""}`
    : falta("no identificado en el Servel", FALTA_PARTIDO);
  const NOTA_FALTANTES = `
    <li><strong>Datos faltantes:</strong> la plataforma no completa ni estima los montos que un organismo no publicó. Si un organismo no publica un dato, se indica en la misma celda:
      «<em>no informado por el organismo</em>» significa que el organismo dejó el campo vacío o en $0 en su planilla oficial (puedes comprobarlo en el enlace «Fuente»);
      «<em>no identificado en el Servel</em>» significa que esa persona no se encontró entre los electos de 2024, por ejemplo porque es reemplazante o subrogante.
      Los datos faltantes se concentran por organismo, no por persona ni por partido: cuando un organismo no informa un campo, falta para todo su personal.</li>`;
  const filaDesglose = ([t, v]) => (v ? `<li><span>${t}</span><strong>${CLP.format(v)}</strong></li>` : "");
  const tarjeta = ([e, v, n]) => `<div class="tarjeta"><div class="etiqueta">${e}</div><div class="valor">${v}</div><div class="nota">${n || ""}</div></div>`;

  const cache = {};
  const cargar = (archivo) => (cache[archivo] ||= fetch(`data/${archivo}`, { cache: "no-cache" })
    .then((r) => (r.ok ? r.json() : null)).catch(() => null));

  const desgloseAlcalde = (p) => {
    const filas = [
      ["Bruto mensual", p.bruta], ["Remuneración adicional", p.adicional], ["Bonos e incentivos", p.bonos],
      ["Horas extra", p.horas_extra], ["Viáticos (aparte)", p.viaticos],
    ].map(filaDesglose).join("");
    return `<details class="desglose"><summary>ver detalle</summary><ul>${filas}
      ${/[a-záéíóúñ]{4}/i.test(p.asignaciones_txt || "") ? `<li class="txt">El bruto incluye: ${esc(p.asignaciones_txt)}</li>` : ""}</ul></details>`;
  };


  // ------------------------------------------------------------------ gobierno central y regional
  // Todas salen del personal de planta informado por cada organismo y comparten forma.

  function vistasGobierno() {
    const resumenMontos = (lista, plural) => {
      const ok = lista.filter((a) => a.bruta && !a.revisar);
      const max = ok.reduce((a, b) => (b.bruta > (a?.bruta || 0) ? b : a), null);
      const min = ok.reduce((a, b) => (b.bruta < (a?.bruta || Infinity) ? b : a), null);
      return [
        [`${plural} con datos`, lista.length, "Según lo informado este año"],
        ["Promedio bruto mensual", ok.length ? CLP.format(promedio(ok.map((a) => a.bruta))) : "—", "Incluye asignaciones del cargo"],
        ["Más alto", max ? CLP.format(max.bruta) : "—", max ? esc(max.nombre) : ""],
        ["Más bajo", min ? CLP.format(min.bruta) : "—", min ? esc(min.nombre) : ""],
      ];
    };
    const encabezado = (titulo, intro) => (j) => `
      <h2>${titulo}</h2>
      <p class="vista-intro">${intro}</p>
      <p class="actualizado">Datos revisados el <strong>${fecha(j.generado)}</strong> ·
      Fuente: ${enlace(j.fuente, "datos abiertos del Portal de Transparencia")}</p>`;
    const columnas = (segunda) => [
      { t: "Nombre", campo: "nombre", izq: true, fija: true, html: (p) => `<strong>${esc(p.nombre)}</strong><span class="sub">${esc(p.cargo)}</span>` },
      segunda,
      { t: "Bruto mensual", campo: "bruta", html: (p) => `${plata(p.bruta)}<span class="sub">${mes(p.periodo)}${p.grado ? ` · grado ${esc(p.grado)}` : ""}</span>${p.revisar ? `<span class="aviso" title="Monto muy por debajo del habitual para el cargo: probablemente un mes incompleto o un error en lo informado">posible pago parcial</span>` : ""}` },
      { t: "Líquido", campo: "liquida", html: liquidoHtml },
      { t: "Bonos y extras", campo: "extras", html: (p) => (p.extras ? plata(p.extras) : `<span class="sin-dato">—</span>`) },
      { t: "Total bruto del mes", campo: "total_bruto", html: (p) => `${plata(p.total_bruto ?? p.bruta)}${desgloseAlcalde(p)}` },
      { t: "Fuente", izq: true, clase: "enlaces", html: (p) => enlace(p.fuente, "Transparencia del organismo") },
    ];
    const colOrganismo = { t: "Organismo", campo: "organismo", izq: true, html: (p) => esc(p.organismo) };
    const colRegion = (sub) => ({ t: "Región", campo: "region", izq: true, html: (p) => `${esc(p.region)}${sub && sub(p) ? `<span class="sub">${esc(sub(p))}</span>` : ""}` });
    const notasComunes = `
      <li><strong>Remuneración bruta:</strong> total antes de impuestos y cotizaciones, con las asignaciones del cargo incluidas. El <strong>líquido</strong> es lo que efectivamente se recibe, según lo informa el organismo. En «ver detalle» se ven los bonos, horas extra y viáticos informados aparte.</li>
      <li>Los montos marcados como «posible pago parcial» están muy por debajo de lo habitual para el cargo. Suelen ser meses incompletos (por ejemplo, el mes en que la persona asumió) o errores en lo informado, y no se consideran en el promedio, el máximo ni el mínimo.</li>
      <li>Se muestra a quien ocupa el cargo como titular. Las subrogancias (cargos marcados «(S)» o «subrogante») no se incluyen.</li>
      <li>Cada fila muestra el mes más reciente que publicó el organismo, por eso los meses pueden diferir.</li>
      <li>Si una autoridad no aparece, es porque su organismo no la informó como personal de planta en los datos abiertos del Portal de Transparencia, o la informó con un nombre de cargo distinto. La fuente enlazada es la referencia oficial.</li>`;
    const base = (grupo, pestana, coleccion, singular, plural, corto = plural.toLowerCase()) => ({
      grupo, pestana,
      archivo: grupo === "gobierno" ? "gobierno.json" : "regionales.json",
      filas: (j) => j[coleccion] || [],
      corto: (j) => `${(j[coleccion] || []).length} ${(j[coleccion] || []).length === 1 ? singular : corto}`,
      cifra: (j) => `${(j[coleccion] || []).length} ${corto}`,
      orden: { campo: "bruta", asc: false },
      resumen: (j) => resumenMontos(j[coleccion] || [], plural),
    });

    return {
      presidente: {
        ...base("gobierno", "Presidente", "presidente", "Presidente", "Presidente"),
        posicion: -1,
        simple: true,  // una sola persona: sin filtros ni conteo
        corto: (j) => ((j.presidente || []).length ? "Presidente" : ""),
        buscarEn: (p) => p.nombre,
        filtros: () => [],
        encabezado: encabezado("Presidente de la República", "Remuneración mensual del Presidente de la República, según lo que publica la Presidencia en la sección «Autoridades de elección popular» de su Transparencia Activa."),
        resumen: (j) => {
          const p = (j.presidente || [])[0];
          if (!p) return [["Sin datos", "—", "La Presidencia no publicó este dato en los últimos meses"]];
          return [
            ["Remuneración bruta", CLP.format(p.bruta), mes(p.periodo)],
            ["Remuneración líquida", p.liquida == null ? falta("no informado por el organismo", FALTA_LIQUIDO) : CLP.format(p.liquida), "Lo que efectivamente recibe"],
            ["Periodo", diaMesAnio(p.inicio) && diaMesAnio(p.termino) ? `${diaMesAnio(p.inicio).anio}–${diaMesAnio(p.termino).anio}` : "—",
              diaMesAnio(p.inicio) ? `Desde el ${diaMesAnio(p.inicio).texto}` : ""],
            ["Designación", esc(p.designacion || "—"), esc(p.nombre)],
          ];
        },
        columnas: [
          { t: "Nombre", campo: "nombre", izq: true, fija: true, html: (p) => `<strong>${esc(p.nombre)}</strong><span class="sub">${esc(p.cargo)}</span>` },
          { t: "Periodo", izq: true, html: (p) => diaMesAnio(p.inicio) ? `${diaMesAnio(p.inicio).texto} al ${diaMesAnio(p.termino)?.texto || "—"}` : `<span class="sin-dato">—</span>` },
          { t: "Bruto mensual", campo: "bruta", html: (p) => `${plata(p.bruta)}<span class="sub">${mes(p.periodo)}</span>` },
          { t: "Líquido", campo: "liquida", html: liquidoHtml },
          { t: "Viáticos", html: (p) => (p.viaticos ? plata(p.viaticos) : `<span class="sin-dato">—</span>`) },
          { t: "Fuente", izq: true, clase: "enlaces", html: (p) => enlace(p.fuente, "Transparencia de la Presidencia") },
        ],
        notas: `
          <li><strong>Remuneración bruta:</strong> total antes de impuestos y cotizaciones. El <strong>líquido</strong> es lo que efectivamente se recibe. Ambos montos son los que informa la Presidencia de la República.</li>
          <li><strong>Cómo se fija:</strong> la Presidencia indica que esta remuneración se rige por el artículo 38 bis de la Constitución, que encarga a una comisión independiente fijar las remuneraciones de las principales autoridades del Estado (entre ellas ministros, subsecretarios y parlamentarios).</li>
          <li><strong>Viáticos:</strong> si la Presidencia no informa viáticos del mes, se muestra «—».</li>
          <li>Se muestra el mes más reciente que publicó la Presidencia.</li>`,
      },
      ministros: {
        ...base("gobierno", "Ministros", "ministros", "ministro", "Ministros"),
        buscarEn: (p) => `${p.nombre} ${p.organismo}`,
        filtros: () => [],
        encabezado: encabezado("Ministros y ministras", "Remuneración mensual de quienes encabezan cada ministerio, según lo que informa el propio ministerio por Ley de Transparencia."),
        columnas: columnas({ ...colOrganismo, t: "Informado por" }),
        notas: notasComunes,
      },
      subsecretarios: {
        ...base("gobierno", "Subsecretarios", "subsecretarios", "subsecretario", "Subsecretarios"),
        buscarEn: (p) => `${p.nombre} ${p.organismo}`,
        filtros: () => [],
        encabezado: encabezado("Subsecretarios y subsecretarias", "Remuneración mensual de quienes dirigen cada subsecretaría, la segunda autoridad de cada ministerio."),
        columnas: columnas({ ...colOrganismo, t: "Subsecretaría" }),
        notas: notasComunes,
      },
      gobernadores: {
        ...base("regionales", "Gobernadores", "gobernadores", "gobernador", "Gobernadores"),
        orden: { campo: "region", asc: true },
        buscarEn: (p) => `${p.nombre} ${p.region}`,
        filtros: () => [{ id: "region", etiqueta: "Región", valor: (p) => p.region }],
        encabezado: encabezado("Gobernadores regionales", "Remuneración mensual de los gobernadores regionales, electos por votación popular, según lo informa cada gobierno regional. Si falta una región, es porque su gobierno regional no la informó."),
        columnas: columnas(colRegion()),
        notas: notasComunes,
      },
      delegados: {
        ...base("regionales", "Delegados presidenciales", "delegados", "delegado presidencial", "Delegados", "delegados presidenciales"),
        orden: { campo: "region", asc: true },
        buscarEn: (p) => `${p.nombre} ${p.region} ${p.cargo}`,
        filtros: () => [
          { id: "region", etiqueta: "Región", valor: (p) => p.region },
          { id: "tipo", etiqueta: "Tipo", valor: (p) => p.tipo, opciones: ["Regional", "Provincial"] },
        ],
        encabezado: encabezado("Delegados presidenciales", "Los delegados presidenciales representan al Presidente de la República en cada región y provincia. Son designados, no electos. Por ahora solo unas pocas delegaciones publican su remuneración en los datos abiertos del Portal de Transparencia."),
        columnas: columnas(colRegion((p) => p.tipo && `Delegación ${p.tipo.toLowerCase()}`)),
        notas: notasComunes,
      },
      seremis: {
        ...base("regionales", "SEREMIs", "seremis", "SEREMI", "SEREMIs", "SEREMIs"),
        orden: { campo: "region", asc: true },
        buscarEn: (p) => `${p.nombre} ${p.region} ${p.organismo} ${p.cargo}`,
        filtros: () => [
          { id: "region", etiqueta: "Región", valor: (p) => p.region },
          { id: "organismo", etiqueta: "Organismo", valor: (p) => p.organismo },
        ],
        encabezado: encabezado("Secretarios regionales ministeriales (SEREMIs)", "Cada ministerio tiene un secretario regional ministerial en cada región. Los informa la subsecretaría de la que dependen; por ahora solo algunas publican a sus SEREMIs en los datos abiertos, así que faltan los de varios ministerios."),
        columnas: columnas(colRegion((p) => p.organismo)),
        notas: notasComunes,
      },
    };
  }

  // ------------------------------------------------------------------ vistas

  const VISTAS = {
    parlamentarios: {
      archivo: "parlamentarios.json",
      cifra: (j) => `${j.parlamentarios.length} parlamentarios`,
      filas: (j) => j.parlamentarios,
      orden: { campo: "apellidos", asc: true },
      buscarEn: (p) => `${p.nombre} ${p.partido}`,
      filtros: (j) => [
        { id: "camara", etiqueta: "Cámara", valor: (p) => p.camara, opciones: ["Senado", "Cámara de Diputadas y Diputados"] },
        { id: "partido", etiqueta: "Partido", valor: (p) => p.partido },
      ],
      encabezado: (j) => `
        <h2>Parlamentarios</h2>
        <p class="vista-intro">La <strong>dieta</strong> (el sueldo) es la misma para diputados y senadores: la Constitución la iguala a la de un ministro de Estado.
        Lo que sí cambia, y mucho, son las <strong>asignaciones parlamentarias</strong>: el dinero mensual que cada uno administra para personal, asesorías y gastos de oficina.</p>
        <p class="actualizado">Lista revisada el <strong>${fecha(j.generado)}</strong> ·
        Dieta vigente desde el ${fecha(j.dieta.vigente_desde)} (${enlace(j.dieta.fuente, "fuente")}) ·
        Asignaciones ${esc(j.asignaciones.vigencia)} (${enlace(j.asignaciones.fuente, "fuente")})</p>`,
      resumen: (j) => {
        const a = j.asignaciones, n = j.parlamentarios.length;
        const dip = j.parlamentarios.filter((p) => p.id[0] === "D").length;
        return [
          ["Dieta bruta mensual", CLP.format(j.dieta.monto), "Igual para diputados y senadores"],
          ["Dieta líquida aprox.", CLP.format(j.dieta.liquida_estimada), "Tras AFP, salud e impuesto"],
          ["Asignaciones de un senador", CLP.format(a.Senado.total), "Al mes, además de la dieta"],
          ["Asignaciones de un diputado", CLP.format(a["Cámara de Diputadas y Diputados"].total), `Al mes · ${dip} diputados y ${n - dip} senadores`],
        ];
      },
      extra: (j) => {
        const lado = (titulo, clase, a) => `
          <div class="comparar-col ${clase}">
            <h3>${titulo}</h3>
            <ul>
              ${filaDesglose(["Dieta bruta", j.dieta.monto])}
              ${filaDesglose(["Dieta líquida aprox.", j.dieta.liquida_estimada])}
              <li class="sep"><span>Asignaciones</span></li>
              ${Object.entries(a.detalle).map(filaDesglose).join("")}
              <li class="total"><span>Total asignaciones</span><strong>${CLP.format(a.total)}</strong></li>
              <li class="total"><span>Dieta + asignaciones</span><strong>${CLP.format(j.dieta.monto + a.total)}</strong></li>
            </ul>
            <p class="nota-chica">${esc(a.nota || "")}</p>
          </div>`;
        return `<section class="comparar" aria-label="Diputado y senador comparados">
          <h3 class="comparar-titulo">¿En qué se diferencia un senador de un diputado?</h3>
          <div class="comparar-grid">
            ${lado("Senador o senadora", "senado", j.asignaciones.Senado)}
            ${lado("Diputado o diputada", "camara", j.asignaciones["Cámara de Diputadas y Diputados"])}
          </div></section>`;
      },
      columnas: [
        { t: "Nombre", campo: "apellidos", izq: true, fija: true, html: (p) => `<strong>${esc(p.nombre)}</strong>${p.territorio ? `<span class="sub">${esc(p.territorio)}</span>` : ""}` },
        { t: "Cámara", campo: "camara", izq: true, html: (p) => p.id[0] === "S" ? `<span class="chip senado">Senado</span>` : `<span class="chip camara">Cámara</span>` },
        { t: "Partido", campo: "partido", izq: true, html: (p) => esc(p.partido || "—") },
        { t: "Dieta líquida aprox.", campo: "dieta_liquida", html: (p) => `${plata(p.dieta_liquida)}<span class="sub">bruta ${plata(p.dieta_bruta)}</span>` },
        { t: "Asignaciones al mes", campo: "asignaciones", html: (p) => {
          const a = (VISTAS.parlamentarios._j.asignaciones[p.camara] || {}).detalle || {};
          return `${plata(p.asignaciones)}<span class="sub">${Object.entries(a).map(([k, v]) => `${k.split(" ")[0]} ${millones(v)}`).join(" · ")}</span>`;
        } },
        { t: "Dieta + asignaciones", campo: "total_mensual", html: (p) => `<strong>${plata(p.total_mensual)}</strong>` },
        { t: "Gasto real (fuente oficial)", izq: true, clase: "enlaces", html: (p) => Object.entries(p.enlaces || {}).map(([t, u]) => enlace(u, t)).join("") },
      ],
      notas: `
        <li><strong>Dieta parlamentaria:</strong> por el artículo 62 de la Constitución es la misma para diputados y senadores. El monto bruto es el que publica el Senado en su página de transparencia.</li>
        <li><strong>Dieta líquida aproximada:</strong> se calcula restando a la dieta bruta la cotización de AFP (10% más comisión promedio) y de salud (7%), ambas hasta el tope imponible de 90 UF, y el impuesto único de segunda categoría de diciembre de 2026. El líquido real de cada parlamentario varía según su AFP, su plan de salud, ahorro voluntario y descuentos por inasistencias; el Senado y la Cámara lo publican en la ficha oficial.</li>
        <li><strong>Asignaciones:</strong> son los montos mensuales máximos que fija el Consejo Resolutivo de Asignaciones Parlamentarias para 2026. No son sueldo: financian personal de apoyo, asesorías externas y gastos operacionales (oficina, traslados, combustible, difusión), deben rendirse y no ingresan al patrimonio del parlamentario. El gasto real de cada mes puede ser menor y se revisa en la ficha oficial enlazada.</li>
        <li><strong>Gastos operacionales:</strong> en diputados se muestra el monto fijo; según el distrito se suman entre $365.202 y $1.339.073. En senadores se muestra el monto base, que varía según la región y circunscripción.</li>
        <li>La lista de diputados y su partido se actualizan cada mes desde los datos abiertos de la Cámara (opendata.camara.cl). La lista de senadores se revisa a mano desde senado.cl.</li>`,
    },

    alcaldes: {
      grupo: "municipales",
      pestana: "Alcaldes",
      archivo: "alcaldes.json",
      cifra: (j) => `${j.alcaldes.length} comunas con datos`,
      corto: (j) => `${j.alcaldes.length} alcaldes`,
      filas: (j) => j.alcaldes,
      orden: { campo: "bruta", asc: false },
      buscarEn: (p) => `${p.comuna} ${p.nombre} ${p.partido || ""}`,
      filtros: () => [
        { id: "region", etiqueta: "Región", valor: (p) => p.region },
        { id: "comuna", etiqueta: "Comuna", valor: (p) => p.comuna, depende: "region" },
        { id: "partido", etiqueta: "Partido", valor: (p) => p.partido || "Sin dato" },
      ],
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
        { t: "Comuna", campo: "comuna", izq: true, fija: true, html: (p) => `<strong>${esc(p.comuna)}</strong><span class="sub">${esc(p.region)}</span>` },
        { t: "Alcalde o alcaldesa", campo: "nombre", izq: true, html: (p) => `${esc(p.nombre)}<span class="sub">${esc(p.cargo)}${p.grado ? ` · grado ${esc(p.grado)}` : ""}</span>` },
        { t: "Partido", campo: "partido", izq: true, html: partidoHtml },
        { t: "Bruto mensual", campo: "bruta", html: (p) => `${plata(p.bruta)}<span class="sub">${mes(p.periodo)} · incluye asignaciones</span>${p.revisar ? `<span class="aviso" title="Monto bajo el mínimo legal de un alcalde: probablemente un pago parcial o un error en lo informado por el municipio">posible pago parcial</span>` : ""}` },
        { t: "Líquido", campo: "liquida", html: liquidoHtml },
        { t: "Bonos y extras", campo: "extras", html: (p) => (p.extras ? plata(p.extras) : `<span class="sin-dato">—</span>`) },
        { t: "Total bruto del mes", campo: "total_bruto", html: (p) => `${plata(p.total_bruto ?? p.bruta)}${desgloseAlcalde(p)}` },
        { t: "Fuente", izq: true, clase: "enlaces", html: (p) => enlace(p.fuente, "Transparencia del municipio") },
      ],
      notas: `
        <li><strong>Remuneración bruta:</strong> es el total antes de impuestos y cotizaciones, e incluye las asignaciones del cargo (municipal, de alcalde, profesional, etc.). El <strong>líquido</strong> es lo que efectivamente se recibe, según lo informa el municipio.</li>
        <li><strong>Bonos y extras:</strong> suma lo que el municipio informa aparte del bruto: remuneración adicional, bonos e incentivos y horas extra. El <strong>total bruto del mes</strong> es el bruto más esos montos; en «ver detalle» se ve cada parte y las asignaciones incluidas. Los bonos de desempeño suelen pagarse cada tres meses o una vez al año, por eso aparecen solo en el mes en que se pagan. Los viáticos se muestran aparte porque son reembolsos de gastos de viaje. Un «—» significa que el municipio no informó montos aparte ese mes.</li>
        <li><strong>Partido:</strong> es el partido con que fue electo en las elecciones municipales de 2024, según los resultados del Servel, con el pacto debajo. «Independiente» indica que no milita en un partido, aunque haya ido en un pacto. Si dice «no identificado en el Servel», quien ocupa el cargo no coincide con la persona electa (por ejemplo, una alcaldía subrogante).</li>
        <li>Cada fila muestra el mes más reciente que publicó esa municipalidad. Algunas publican con atraso, por eso los meses pueden diferir.</li>
        <li>Los montos marcados como «posible pago parcial» están bajo el mínimo legal de un alcalde. Suelen ser pagos de una parte del mes o errores en lo que informó el municipio, y no se consideran en el promedio, el máximo ni el mínimo.</li>
        <li>Si una comuna no aparece, es porque su municipalidad no informó la remuneración del alcalde en los datos abiertos del Portal de Transparencia.</li>
        <li>Los datos vienen de lo que cada municipalidad publica por Ley de Transparencia y se actualizan cada mes. Si ves un error, la fuente enlazada es la referencia oficial.</li>`,
    },

    concejales: {
      grupo: "municipales",
      pestana: "Concejales",
      archivo: "concejales.json",
      cifra: (j) => `${j.concejales.length} concejales en ${j.comunas} comunas`,
      corto: (j) => `${j.concejales.length} concejales`,
      filas: (j) => j.concejales,
      orden: { campo: "comuna", asc: true },
      buscarEn: (p) => `${p.comuna} ${p.nombre} ${p.partido || ""}`,
      filtros: () => [
        { id: "region", etiqueta: "Región", valor: (p) => p.region },
        { id: "comuna", etiqueta: "Comuna", valor: (p) => p.comuna, depende: "region" },
        { id: "partido", etiqueta: "Partido", valor: (p) => p.partido || "Sin dato" },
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
        { t: "Nombre", campo: "nombre", izq: true, fija: true, html: (p) => `<strong>${esc(p.nombre)}</strong><span class="sub">${esc(p.cargo)}</span>` },
        { t: "Comuna", campo: "comuna", izq: true, html: (p) => `${esc(p.comuna)}<span class="sub">${esc(p.region)}</span>` },
        { t: "Partido", campo: "partido", izq: true, html: partidoHtml },
        { t: "Dieta bruta", campo: "bruta", html: (p) => p.revisar
          ? `<span class="sin-dato">${plata(p.bruta)}</span><span class="aviso" title="El municipio informó un monto que no corresponde a una dieta real">monto mal informado</span>`
          : `${plata(p.bruta)}<span class="sub">${mes(p.periodo)}</span>` },
        { t: "Líquido", campo: "liquida", html: (p) => p.revisar ? `<span class="sin-dato">—</span>` : liquidoHtml(p) },
        { t: "Viáticos", campo: "viaticos", html: (p) => (p.viaticos ? plata(p.viaticos) : `<span class="sin-dato">—</span>`) },
        { t: "Fuente", izq: true, clase: "enlaces", html: (p) => enlace(p.fuente, "Transparencia del municipio") },
      ],
      notas: `
        <li><strong>Partido:</strong> partido con que fue electo en 2024 según los resultados del Servel, con el pacto debajo. «Independiente» indica que no milita en un partido. Si dice «no identificado en el Servel», suele tratarse de un concejal que reemplazó a otro durante el periodo.</li>
        <li><strong>Líquido:</strong> lo que efectivamente recibe, según lo informa el municipio. Los <strong>viáticos</strong> son reembolsos por viajes en comisión de servicio y se informan aparte de la dieta.</li>
        <li>Algunos municipios informaron montos imposibles (por ejemplo, $16). Se muestran como «monto mal informado» y no se consideran en el promedio, el máximo ni el mínimo; la fuente enlazada es la referencia oficial.</li>
        <li><strong>Dieta:</strong> según el artículo 88 de la Ley 18.695, los concejales reciben una dieta mensual de entre 7,8 y 15,6 UTM, que fija cada concejo. Además, en enero reciben 7,8 UTM adicionales si asistieron al menos al 75% de las sesiones del año anterior.</li>
        <li>Por eso la dieta varía entre comunas y, en algunos casos, de un mes a otro. Cada fila muestra el mes más reciente que publicó la municipalidad.</li>
        <li>Si una comuna o un concejal no aparece, es porque la municipalidad no lo informó en los datos abiertos del Portal de Transparencia.</li>`,
    },

    consejeros: {
      grupo: "regionales",
      pestana: "Consejeros regionales",
      posicion: 9,
      archivo: "consejeros.json",
      cifra: (j) => `${j.consejeros.length} consejeros con datos`,
      corto: (j) => `${j.consejeros.length} consejeros`,
      filas: (j) => j.consejeros,
      orden: { campo: "region", asc: true },
      buscarEn: (p) => `${p.nombre} ${p.region}`,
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
        { t: "Nombre", campo: "nombre", izq: true, fija: true, html: (p) => `<strong>${esc(p.nombre)}</strong><span class="sub">${esc(p.cargo)}</span>` },
        { t: "Región", campo: "region", izq: true, html: (p) => esc(p.region) },
        { t: "Dieta bruta", campo: "bruta", html: (p) => `${plata(p.bruta)}<span class="sub">${mes(p.periodo)}</span>` },
        { t: "Líquido", campo: "liquida", html: liquidoHtml },
        { t: "Fuente", izq: true, clase: "enlaces", html: (p) => enlace(p.fuente, "Transparencia del gobierno regional") },
      ],
      notas: `
        <li><strong>Dieta:</strong> según el artículo 39 de la Ley 19.175, corresponde a 20 UTM mensuales por asistir a las sesiones del consejo, más 4 UTM por cada sesión de comisión, con un máximo de 12 UTM al mes. El presidente del consejo recibe un 20% más.</li>
        <li>Por eso la dieta cambia de un mes a otro según la asistencia. Cada fila muestra el mes más reciente que publicó el gobierno regional.</li>
        <li>Si falta algún consejero, es porque su gobierno regional no lo informó en los datos abiertos del Portal de Transparencia.</li>`,
    },
    ...vistasGobierno(),
  };

  // ------------------------------------------------------------------ cifras del selector

  // alcaldes y concejales comparten una sola opción («municipales»)
  const enGrupo = (g) => Object.entries(VISTAS).filter(([, v]) => v.grupo === g)
    .sort(([, a], [, b]) => (a.posicion || 0) - (b.posicion || 0));
  Object.entries(VISTAS).filter(([, v]) => !v.grupo).forEach(([clave, v]) => cargar(v.archivo).then((j) => {
    $(`cifra-${clave}`).textContent = j ? v.cifra(j) : "Datos en preparación";
  }));
  [...new Set(Object.values(VISTAS).map((v) => v.grupo).filter(Boolean))].forEach((g) => {
    const vistas = enGrupo(g).map(([, v]) => v);
    Promise.all(vistas.map((v) => cargar(v.archivo))).then((js) => {
      $(`cifra-${g}`).textContent = js.map((j, i) => j && (vistas[i].filas(j) || []).length && vistas[i].corto(j))
        .filter(Boolean).join(" · ") || "Datos en preparación";
    });
  });

  // filtros que se conservan al cambiar entre alcaldes y concejales
  const memoria = { grupo: null, valores: {} };

  // ------------------------------------------------------------------ navegación

  window.addEventListener("hashchange", () => {
    mostrar();
    if (window.innerWidth < 760) $("vista").scrollIntoView({ behavior: "smooth", block: "start" });
  });
  mostrar();

  function mostrar() {
    const clave = location.hash.slice(1);
    document.querySelectorAll(".opcion").forEach((a) => {
      const activa = a.dataset.vista.split(" ").includes(clave);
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
    v._j = j;

    const pestanas = v.grupo ? `
      <div class="subopciones" role="tablist" aria-label="Qué autoridad municipal ver">
        ${enGrupo(v.grupo).map(([clave, h]) => `<a class="subopcion ${h === v ? "activa" : ""}" href="#${clave}" role="tab" aria-selected="${h === v}">${h.pestana}</a>`).join("")}
      </div>` : "";

    $("vista").innerHTML = `${pestanas}
      <div class="vista-encabezado">${v.encabezado(j)}</div>
      <div class="resumen">${v.resumen(j).map(tarjeta).join("")}</div>
      ${v.extra ? v.extra(j) : ""}
      <div class="filtros" ${v.simple ? "hidden" : ""}>
        <label class="buscar"><span>Buscar</span><input id="f-buscar" type="search" placeholder="Escribe un nombre${v.grupo === "municipales" ? ", comuna o partido" : v.grupo ? ", región u organismo" : " o partido"}" autocomplete="off"></label>
        ${filtros.map((f) => `<label><span>${f.etiqueta}</span><select id="f-${f.id}"><option value="">Todas</option>${f.opciones.map((o) => `<option>${esc(o)}</option>`).join("")}</select></label>`).join("")}
        <label><span>Ordenar por</span><select id="f-orden">${v.columnas.map((c, i) => c.campo
          ? `<option value="${i}" ${c.campo === orden.campo ? "selected" : ""}>${esc(c.t)}</option>` : "").join("")}</select></label>
      </div>
      <p class="conteo" id="conteo" ${v.simple ? "hidden" : ""}></p>
      <div class="tabla-contenedor"><table>
        <thead><tr>${v.columnas.map((c, i) => `<th data-i="${i}" class="${c.izq ? "izq" : ""} ${c.fija ? "fija" : ""} ${c.movil === false ? "ocultar-movil" : ""} ${c.campo ? "ordenable" : ""}">${c.t}</th>`).join("")}</tr></thead>
        <tbody id="cuerpo"></tbody>
      </table></div>
      <section class="notas"><h3>Cómo leer estos datos</h3><ul>${v.notas}${NOTA_FALTANTES}</ul></section>`;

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
      const sinLiquido = v.columnas.some((c) => c.campo === "liquida") ? lista.filter((p) => p.liquida == null && !(p.revisar && v === VISTAS.concejales)).length : 0;
      $("conteo").textContent = `${lista.length} de ${filas.length} resultados`
        + (sinLiquido ? ` · ${sinLiquido} sin monto líquido informado por su organismo` : "");
      document.querySelectorAll("#vista th").forEach((th) => {
        const c = v.columnas[th.dataset.i];
        th.classList.toggle("activo", c.campo === orden.campo);
        th.classList.toggle("asc", c.campo === orden.campo && orden.asc);
      });
      $("cuerpo").innerHTML = lista.map((p) => `<tr>${v.columnas.map((c) =>
        `<td data-t="${esc(c.t)}" class="${c.izq ? "izq" : "num"} ${c.fija ? "fija" : ""} ${c.movil === false ? "ocultar-movil" : ""} ${c.clase || ""}"><div class="v">${c.html(p)}</div></td>`).join("")}</tr>`).join("")
        || `<tr><td colspan="${v.columnas.length}" class="izq sin-dato">No hay resultados con esos filtros.</td></tr>`;
    };

    // un filtro dependiente (comuna) solo ofrece opciones del filtro padre (región)
    const actualizarDependientes = (f) => filtros.filter((h) => h.depende === f.id).forEach((h) => {
      const padre = $(`f-${f.id}`).value;
      const ops = [...new Set(filas.filter((p) => !padre || f.valor(p) === padre).map(h.valor))].sort((a, b) => a.localeCompare(b, "es"));
      $(`f-${h.id}`).innerHTML = `<option value="">Todas</option>` + ops.map((o) => `<option>${esc(o)}</option>`).join("");
    });
    const recordar = () => {
      if (!v.grupo) return;
      memoria.grupo = v.grupo;
      memoria.valores.buscar = $("f-buscar").value;
      filtros.forEach((f) => { memoria.valores[f.id] = $(`f-${f.id}`).value; });
    };

    // al pasar de alcaldes a concejales (o al revés) se mantiene lo que se había elegido
    if (v.grupo && memoria.grupo === v.grupo) {
      $("f-buscar").value = memoria.valores.buscar || "";
      filtros.forEach((f) => {
        const el = $(`f-${f.id}`), val = memoria.valores[f.id];
        if (val && ![...el.options].some((o) => o.value === val)) {
          // sin datos para esa opción en esta pestaña: se mantiene y la tabla lo dice
          el.insertAdjacentHTML("beforeend", `<option>${esc(val)}</option>`);
        }
        if (val) el.value = val;
        actualizarDependientes(f);
      });
    }

    $("f-buscar").addEventListener("input", () => { recordar(); pintarFilas(); });
    filtros.forEach((f) => $(`f-${f.id}`).addEventListener("input", () => {
      actualizarDependientes(f);
      recordar();
      pintarFilas();
    }));
    const numerico = (campo) => filas.some((p) => typeof p[campo] === "number");
    document.querySelectorAll("#vista th.ordenable").forEach((th) => th.addEventListener("click", () => {
      const c = v.columnas[th.dataset.i];
      orden = orden.campo === c.campo ? { campo: c.campo, asc: !orden.asc } : { campo: c.campo, asc: !numerico(c.campo) };
      $("f-orden").value = th.dataset.i;
      pintarFilas();
    }));
    $("f-orden").addEventListener("input", () => {
      const c = v.columnas[$("f-orden").value];
      orden = { campo: c.campo, asc: !numerico(c.campo) };  // montos: de mayor a menor
      pintarFilas();
    });
    pintarFilas();
  }
})();
