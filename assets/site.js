/* Лапы на диване — общий скрипт интерфейса */
(function () {
  "use strict";

  /* год в футере */
  var y = document.getElementById("year");
  if (y) y.textContent = new Date().getFullYear();

  /* тень шапки при скролле + мобильная кнопка */
  var header = document.querySelector(".site-header");
  var mob = document.getElementById("mob-cta");
  function onScroll() {
    if (header) header.classList.toggle("is-stuck", window.scrollY > 6);
    if (mob) mob.classList.toggle("show", window.scrollY > 560);
  }
  document.addEventListener("scroll", onScroll, { passive: true });
  onScroll();

  /* вкладки */
  var tabs = [].slice.call(document.querySelectorAll('[role="tab"]'));
  if (tabs.length) {
    var panels = tabs.map(function (t) {
      return document.getElementById(t.getAttribute("aria-controls"));
    });
    var select = function (i, focus) {
      tabs.forEach(function (t, k) {
        var on = k === i;
        t.setAttribute("aria-selected", on ? "true" : "false");
        t.setAttribute("tabindex", on ? "0" : "-1");
        if (panels[k]) {
          panels[k].classList.toggle("is-active", on);
          panels[k].hidden = !on;
        }
      });
      if (focus) tabs[i].focus();
    };
    tabs.forEach(function (t, i) {
      t.addEventListener("click", function () { select(i); });
      t.addEventListener("keydown", function (e) {
        var next = null;
        if (e.key === "ArrowRight") next = (i + 1) % tabs.length;
        if (e.key === "ArrowLeft") next = (i - 1 + tabs.length) % tabs.length;
        if (e.key === "Home") next = 0;
        if (e.key === "End") next = tabs.length - 1;
        if (next !== null) { e.preventDefault(); select(next, true); }
      });
    });
    select(0);
  }

  /* переключатель групп */
  var days = { a: "Понедельник · среда · пятница", b: "Вторник · четверг · суббота" };
  var gdays = document.getElementById("gdays");
  var gbtns = [].slice.call(document.querySelectorAll(".gbtn"));
  gbtns.forEach(function (b) {
    b.addEventListener("click", function () {
      gbtns.forEach(function (x) { x.setAttribute("aria-pressed", "false"); });
      b.setAttribute("aria-pressed", "true");
      if (gdays) gdays.textContent = days[b.dataset.group] || "";
    });
  });

  /* аккордеон FAQ: открыт всегда один */
  var faq = document.querySelector(".faq");
  if (faq) {
    faq.addEventListener("toggle", function (e) {
      var d = e.target;
      if (d.open) {
        [].slice.call(faq.querySelectorAll("details")).forEach(function (o) {
          if (o !== d) o.open = false;
        });
      }
    }, true);
  }

  /* появление блоков */
  if ("IntersectionObserver" in window && !window.matchMedia("(prefers-reduced-motion: reduce)").matches) {
    var io = new IntersectionObserver(function (entries) {
      entries.forEach(function (e) {
        if (e.isIntersecting) { e.target.classList.add("in"); io.unobserve(e.target); }
      });
    }, { rootMargin: "0px 0px -6% 0px", threshold: 0.06 });

    document.querySelectorAll(
      ".reason,.card,.step,.onb .s,.tl li,.pet,.five,.price-card,.article-card,.faq details,.prose h2,.prose .callout"
    ).forEach(function (el) { el.classList.add("reveal"); io.observe(el); });
  }
})();
