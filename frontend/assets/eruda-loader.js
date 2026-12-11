/* Eruda 3.4.1 tu host, chi bat ?eruda=true hoac localStorage. */
(function () {
  try {
    var q = new URLSearchParams(location.search);
    if (q.get('eruda') === 'false') localStorage.removeItem('marubatsu-eruda');
    if (q.get('eruda') === 'true') localStorage.setItem('marubatsu-eruda', '1');
    if (localStorage.getItem('marubatsu-eruda') !== '1') return;
    var s = document.createElement('script');
    s.src = '/assets/eruda.js';
    s.onload = function () { if (window.eruda) window.eruda.init(); };
    document.head.appendChild(s);
  } catch (e) {}
})();
