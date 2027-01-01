
(function (root, factory) {
  if (typeof module === "object" && module.exports)
    module.exports = factory(require("./todo-svg.js"));
  else root.FerokuReadme = factory(root.TodoSvg);
})(typeof self !== "undefined" ? self : this, function (T) {
  "use strict";

  var W = 840;

  function assets() {
    return (typeof globalThis !== "undefined" ? globalThis : window).__TODO_ASSETS__ || {};
  }
  function n(v) { return Math.round(v * 100) / 100; }
  function esc(s) {
    return String(s).replace(/&/g, "&amp;").replace(/</g, "&lt;")
      .replace(/>/g, "&gt;").replace(/\"/g, "&quot;");
  }
  function est(text, size, weight) {
    var f = weight >= 600 ? 0.565 : 0.545;
    return String(text).length * size * f;
  }

  function text(x, y, str, o) {
    o = o || {};
    var size = o.size || 17, weight = o.weight || 500;
    var attrs = ' x="' + n(x) + '" y="' + n(y) + '" font-size="' + size +
      '" font-weight="' + weight + '" fill="' + o.fill + '" xml:space="preserve"';
    if (o.anchor) attrs += ' text-anchor="' + o.anchor + '"';
    if (o.opacity != null) attrs += ' opacity="' + o.opacity + '"';
    if (o.cls) attrs += ' class="' + o.cls + '"';
    if (o.delay != null) attrs += ' style="animation-delay:' + o.delay + 's"';
    return "<text" + attrs + ">" + esc(str) + "</text>";
  }

  function icon(name, x, y, size, fill) {
    var d = (assets().icons || {})[name];
    if (!d) return "";
    var k = size / 960;
    return '<g transform="translate(' + n(x) + " " + n(y) + ") scale(" + k.toFixed(5) +
      ')"><g transform="translate(0 960)"><path d="' + d + '" fill="' + fill + '"/></g></g>';
  }

  function blob(x, y, size, fill, iconName, iconFill) {
    var C = assets().cookie;
    if (!C || !C.d) return "";
    var k = size / C.size;
    var g = '<g transform="translate(' + n(x) + " " + n(y) + ") scale(" + k.toFixed(5) +
      ") translate(" + -C.x + " " + -C.y + ')"><path d="' + C.d + '" fill="' + fill + '"/></g>';
    if (iconName) {
      var isz = Math.round(size * 0.55);
      g += icon(iconName, x + (size - isz) / 2, y + (size - isz) / 2, isz, iconFill);
    }
    return g;
  }

  function sparkle(x, y, size, color) {
    return `<g transform="translate(${x} ${y}) scale(${size / 10})">
      <path class="spin" fill="${color}" d="M0-10Q1-1 10 0Q1 1 0 10Q-1 1-10 0Q-1-1 0-10"/>
    </g>`;
  }

  function wheel(teeth, color, detailed) {
    const pitch = 2 * Math.PI / teeth;
    const point = (angle, radius) => n(radius * Math.cos(angle)) + " " + n(radius * Math.sin(angle));
    const rim = Array.from({ length: teeth }, (_, i) => {
      const at = (phase, height) => point((i + phase) * pitch, 100 + height * 200 / teeth);
      return `${at(-0.39, -1.14)}Q${at(-0.29, -1.14)} ${at(-0.26, -0.75)}` +
        `L${at(-0.17, 0.53)}Q${at(-0.15, 0.82)} ${at(-0.07, 0.82)}` +
        `L${at(0.07, 0.82)}Q${at(0.15, 0.82)} ${at(0.17, 0.53)}` +
        `L${at(0.26, -0.75)}Q${at(0.29, -1.14)} ${at(0.39, -1.14)}`;
    }).join("L");
    const large = teeth === 20;
    const bore = detailed && large ? 28 : 39;
    const cutouts = detailed && large ? Array.from({ length: 6 }, (_, i) => {
      const a = i * Math.PI / 3;
      return `M${point(a, 57)}m-17 0a17 17 0 1 0 34 0a17 17 0 1 0-34 0Z`;
    }).join("") : "";
    return `<g class="${large ? "spin" : "spin-r"}">
      <path fill="${color}" fill-rule="evenodd" d="M${rim}Z M-${bore} 0a${bore} ${bore} 0 1 0 ${2*bore} 0a${bore} ${bore} 0 1 0 -${2*bore} 0Z${cutouts}"/>
    </g>`;
  }

  function mechanism(x, y, radius, angles, palette, detailed = false) {
    const scale = radius / 100;
    let s = `<g transform="translate(${x} ${y}) scale(${scale})">${wheel(20, palette.primary, detailed)}`;
    for (const [index, angle] of angles.entries()) {
      const rotation = (3 * angle + 18) % 36;
      s += `<g transform="rotate(${angle}) translate(151.5 0) rotate(${rotation - angle}) scale(.5)">${wheel(10, index ? palette.secondary : palette.tertiary, detailed)}</g>`;
    }
    return s + "</g>";
  }

  function chip(x, y, label, o) {
    o = o || {};
    var h = o.h || 32, size = o.size || 16, weight = o.weight || 600;
    var pad = 14;
    var w = Math.ceil(est(label, size, weight) + pad * 2);
    var s = '<rect x="' + n(x) + '" y="' + n(y) + '" width="' + w + '" height="' + h +
      '" rx="12" fill="' + (o.fill || "none") + '"/>';
    s += text(x + w / 2, y + h / 2 + size * 0.36, label, {
      size: size, weight: weight, fill: o.textFill, anchor: "middle"
    });
    return { svg: s, w: w };
  }

  function styleBlock(extra) {
    var A = assets();
    return (A.font
      ? "@font-face{font-family:G;src:url(data:font/woff2;base64," + A.font +
        ") format('woff2');font-weight:400 800}"
      : "") +
      "text{font-family:G,'Google Sans','Segoe UI',Roboto,sans-serif;font-variation-settings:'ROND' 100}" +
      ".mono,text.mono{font-family:ui-monospace,'SF Mono','Cascadia Mono',Menlo,Consolas,monospace!important}" +
      ".up{animation:up .8s cubic-bezier(.05,.7,.1,1) both}" +
      ".fade{animation:fade .9s ease both}" +
      ".pop{transform-box:fill-box;transform-origin:center;animation:pop .6s cubic-bezier(.34,1.56,.64,1) both}" +
      ".spin{transform-box:fill-box;transform-origin:center;animation:spin 16s linear infinite}" +
      ".spin-r{transform-box:fill-box;transform-origin:center;animation:spin 8s linear infinite reverse}" +
      ".bob{transform-box:fill-box;transform-origin:center;animation:bob 7s ease-in-out infinite}" +
      ".wave{animation:wave 4s linear infinite}" +
      "@keyframes up{from{opacity:0;transform:translateY(14px)}to{opacity:1;transform:none}}" +
      "@keyframes fade{from{opacity:0}to{opacity:1}}" +
      "@keyframes pop{from{opacity:0;transform:scale(.6)}to{opacity:1;transform:scale(1)}}" +
      "@keyframes spin{to{transform:rotate(360deg)}}" +
      "@keyframes bob{0%,100%{transform:translateY(0) rotate(0)}50%{transform:translateY(-10px) rotate(12deg)}}" +
      "@keyframes wave{from{transform:translateX(0)}to{transform:translateX(-48px)}}" +
      "@media (prefers-reduced-motion:reduce){*{animation:none!important}}" +
      (extra || "");
  }

  function svgOpen(uid, h, title) {
    return '<svg xmlns="http://www.w3.org/2000/svg" width="' + W + '" height="' + h +
      '" viewBox="0 0 ' + W + " " + h + '" role="img" aria-label="' + esc(title) +
      '"><title>' + esc(title) + "</title><style>" + styleBlock() + "</style>";
  }

  function parseRuns(s) {
    var runs = [];
    var re = /\*\*([^*]+)\*\*|`([^`]+)`|\[([^\]]+)\]\(([^)\s]+)\)/g;
    var last = 0, m;
    while ((m = re.exec(s))) {
      if (m.index > last) runs.push({ k: "text", t: s.slice(last, m.index) });
      if (m[1] != null) runs.push({ k: "bold", t: m[1] });
      else if (m[2] != null) runs.push({ k: "code", t: m[2] });
      else runs.push({ k: "link", t: m[3] });
      last = re.lastIndex;
    }
    if (last < s.length) runs.push({ k: "text", t: s.slice(last) });
    if (!runs.length) runs.push({ k: "text", t: String(s || "") });
    return runs;
  }

  function runFont(k, bodySize) {
    if (k === "bold") return { size: bodySize, weight: 700 };
    if (k === "code") return { size: Math.max(18, bodySize - 4), weight: 500, mono: true };
    return { size: bodySize, weight: 500 };
  }

  function wrapRuns(runs, maxW, bodySize) {
    var lines = [];
    var line = [];
    var x = 0;
    function flush() {
      while (line.length && /^\s+$/.test(line[line.length - 1].t)) line.pop();
      if (line.length) lines.push(line);
      line = [];
      x = 0;
    }
    for (var i = 0; i < runs.length; i++) {
      var run = runs[i];
      var f = runFont(run.k, bodySize);
      var parts = String(run.t).split(/(\s+)/);
      for (var j = 0; j < parts.length; j++) {
        var part = parts[j];
        if (!part) continue;
        var isSp = /^\s+$/.test(part);
        var w = est(part, f.size, f.weight);
        if (!isSp && x + w > maxW && x > 0) flush();
        if (isSp && x === 0) continue;
        line.push({
          t: part, k: run.k, x: x, w: w,
          size: f.size, weight: f.weight, mono: !!f.mono
        });
        x += w;
      }
    }
    flush();
    return lines;
  }

  function mergeLine(segs) {
    var out = [];
    for (var i = 0; i < segs.length; i++) {
      var seg = segs[i];
      var last = out[out.length - 1];
      if (last && last.k === seg.k && last.size === seg.size && last.weight === seg.weight && last.mono === seg.mono) {
        last.t += seg.t;
        last.w += seg.w;
      } else {
        out.push({
          t: seg.t, k: seg.k, x: seg.x, w: seg.w,
          size: seg.size, weight: seg.weight, mono: seg.mono
        });
      }
    }
    return out;
  }

  function paintLines(x0, yTop, lines, pal, lh, opt) {
    opt = opt || {};
    if (!lines.length) return { svg: "", h: 0 };
    var s = "";
    var y = yTop;
    for (var i = 0; i < lines.length; i++) {
      var segs = mergeLine(lines[i]);
      var sz0 = segs[0] ? segs[0].size : 16;
      var baseline = y + sz0 * 0.8;
      var cls = [];
      if (opt.fade) cls.push("fade");
      if (opt.up) cls.push("up");
      var attrs = ' x="' + n(x0) + '" y="' + n(baseline) + '" xml:space="preserve"';
      if (cls.length) attrs += ' class="' + cls.join(" ") + '"';
      if (opt.delay != null) attrs += ' style="animation-delay:' + opt.delay + 's"';
      var inner = "";
      for (var j = 0; j < segs.length; j++) {
        var seg = segs[j];
        if (!seg.t) continue;
        var fill = seg.k === "link" ? pal.primary : pal.onSurface;
        var ta = ' fill="' + fill + '" font-size="' + seg.size + '" font-weight="' + seg.weight + '"';
        if (seg.mono) ta += ' class="mono"';
        if (seg.k === "link") ta += ' text-decoration="underline"';
        inner += "<tspan" + ta + ">" + esc(seg.t) + "</tspan>";
      }
      s += "<text" + attrs + ">" + inner + "</text>";
      y += lh;
    }
    return { svg: s, h: lines.length * lh };
  }

  function blockSvg(node, theme, opts) {
    opts = opts || {};
    theme = theme === "dark" ? "dark" : "light";
    const pal = {...T.PALETTES[theme], ...(theme === "dark"
      ? {surfaceContainer:"#162443",outlineVariant:"#46508a",onSurface:"#f0efff",onSurfaceVariant:"#d9defd"}
      : {surfaceContainer:"#ceddf6",outlineVariant:"#bac4f1",onSurface:"#20254b",onSurfaceVariant:"#363e69"})};
    var uid = opts.uid || "b" + Math.random().toString(36).slice(2, 8);
    var PAD = 32;
    var INNER = W - PAD * 2;
    var BODY = 22;
    var LH = 32;
    var codeBg = theme === "dark" ? pal.surfaceContainerHigh : pal.surfaceContainerHighest;
    var parts = [];
    var y = PAD;

    function add(h, svg) {
      parts.push(svg);
      y += h;
    }

    if (node.title) {
      var tLines = wrapRuns([{ k: "bold", t: node.title }], INNER, 30);
      var tr = paintLines(PAD, y, tLines, pal, 38);
      add(tr.h + 10, tr.svg);
      const angle = node.key === "install" ? 205 : 155;
      const pairs = theme === "dark"
        ? [["#89b3cd","#af95d1"],["#d19cb3","#7db1d1"],["#a194d1","#d19cb3"]]
        : [["#29518b","#5d449a"],["#863963","#29518b"],["#5d449a","#863963"]];
      const [primary,tertiary] = pairs[node.key==="features"?0:node.key==="install"?1:2];
      parts.push(mechanism(786, 44, 18, [angle], {...pal,primary,tertiary}));
      parts.push(sparkle(737, 44, 8, pal.primary));
      const start = PAD + Math.ceil(est(node.title, 30, 700)) + 48;
      parts.push(`<g stroke="${pal.primary}" opacity=".38" fill="none" stroke-linecap="round">
        <path d="M${start} 46H505l9-9h135l9 9h55"/>
        <path d="M${start + 64} 52H508l9-9h129l9 9h39" stroke-dasharray="2 5"/>
        <circle cx="716" cy="46" r="3"/><circle cx="${start-3}" cy="46" r="3"/>
      </g>`);
      parts.push(`<path d="M${PAD} ${y}H${W-PAD}" stroke="${pal.outlineVariant}"/>
        <path d="M${PAD} ${y}h56" stroke="${pal.primary}" stroke-width="3" stroke-linecap="round"/>`);
      y += 22;
    }

    (node.body || []).forEach(function (item) {
      if (item.type === "p") {
        var lines = wrapRuns(parseRuns(item.text), INNER, BODY);
        var r = paintLines(PAD, y, lines, pal, LH, { codeBg });
        add(r.h + 16, r.svg);
      } else if (item.type === "ul" || item.type === "ol") {
        var indent = item.type === "ol" ? 32 : 26;
        (item.items || []).forEach(function (it, idx) {
          var lines = wrapRuns(parseRuns(it), INNER - indent, BODY);
          var mark = item.type === "ol"
            ? text(PAD, y + BODY * 0.78, (idx + 1) + ".", { size: 32, weight: 700, fill: pal.primary })
            : '<circle cx="' + n(PAD + 6) + '" cy="' + n(y + BODY * 0.5) +
              '" r="3.5" fill="' + pal.primary + '"/>';
          var r = paintLines(PAD + indent, y, lines, pal, LH, { codeBg });
          add(Math.max(LH, r.h) + 8, mark + r.svg);
        });
        y += 8;
      } else if (item.type === "code") {
        var rawLines = String(item.text).split("\n");
        var padX = 24, padY = 22, clh = 32;
        var ch = padY * 2 + rawLines.length * clh;
        var s = '<rect x="' + PAD + '" y="' + n(y) + '" width="' + INNER + '" height="' + n(ch) +
          '" rx="16" fill="' + codeBg + '"/>';
        rawLines.forEach(function (ln, i) {
          s += text(PAD + padX, y + padY + i * clh + 22, ln, {
            size: 16, weight: 500, fill: pal.onSurface, cls: "mono"
          });
        });
        add(ch + 16, s);
      }
    });

    y += PAD - 18;
    var H = Math.max(88, Math.round(y));
    var label = node.title || "Feroku";
    var out = svgOpen(uid, H, label);
    out += '<clipPath id="' + uid + '-c"><rect x="0" y="0" width="' + W + '" height="' + H + '" rx="32"/></clipPath>';
    out += '<g clip-path="url(#' + uid + '-c)">';
    out += '<rect x="0" y="0" width="' + W + '" height="' + H + '" rx="32" fill="' + pal.surfaceContainer +
      '" stroke="' + pal.outlineVariant + '" stroke-width="1.5"/>';
    out += parts.join("");
    out += "</g></svg>";
    return out;
  }

  function heroSvg(theme, opts) {
    opts = opts || {};
    theme = theme === "dark" ? "dark" : "light";
    const t = {...T.PALETTES[theme], ...(theme === "dark"
      ? {surfaceContainer:"#1c3061",primary:"#82b4d1",secondary:"#d19db7",tertiary:"#a38ed1",primaryContainer:"#5862ac",secondaryContainer:"#202c5c",onPrimaryContainer:"#ffffff",onSecondaryContainer:"#e3e7ff",onSurfaceVariant:"#eef0ff"}
      : {surfaceContainer:"#abc5ef",primary:"#29518b",secondary:"#863963",tertiary:"#5d449a",primaryContainer:"#b3befb",secondaryContainer:"#eef0ff",onPrimaryContainer:"#212758",onSecondaryContainer:"#30366b",onSurfaceVariant:"#30345c",outlineVariant:"#aeb9ee"})};
    var uid = opts.uid || "h" + Math.random().toString(36).slice(2, 8);
    var H = 216;
    var s = svgOpen(uid, H, "Feroku · Telegram userbot for developers").replace("@font-face{", "@font-face{font-display:swap;");
    s += '<clipPath id="' + uid + '-c"><rect x="0" y="0" width="' + W + '" height="' + H + '" rx="32"/></clipPath>';
    s += '<g clip-path="url(#' + uid + '-c)">';
    var heroStroke = theme === "light" ? ' stroke="' + t.outlineVariant + '" stroke-width="1.5"' : "";
    s += '<rect x="0" y="0" width="' + W + '" height="' + H + '" rx="32" fill="' + t.surfaceContainer + '"' + heroStroke + '/>';
    const tint = t.secondary;
    const accent = t.primary;
    s += mechanism(711, 107, 56, [216, 36], t, true);
    s += sparkle(711, 107, 12, accent);
    s += sparkle(780, 49, 18, tint);
    s += sparkle(801, 68, 8, accent);
    s += sparkle(637, 157, 14, accent);
    s += sparkle(622, 178, 6, tint);
    s += "</g>";
    s += assets().forge.replace('width="512" height="512"', 'x="30" y="28" width="114" height="114"');
    s += text(170, 82, "Feroku", { size: 56, weight: 700, fill: theme === "dark" ? "#f0eaff" : "#3e3887" });
    s += text(172, 121, "A Telegram userbot for developers", {
      size: 23, weight: 500, fill: t.onSurfaceVariant
    });
    var chips = ["Python 3.10+", "Telethon", "Rich messages", "Inline UI", "Linux"];
    var x = 28;
    chips.forEach(function (c, i) {
      var r = chip(x, 156, c, {
        fill: i === 0 ? t.primaryContainer : t.secondaryContainer,
        textFill: i === 0 ? t.onPrimaryContainer : t.onSecondaryContainer,
      });
      s += r.svg;
      x += r.w + 8;
    });
    s += text(374, 79, assets().version, { size: 16, weight: 600, fill: t.primary });
    s += "</svg>";
    return s;
  }

  function waveSvg(theme, opts) {
    opts = opts || {};
    theme = theme === "dark" ? "dark" : "light";
    var t = T.PALETTES[theme];
    var uid = opts.uid || "w" + Math.random().toString(36).slice(2, 8);
    var pts = [];
    for (var i = 0; i <= W + 96; i += 4)
      pts.push(i + " " + (14 + 5 * Math.sin((2 * Math.PI * i) / 48)).toFixed(1));
    return '<svg xmlns="http://www.w3.org/2000/svg" width="' + W + '" height="28" viewBox="0 0 ' +
      W + ' 28" role="img" aria-label="wave"><style>' + styleBlock() + "</style>" +
      '<clipPath id="' + uid + '-w"><rect x="0" y="0" width="' + W + '" height="28"/></clipPath>' +
      '<g clip-path="url(#' + uid + '-w)"><path class="wave" d="M' + pts.join(" L") +
      '" fill="none" stroke="' + t.primary + '" stroke-width="5" stroke-linecap="round"/></g></svg>';
  }

  function progressLine(cfg) {
    var c = T.counts(cfg.tasks);
    var pct = c.total ? Math.round((c.done / c.total) * 100) : 0;
    return "**" + c.done + " / " + c.total + " done (" + pct + "%)** · " +
      c.doing + " in progress · " + c.todo + " planned";
  }

  const symbols = {
    profile: "M16 7.5a4 4 0 1 1-8 0 4 4 0 0 1 8 0ZM4 21v-1a8 5 0 0 1 16 0v1",
    telegram: "M21.7 3.2 2.8 10.6q-1.6.7.1 1.3l4.7 1.5 10.1-6.2-7.5 7.3 7.3 5.3q1.2.9 1.6-.7L22.5 4q.2-1.2-.8-.8Z",
    modules: "m12 2 9 5-9 5-9-5z M3 12l9 5 9-5 M3 17l9 5 9-5",
    install: "M12 2.5V15M7 10l5 5 5-5M3 15v3q0 3 3 3h12q3 0 3-3v-3",
    bot: "M12 3v4 M5 7h14q2 0 2 2v9q0 2-2 2H5q-2 0-2-2V9q0-2 2-2 M8 12v2m8-2v2 M10 17h4",
    api: "M14 13a6 6 0 1 0-3-3L2 19v3h5v-3h3v-2z M17 7h.1",
    license: "M5 2h10l4 4v16H5z M14 2v5h5 M9 11h6m-6 4h6"
  };

  function buttonSvg([id, label], theme) {
    const dark = theme === "dark";
    const colors = {
      telegram: ["#20506d", "#95c6dc"],
      modules: ["#3e3b80", "#b3b5f0"],
      install: ["#283f7e", "#9fbaf2"],
      profile: ["#503772", "#c4ade6"],
      bot: ["#25465f", "#a3c8dc"],
      api: ["#3a3366", "#c1b9ea"],
      license: ["#263865", "#a9bcea"]
    };
    const t = dark
      ? {primary:"#e6e2ff",onSurfaceVariant:"#faf9ff",outlineVariant:"#585f99"}
      : {primary:"#493e9c",onSurfaceVariant:"#24295b",outlineVariant:"#909cd5"};
    const bg = colors[id][dark ? 0 : 1];
    const fg = t.onSurfaceVariant;
    return `<svg xmlns="http://www.w3.org/2000/svg" width="264" height="56" viewBox="0 0 264 56" role="img" aria-label="${esc(label)}">
      <rect x=".5" y=".5" width="263" height="55" rx="18" fill="${bg}" stroke="${t.outlineVariant}"/>
      <circle cx="30" cy="28" r="20" fill="${t.primary}" opacity=".14"/>
      <g fill="none" stroke="${fg}" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
        <path transform="translate(16.8 14.8) scale(1.1)" d="${symbols[id]}"/>
        <path d="M231 34l12-12m-11 0h11v11" opacity=".75"/>
      </g>
      <text x="59" y="34" fill="${fg}" font-family="Arial,sans-serif" font-size="18" font-weight="600">${esc(label)}</text>
    </svg>`;
  }

  function buttons(items, prefix) {
    return '<p align="center">' + items.map(([id, label, url], index) => {
      const file = prefix + "Storage/link-" + id;
      const href = url === "LICENSE" ? prefix + url : url;
      return `${items.length===4 && index===2 ? "<br>" : ""}<a href="${href}"><picture><source media="(prefers-color-scheme: dark)" srcset="${file}-dark.svg"><img src="${file}-light.svg" alt="${esc(label)}" width="${items.length===4 ? 48 : 31}%"></picture></a>`;
    }).join(" ") + "</p>";
  }

  function sections() {
    const installer = "https://raw.githubusercontent.com/i-execute/Feroku/develop/Storage/install.sh";
    const links = (...items) => ({ type: "links", items });
    const section = (key, title, body) => ({
      type: "block", key, title, body,
      alt: [title, ...body.flatMap(item => item.items || [item.text])].join(". ").replace(/\*\*/g, "").replace(/\.\./g, ".")
    });
    return [
      { type: "image", key: "hero", width: 840, center: true, alt: "Feroku · A Telegram userbot for developers" },
      links(["telegram", "@ExecuteForge", "https://t.me/ExecuteForge"], ["modules", "Module catalog", "https://github.com/i-execute/Modules"], ["install", "Installation script", installer], ["profile", "i-execute", "https://github.com/i-execute"]),
      section("features", "Features", [
        { type: "p", text: "Build **Python modules** for Telegram. Handle messages, design inline forms and reload your code without restarting Feroku." },
        { type: "ul", items: [
          "**Rich messages** with copy buttons, quotes and code blocks",
          "Backups of your settings and installed modules"
        ]}
      ]),
      section("install", "Installation", [
        { type: "p", text: "**Never run Feroku as root.** Modules run without a sandbox and have access to your Telegram account and files. Only install code you trust." },
        { type: "p", text: "Use Linux with Python 3.10+, venv, Git, Bash and curl. The installer opens **feroku** automatically." }
      ]),
      { type: "code", lang: "bash", text: "curl -fsSL " + installer + " | bash" },
      section("setup", "First launch", [
        { type: "p", text: "Paste your **bot token**, then enter your **API ID and hash**. Feroku enables inline mode with 100% feedback and registers **/start** and **/switch**." },
        { type: "p", text: "Send **/start** to your bot, enter your Telegram ID in the terminal and finish signing in through Telegram." },
        { type: "p", text: "Run **feroku** to change the inline bot, manage modules, view logs or restart the service. If it is outside your PATH, use **~/.local/bin/feroku**." }
      ]),
      links(["bot", "Create a bot", "https://t.me/BotFather"], ["api", "API credentials", "https://my.telegram.org"], ["license", "License", "LICENSE"]),
      { type: "image", key: "wave", width: 840, center: true, alt: "" }
    ];
  }

  function shieldsUrl(b) {
    function enc(s) {
      return encodeURIComponent(s).replace(/-/g, "--").replace(/_/g, "__");
    }
    var u = "https://img.shields.io/badge/" + enc(b.label) + "-" + enc(b.msg) + "-" + b.color +
      "?style=flat";
    if (b.labelColor) u += "&labelColor=" + b.labelColor;
    if (b.logo) u += "&logo=" + b.logo + "&logoColor=white";
    return u;
  }

  function pictureMd(srcL, srcD, alt, width) {
    return "<picture>\n" +
      '  <source media="(prefers-color-scheme: dark)" srcset="' + srcD + '">\n' +
      '  <img src="' + srcL + '" alt="' + esc(alt) + '"' + (width ? ' width="' + width + '"' : "") + ">\n" +
      "</picture>";
  }

  function toMd(sec, imgs) {
    imgs = imgs || {};
    var out = [];
    sec.forEach(function (s) {
      switch (s.type) {
        case "badges":
          out.push('<p align="center">\n  ' + s.items.map(function (b) {
            var img = '<img src="' + shieldsUrl(b) + '" alt="' + esc(b.alt) + '">';
            return b.href ? '<a href="' + b.href + '">' + img + "</a>" : img;
          }).join("\n  ") + "\n</p>");
          break;
        case "image": {
          var pair = imgs[s.key];
          if (!pair) break;
          var inner = Array.isArray(pair) ? pictureMd(pair[0], pair[1], s.alt, s.width)
            : '<img src="' + pair + '" alt="' + esc(s.alt) + '"' + (s.width ? ' width="' + s.width + '"' : "") + ">";
          out.push(s.center ? '<p align="center">\n  ' + inner.split("\n").join("\n  ") + "\n</p>" : inner);
          break;
        }
        case "block": {
          var bp = imgs[s.key];
          if (!bp) break;
          var alt = s.alt || s.title || s.key;
          var bInner = Array.isArray(bp) ? pictureMd(bp[0], bp[1], alt, 840)
            : '<img src="' + bp + '" alt="' + esc(alt) + '" width="840">';
          out.push('<p align="center">\n  ' + bInner.split("\n").join("\n  ") + "\n</p>");
          break;
        }
        case "h2": out.push("## " + s.text); break;
        case "p": out.push((s.center ? '<p align="center">' : "") + s.text + (s.center ? "</p>" : "")); break;
        case "links": out.push(buttons(s.items, "")); break;
        case "raw": out.push(s.text); break;
        case "ul": out.push(s.items.map(function (i) { return "- " + i; }).join("\n")); break;
        case "ol": out.push(s.items.map(function (i, k) { return (k + 1) + ". " + i; }).join("\n")); break;
        case "code": out.push("```" + (s.lang || "") + "\n" + s.text + "\n```"); break;
        case "table":
          out.push("| " + s.head.join(" | ") + " |\n|" +
            s.head.map(function () { return "---"; }).join("|") + "|\n" +
            s.rows.map(function (r) { return "| " + r.join(" | ") + " |"; }).join("\n"));
          break;
      }
      out.push("");
    });
    return out.join("\n").replace(/\n{3,}/g, "\n\n").trim() + "\n";
  }

  function inlineHtml(s) {
    var h = esc(s);
    h = h.replace(/\*\*([^*]+)\*\*/g, "<strong>$1</strong>");
    h = h.replace(/`([^`]+)`/g, "<code>$1</code>");
    h = h.replace(/\[([^\]]+)\]\(([^)\s]+)\)/g, '<a href="$2" target="_blank" rel="noopener">$1</a>');
    return h;
  }

  function badgeHtml(b) {
    var left = b.labelColor ? ' style="background:#' + b.labelColor + '"' : "";
    var right = '<span class="bdg-r" style="background:#' + b.color + '">' +
      esc(b.msg.replace(/%2B/g, "+").replace(/__/g, "_").replace(/%20/g, " ")) + "</span>";
    var inner = '<span class="bdg-l"' + left + ">" + esc(b.label) + "</span>" + right;
    if (b.href)
      return '<a class="bdg" href="' + b.href + '" target="_blank" rel="noopener">' + inner + "</a>";
    return '<span class="bdg">' + inner + "</span>";
  }

  function toHtml(sec, inline) {
    inline = inline || {};
    var out = [];
    sec.forEach(function (s) {
      switch (s.type) {
        case "badges":
          out.push('<div class="rmd-badges">' + s.items.map(badgeHtml).join("") + "</div>");
          break;
        case "image": {
          var L = inline[s.key + "Light"] || inline[s.key];
          var D = inline[s.key + "Dark"];
          if (!L && !D) break;
          var cls = s.key === "logo" ? "rmd-logo" : "rmd-img";
          var style = "max-width:" + (s.width || 840) + "px";
          if (L && D) {
            out.push('<div class="' + cls + ' rd-pair" style="' + style + '">' +
              '<div class="rd-light">' + L + "</div>" +
              '<div class="rd-dark">' + D + "</div></div>");
          } else {
            out.push('<div class="' + cls + '" style="' + style + '">' + (L || D) + "</div>");
          }
          break;
        }
        case "block": {
          var bL = inline["block-" + s.key + "Light"] || blockSvg(s, "light", { uid: "ibl-" + s.key });
          var bD = inline["block-" + s.key + "Dark"] || blockSvg(s, "dark", { uid: "ibd-" + s.key });
          out.push('<div class="rmd-img rd-pair" style="max-width:840px">' +
            '<div class="rd-light">' + bL + "</div>" +
            '<div class="rd-dark">' + bD + "</div></div>");
          break;
        }
        case "h2": out.push("<h2>" + inlineHtml(s.text) + "</h2>"); break;
        case "p": out.push('<p' + (s.center ? ' class="rmd-center"' : "") + ">" + inlineHtml(s.text) + "</p>"); break;
        case "links": out.push(buttons(s.items, "../")); break;
        case "raw": out.push(s.text.replace(/align="center"/g, 'class="rmd-center"')); break;
        case "ul": out.push("<ul>" + s.items.map(function (i) { return "<li>" + inlineHtml(i) + "</li>"; }).join("") + "</ul>"); break;
        case "ol": out.push("<ol>" + s.items.map(function (i) { return "<li>" + inlineHtml(i) + "</li>"; }).join("") + "</ol>"); break;
        case "code": out.push('<pre class="rmd-code"><code>' + esc(s.text) + "</code></pre>"); break;
        case "table":
          out.push("<table><thead><tr>" + s.head.map(function (h) { return "<th>" + inlineHtml(h) + "</th>"; }).join("") +
            "</tr></thead><tbody>" +
            s.rows.map(function (r) { return "<tr>" + r.map(function (c) { return "<td>" + inlineHtml(c) + "</td>"; }).join("") + "</tr>"; }).join("") +
            "</tbody></table>");
          break;
      }
    });
    return out.join("\n");
  }

  return {
    sections: sections,
    toMd: toMd,
    toHtml: toHtml,
    buttonSvg,
    heroSvg: heroSvg,
    waveSvg: waveSvg,
    blockSvg: blockSvg,
    progressLine: progressLine
  };
});
