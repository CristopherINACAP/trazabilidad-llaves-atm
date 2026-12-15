// Interacciones mínimas del panel (JavaScript vanilla, sin dependencias).
(function () {
  "use strict";
  var reducir = window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches;

  // Contadores animados en los indicadores: <span data-contar="12">12</span>
  document.querySelectorAll("[data-contar]").forEach(function (el) {
    var fin = parseInt(el.getAttribute("data-contar"), 10) || 0;
    if (reducir || fin === 0) { el.textContent = fin; return; }
    var inicio = performance.now(), duracion = 900;
    function paso(t) {
      var p = Math.min((t - inicio) / duracion, 1);
      el.textContent = Math.round(fin * (1 - Math.pow(1 - p, 3)));
      if (p < 1) requestAnimationFrame(paso);
    }
    el.textContent = "0";
    requestAnimationFrame(paso);
  });

  // Los avisos de éxito/información se cierran solos.
  document.querySelectorAll(".avisos .alert-success, .avisos .alert-info").forEach(function (el) {
    setTimeout(function () {
      if (window.bootstrap) bootstrap.Alert.getOrCreateInstance(el).close();
    }, 5000);
  });

  // Botones con estado "procesando" para evitar doble envío.
  document.querySelectorAll("form").forEach(function (form) {
    form.addEventListener("submit", function () {
      var btn = form.querySelector("button[type=submit]:not([data-sin-carga])");
      if (!btn || btn.disabled) return;
      setTimeout(function () {
        btn.disabled = true;
        btn.insertAdjacentHTML("afterbegin", '<span class="spinner-border me-2" role="status" aria-hidden="true"></span>');
      }, 0);
    });
  });

  // Menú lateral en pantallas pequeñas.
  var lateral = document.querySelector(".lateral"), velo = document.querySelector(".velo");
  document.querySelectorAll("[data-menu]").forEach(function (b) {
    b.addEventListener("click", function () {
      lateral.classList.toggle("abierto");
      velo.classList.toggle("visible");
    });
  });
  if (velo) velo.addEventListener("click", function () { lateral.classList.remove("abierto"); velo.classList.remove("visible"); });

  // Tooltips de Bootstrap.
  if (window.bootstrap) {
    document.querySelectorAll('[data-bs-toggle="tooltip"]').forEach(function (el) { new bootstrap.Tooltip(el); });
  }

  // Mostrar/ocultar contraseña en el login.
  document.querySelectorAll("[data-ver-clave]").forEach(function (b) {
    b.addEventListener("click", function () {
      var input = document.getElementById(b.getAttribute("data-ver-clave"));
      var visible = input.type === "text";
      input.type = visible ? "password" : "text";
      b.querySelector("i").className = visible ? "bi bi-eye" : "bi bi-eye-slash";
    });
  });
})();

// Reloj de la barra superior (hora local del navegador).
(function () {
  var el = document.querySelector("[data-reloj]");
  if (!el) return;
  function tic() {
    var d = new Date();
    el.textContent = String(d.getHours()).padStart(2, "0") + ":" + String(d.getMinutes()).padStart(2, "0");
  }
  tic();
  setInterval(tic, 15000);
})();

// Actualización automática de las páginas de seguimiento (Dashboard, Traspasos, Custodia, Movimientos,
// Devoluciones). Cada página define los segundos en <body data-autoactualizar="30">.
// No recarga si el usuario está escribiendo, tiene un menú o diálogo abierto o seleccionó texto;
// conserva la posición de la página y se puede pausar desde el indicador de la barra superior.
(function () {
  var segundos = parseInt(document.body.getAttribute("data-autoactualizar"), 10);
  if (!segundos) return;
  var clavePausa = "autoact:pausa:" + location.pathname;
  var claveScroll = "autoact:scroll:" + location.pathname + location.search;

  function leer(clave) { try { return sessionStorage.getItem(clave); } catch (e) { return null; } }
  function guardar(clave, valor) { try { if (valor === null) sessionStorage.removeItem(clave); else sessionStorage.setItem(clave, valor); } catch (e) {} }

  // Volver a la misma posición tras una recarga automática.
  var y = leer(claveScroll);
  if (y !== null) { guardar(claveScroll, null); window.scrollTo(0, parseInt(y, 10) || 0); }

  var pausado = leer(clavePausa) === "1";
  var restante = segundos;
  var hora = new Date();
  function hhmm(d) { return String(d.getHours()).padStart(2, "0") + ":" + String(d.getMinutes()).padStart(2, "0"); }

  // Indicador en la barra superior: "Actualizado 21:45" + botón pausar/reanudar.
  var barra = document.querySelector(".superior .dropdown") || document.querySelector(".superior");
  var caja = document.createElement("div");
  caja.className = "auto-act d-none d-md-flex";
  caja.innerHTML = '<span class="auto-act-texto" aria-live="polite"></span>' +
    '<button type="button" class="btn btn-sm auto-act-btn" data-sin-carga></button>';
  if (barra && barra.parentNode) barra.parentNode.insertBefore(caja, barra);
  var texto = caja.querySelector(".auto-act-texto"), boton = caja.querySelector("button");

  function pintar() {
    caja.classList.toggle("pausado", pausado);
    texto.innerHTML = pausado
      ? '<i class="bi bi-pause-circle me-1"></i>Actualización en pausa'
      : '<i class="bi bi-arrow-repeat me-1"></i>Actualizado ' + hhmm(hora) + ' · se renueva en ' + restante + ' s';
    boton.innerHTML = pausado ? '<i class="bi bi-play-fill"></i>' : '<i class="bi bi-pause-fill"></i>';
    boton.title = pausado ? "Reanudar la actualización automática" : "Pausar la actualización automática";
    boton.setAttribute("aria-label", boton.title);
  }
  boton.addEventListener("click", function () {
    pausado = !pausado;
    guardar(clavePausa, pausado ? "1" : null);
    restante = segundos;
    pintar();
  });

  function ocupado() {
    var a = document.activeElement;
    if (a && a !== boton && /^(INPUT|TEXTAREA|SELECT)$/.test(a.tagName)) return true;
    if (document.querySelector(".dropdown-menu.show, .modal.show, .tooltip.show")) return true;
    var sel = window.getSelection && window.getSelection();
    return !!(sel && String(sel).trim());
  }

  function recargar() {
    guardar(claveScroll, String(window.scrollY || 0));
    location.reload();
  }

  setInterval(function () {
    if (pausado || document.hidden) { pintar(); return; }
    restante -= 1;
    if (restante <= 0) {
      if (ocupado()) { restante = 5; pintar(); return; }   // reintenta en 5 s
      recargar();
      return;
    }
    pintar();
  }, 1000);

  // Al volver a la pestaña después de un rato, se actualiza de inmediato.
  var ocultaDesde = null;
  document.addEventListener("visibilitychange", function () {
    if (document.hidden) { ocultaDesde = Date.now(); return; }
    if (!pausado && ocultaDesde && Date.now() - ocultaDesde > segundos * 1000) recargar();
  });

  pintar();
})();
