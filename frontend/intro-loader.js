/* Quick Share intro loader
   Connect in index.html, as the first line inside <body>:
   <script src="intro-loader.js"></script>
   Plays once per browser tab. Add ?intro to the URL to replay it. */
(function () {
    'use strict';

    var MIN_TIME = 3600;  // ms the intro stays at least
    var MAX_TIME = 7000;  // ms after which it always closes

    var replay = /[?&]intro\b/.test(location.search);
    try {
        if (!replay && sessionStorage.getItem('qs_intro_seen')) return;
        sessionStorage.setItem('qs_intro_seen', '1');
    } catch (e) { /* storage blocked: just play */ }

    var css = `
#qsi{position:fixed;inset:0;z-index:2147483647;display:flex;flex-direction:column;align-items:center;justify-content:center;
  overflow:hidden;cursor:pointer;background:radial-gradient(circle at 50% 42%,#fff 0%,#eef7ff 55%,#d3e8ff 100%);
  clip-path:circle(150% at 50% 45%);transition:clip-path .8s cubic-bezier(.7,0,.2,1)}
#qsi.qsi-out{clip-path:circle(0% at 50% 45%);pointer-events:none}
#qsi svg{width:min(620px,92vw);height:auto;overflow:visible;animation:qsi-shake .4s 2.05s}
#qsi svg *{transform-box:fill-box;transform-origin:center}

.qsi-link{stroke:#4aa8e8;stroke-width:2;fill:none;stroke-dasharray:1;stroke-dashoffset:1;animation:qsi-draw .9s ease forwards}
.qsi-node{fill:#fff;stroke:#2f8fe0;stroke-width:4;animation:qsi-pop .5s cubic-bezier(.3,1.8,.5,1) backwards,qsi-blink 1.4s 1.6s ease-in-out infinite}

.qsi-p1{animation:qsi-p1 .8s .25s cubic-bezier(.3,1.5,.5,1) backwards}
.qsi-p2{animation:qsi-p2 .8s .45s cubic-bezier(.3,1.5,.5,1) backwards}
.qsi-p3{animation:qsi-p3 .8s .65s cubic-bezier(.3,1.5,.5,1) backwards}
.qsi-line{stroke:url(#qsi-text);stroke-width:14;stroke-linecap:round;stroke-dasharray:1;stroke-dashoffset:1;animation:qsi-draw .4s ease-out forwards}

.qsi-swoosh{fill:none;stroke:#10234f;stroke-linecap:round;stroke-dasharray:1;stroke-dashoffset:1;animation:qsi-draw .55s ease-in forwards}
.qsi-arrow{animation:qsi-launch .75s 1.45s cubic-bezier(.2,1.35,.4,1) backwards}
.qsi-float{animation:qsi-float 1.6s 2.4s ease-in-out infinite}
.qsi-ring{fill:none;stroke:#38bdf8;stroke-width:6;opacity:0;animation:qsi-ring .9s 2.05s ease-out}
.qsi-spark{fill:#38bdf8;opacity:0;animation:qsi-spark .8s 2.05s ease-out}

.qsi-title{display:flex;margin-top:8px;font:800 clamp(2.1rem,8vw,3.4rem)/1.2 'Plus Jakarta Sans',system-ui,sans-serif;color:#10234f}
.qsi-title span{display:inline-block;animation:qsi-letter .6s cubic-bezier(.3,1.8,.5,1) backwards}
.qsi-title .qsi-blue{color:#2386e6}
.qsi-bar{width:min(260px,60vw);height:6px;margin-top:18px;border-radius:9px;background:#cfe3fa;overflow:hidden}
.qsi-bar i{display:block;height:100%;width:100%;background:linear-gradient(90deg,#10234f,#2563eb,#3fd4f8);
  transform-origin:left;animation:qsi-fill ${MIN_TIME}ms cubic-bezier(.45,.05,.35,1) both}
.qsi-skip{position:absolute;bottom:18px;font:500 .75rem system-ui,sans-serif;color:#5b74a0}

@keyframes qsi-draw{to{stroke-dashoffset:0}}
@keyframes qsi-pop{from{transform:scale(0)}}
@keyframes qsi-blink{50%{transform:scale(1.35);fill:#7dd3fc}}
@keyframes qsi-p1{from{transform:translate(-420px,-180px) rotate(-220deg) scale(.2);opacity:0}}
@keyframes qsi-p2{from{transform:translate(420px,-220px) rotate(200deg) scale(.2);opacity:0}}
@keyframes qsi-p3{from{transform:translate(0,380px) rotate(-90deg) scale(.2);opacity:0}}
@keyframes qsi-launch{from{transform:translate(-520px,300px) rotate(-25deg) scale(.15);opacity:0}}
@keyframes qsi-float{50%{transform:translate(9px,-9px)}}
@keyframes qsi-shake{20%{transform:translate(9px,-7px)}40%{transform:translate(-8px,6px)}60%{transform:translate(5px,3px)}80%{transform:translate(-3px,-2px)}}
@keyframes qsi-ring{0%{transform:scale(.2);opacity:1}100%{transform:scale(3.2);opacity:0}}
@keyframes qsi-spark{0%{transform:translate(0,0);opacity:1}100%{transform:translate(var(--x),var(--y));opacity:0}}
@keyframes qsi-letter{from{transform:translateY(46px) rotate(25deg) scale(0);opacity:0}}
@keyframes qsi-fill{from{transform:scaleX(0)}}
@media (prefers-reduced-motion:reduce){
  #qsi,#qsi *{animation:none!important;transition:none!important}
  .qsi-link,.qsi-line,.qsi-swoosh{stroke-dashoffset:0!important}
}`;

    // Network lines and dots behind the logo
    var links = [
        'M75 134L132 203L34 314L75 134L205 160', 'M132 203L205 250', 'M34 314L175 355',
        'M725 62L754 243L719 448L563 500', 'M725 62L640 190L754 243L563 135', 'M725 62L563 135', 'M754 243L660 330L719 448'
    ].map(function (d, i) {
        return '<path class="qsi-link" pathLength="1" style="animation-delay:' + (i * 0.1) + 's" d="' + d + '"/>';
    }).join('');

    var nodes = [[75, 134], [132, 203], [34, 314], [725, 62], [754, 243], [719, 448]].map(function (p, i) {
        return '<circle class="qsi-node" r="10" cx="' + p[0] + '" cy="' + p[1] + '" style="animation-delay:' +
            (i * 0.12) + 's,' + (1.6 + i * 0.2) + 's"/>';
    }).join('');

    var lines = ['M380 188H518', 'M322 233H423', 'M322 277H470', 'M322 320H440', 'M322 362H352'].map(function (d, i) {
        return '<path class="qsi-line" pathLength="1" style="animation-delay:' + (1.15 + i * 0.1) + 's" d="' + d + '"/>';
    }).join('');

    var sparks = '';
    for (var s = 0; s < 18; s++) {
        var a = s / 18 * Math.PI * 2, r = 190 + (s % 3) * 70;
        sparks += '<circle class="qsi-spark" cx="580" cy="300" r="' + (4 + s % 3 * 2) + '" style="--x:' +
            Math.round(Math.cos(a) * r) + 'px;--y:' + Math.round(Math.sin(a) * r) + 'px"/>';
    }

    var title = 'Quick Share'.split('').map(function (c, i) {
        return '<span class="' + (i > 5 ? 'qsi-blue' : '') + '" style="animation-delay:' + (2.15 + i * 0.06) + 's">' +
            (c === ' ' ? '&nbsp;' : c) + '</span>';
    }).join('');

    var svg = `
<svg viewBox="0 0 778 574" aria-hidden="true">
  <defs>
    <linearGradient id="qsi-back" x1="0" y1="1" x2="1" y2="0"><stop stop-color="#2f62d9"/><stop offset="1" stop-color="#63b3f4"/></linearGradient>
    <linearGradient id="qsi-mid" x1="0" y1="1" x2="1" y2="0"><stop stop-color="#4f93e8"/><stop offset="1" stop-color="#8ee4fb"/></linearGradient>
    <linearGradient id="qsi-arw" gradientUnits="userSpaceOnUse" x1="100" y1="500" x2="690" y2="230"><stop stop-color="#10234f"/><stop offset=".35" stop-color="#2f62d9"/><stop offset="1" stop-color="#45d6fa"/></linearGradient>
    <linearGradient id="qsi-text" gradientUnits="userSpaceOnUse" x1="320" y1="0" x2="520" y2="0"><stop stop-color="#3f78e0"/><stop offset="1" stop-color="#a9e4fb"/></linearGradient>
  </defs>
  ${links}${nodes}
  <g stroke="#10234f" stroke-width="13" stroke-linejoin="round">
    <rect class="qsi-p1" x="212" y="55" width="230" height="338" rx="42" fill="url(#qsi-back)"/>
    <rect class="qsi-p2" x="247" y="88" width="252" height="325" rx="42" fill="url(#qsi-mid)"/>
    <g class="qsi-p3">
      <path fill="#fff" d="M343 120H520Q558 120 558 158V455Q558 493 520 493H325Q287 493 287 455V176Z"/>
      <path fill="url(#qsi-mid)" d="M343 120V170Q343 198 315 198H287Z"/>
    </g>
  </g>
  ${lines}
  <circle class="qsi-ring" cx="580" cy="300" r="90"/>
  <g class="qsi-float">
    <g class="qsi-arrow">
      <path fill="none" stroke="#fff" stroke-width="34" stroke-linejoin="round" d="M474 232H688L631 440L590 385C515 475 390 530 265 528C160 526 96 480 100 415C135 468 200 475 290 455C390 430 470 362 528 288Z"/>
      <path fill="url(#qsi-arw)" stroke="#10234f" stroke-width="12" stroke-linejoin="round" d="M474 232H688L631 440L590 385C515 475 390 530 265 528C160 526 96 480 100 415C135 468 200 475 290 455C390 430 470 362 528 288Z"/>
      <path fill="none" stroke="#10234f" stroke-width="7" stroke-linecap="round" d="M140 478C250 540 420 490 505 395"/>
    </g>
  </g>
  <path class="qsi-swoosh" pathLength="1" stroke-width="11" style="animation-delay:1.1s" d="M190 266C110 315 80 375 100 425"/>
  <path class="qsi-swoosh" pathLength="1" stroke-width="8" style="animation-delay:1.22s" d="M188 322C132 370 122 438 205 444C255 448 310 428 350 398"/>
  <path class="qsi-swoosh" pathLength="1" stroke-width="6" style="animation-delay:1.34s" d="M207 363C172 390 175 418 225 415C260 413 290 402 315 388"/>
  ${sparks}
</svg>`;

    var style = document.createElement('style');
    style.textContent = css;

    var el = document.createElement('div');
    el.id = 'qsi';
    el.setAttribute('role', 'status');
    el.setAttribute('aria-label', 'Loading Quick Share');
    el.innerHTML = svg + '<div class="qsi-title" aria-hidden="true">' + title + '</div>' +
        '<div class="qsi-bar"><i></i></div><span class="qsi-skip">Tap to skip</span>';

    document.head.appendChild(style);
    (document.body || document.documentElement).appendChild(el);

    var closed = false;
    function close() {
        if (closed) return;
        closed = true;
        el.classList.add('qsi-out');
        setTimeout(function () { el.remove(); style.remove(); }, 900);
    }

    var timeUp = false, pageReady = document.readyState === 'complete';
    function maybeClose() { if (timeUp && pageReady) close(); }
    setTimeout(function () { timeUp = true; maybeClose(); }, MIN_TIME);
    window.addEventListener('load', function () { pageReady = true; maybeClose(); });
    setTimeout(close, MAX_TIME);
    el.addEventListener('click', close);
})();