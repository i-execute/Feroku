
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

  function deco(key, cx, cy, k, fill, cls) {
    var s = (assets().shapes || {})[key];
    if (!s || !s.d) return "";
    var t = "translate(" + n(cx - s.cx * k) + " " + n(cy - s.cy * k) + ") scale(" + k + ")";
    var a = cls ? ' class="' + cls + '"' : "";
    return '<g transform="' + t + '"><path' + a + ' d="' + s.d + '" fill="' + fill + '"/></g>';
  }

  function chip(x, y, label, o) {
    o = o || {};
    var h = o.h || 32, size = o.size || 14, weight = o.weight || 600;
    var pad = 14;
    var w = Math.ceil(est(label, size, weight) + pad * 2);
    var s = '<rect x="' + n(x) + '" y="' + n(y) + '" width="' + w + '" height="' + h +
      '" rx="12" fill="' + (o.fill || "none") + '"/>';
    s += text(x + w / 2, y + h / 2 + size * 0.36, label, {
      size: size, weight: weight, fill: o.textFill, anchor: "middle", cls: "fade", delay: o.delay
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
      ".spin{transform-box:fill-box;transform-origin:center;animation:spin 40s linear infinite}" +
      ".spin-r{transform-box:fill-box;transform-origin:center;animation:spin 28s linear infinite reverse}" +
      ".bob{transform-box:fill-box;transform-origin:center;animation:bob 7s ease-in-out infinite}" +
      ".wave{animation:wave 2.4s linear infinite}" +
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
    if (node.rows) return panel(node, theme, opts?.uid || node.key);
    opts = opts || {};
    theme = theme === "dark" ? "dark" : "light";
    var pal = T.PALETTES[theme];
    var uid = opts.uid || "b" + Math.random().toString(36).slice(2, 8);
    var PAD = 44;
    var INNER = W - PAD * 2;
    var BODY = 38;
    var LH = 54;
    var codeBg = theme === "dark" ? pal.surfaceContainerHigh : pal.surfaceContainerHighest;
    var parts = [];
    var y = PAD;

    function add(h, svg) {
      parts.push(svg);
      y += h;
    }

    if (node.title) {
      var tLines = wrapRuns([{ k: "bold", t: node.title }], INNER, 46);
      var tr = paintLines(PAD, y, tLines, pal, 58, { up: true, delay: 0.05 });
      add(tr.h + 10, tr.svg);
      parts.push('<line x1="' + PAD + '" y1="' + n(y) + '" x2="' + (W - PAD) + '" y2="' + n(y) +
        '" stroke="' + pal.outlineVariant + '" stroke-width="1"/>');
      y += 22;
    }

    (node.body || []).forEach(function (item) {
      if (item.type === "p") {
        var lines = wrapRuns(parseRuns(item.text), INNER, BODY);
        var r = paintLines(PAD, y, lines, pal, LH, { codeBg: codeBg, fade: true, delay: 0.12 });
        add(r.h + 16, r.svg);
      } else if (item.type === "ul" || item.type === "ol") {
        var indent = item.type === "ol" ? 48 : 40;
        (item.items || []).forEach(function (it, idx) {
          var lines = wrapRuns(parseRuns(it), INNER - indent, BODY);
          var mark = item.type === "ol"
            ? text(PAD, y + BODY * 0.78, (idx + 1) + ".", { size: 32, weight: 700, fill: pal.primary })
            : '<circle cx="' + n(PAD + 12) + '" cy="' + n(y + BODY * 0.5) +
              '" r="5.2" fill="' + pal.primary + '"/>';
          var r = paintLines(PAD + indent, y, lines, pal, LH, { codeBg: codeBg, fade: true, delay: 0.14 });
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

    y += PAD - 6;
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

  function heroSvg(theme, opts = {}) {
    const t = T.PALETTES[theme];
    const id = opts.uid || "feroku";
    let s = svgOpen(id, 260, "Feroku · Modular Telegram userbot");
    s += `<clipPath id="${id}-frame"><rect width="840" height="260" rx="32"/></clipPath>
      <g clip-path="url(#${id}-frame)"><rect width="840" height="260" fill="${t.surfaceContainer}"/>`;
    s += deco("flower", 791, 8, 0.63, t.primaryContainer, "spin");
    s += deco("clover", 747, 265, 0.61, t.tertiaryContainer, "spin-r");
    s += deco("sunny", 815, 192, 0.28, t.secondaryContainer, "spin");
    s += blob(24, 24, 212, t.primary);
    s += `<clipPath id="${id}-face"><circle cx="130" cy="130" r="95"/></clipPath>
      <image xmlns:xlink="http://www.w3.org/1999/xlink" xlink:href="data:image/png;base64,${assets().portrait}" x="35" y="35" width="190" height="190" clip-path="url(#${id}-face)"/></g>`;
    s += text(264, 63, "TELEGRAM USERBOT", { size: 17, weight: 700, fill: t.primary });
    s += text(260, 134, "Feroku", { size: 77, weight: 700, fill: t.onSurface });
    s += text(264, 171, "Build Python modules. Run them in chat.", { size: 22, fill: t.onSurfaceVariant });
    let x = 264;
    for (const label of ["v3.0.0", "Telethon", "Rich messages"]) {
      const tag = chip(x, 193, label, { size: 16, h: 36, fill: t.primaryContainer, textFill: t.onPrimaryContainer });
      s += tag.svg;
      x += tag.w + 10;
    }
    return s + "</svg>";
  }

  function panel(node, theme, uid) {
    const t = T.PALETTES[theme];
    const h = 98 + node.rows.length * 52;
    let s = svgOpen(uid, h, node.title);
    s += `<rect width="840" height="${h}" rx="28" fill="${t.surfaceContainer}"/>`;
    s += blob(26, 18, 46, t.primaryContainer, node.icon, t.onPrimaryContainer);
    s += text(88, 52, node.title, { size: 30, weight: 700, fill: t.onSurface });
    s += deco("flower", 790, 41, 0.17, t.primaryContainer, "spin");
    node.rows.forEach(([label, detail], i) => {
      const y = 81 + i * 52;
      s += `<rect x="28" y="${y}" width="168" height="39" rx="15" fill="${t.primaryContainer}"/>`;
      s += text(112, y + 26, label, { size: 18, weight: 700, anchor: "middle", fill: t.onPrimaryContainer });
      s += text(214, y + 27, detail, { size: 20, fill: t.onSurface });
    });
    return s + "</svg>";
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

  function sections() {
    const installer = "https://raw.githubusercontent.com/i-execute/Feroku/develop/Storage/install.sh";
    const links = (...items) => ({
      type: "raw",
      text: '<p align="center">' + items.map(([name, url]) => `<a href="${url}">${name}</a>`).join(" &nbsp; · &nbsp; ") + "</p>"
    });
    const card = (key, title, icon, rows) => ({
      type: "block", key, title, icon, rows,
      alt: title + ". " + rows.map(row => row.join(" · ")).join(" ")
    });
    return [
      { type: "image", key: "hero", width: 840, center: true, alt: "Feroku · Modular Telegram userbot built with Python and Telethon" },
      links(["Telegram", "https://t.me/I_execute"], ["Module catalog", "https://github.com/i-execute/Modules"], ["Installation script", installer]),
      card("install", "Install on Linux", "terminal", [
        ["Terminal", "Use a regular account with Bash, curl, tar and Git."],
        ["Python 3.10+", "Include venv and curses. Setup opens automatically."]
      ]),
      { type: "code", lang: "bash", text: "curl -fsSL " + installer + " | bash" },
      card("setup", "First launch", "check", [
        ["01   Bot", "Paste the bot token. Feroku enables inline mode."],
        ["02   API", "Enter your Telegram API ID and hash."],
        ["03   Sign in", "Send /start to the bot and enter your ID in the terminal."],
        ["04   Telegram", "Finish signing in through the bot chat."]
      ]),
      links(["Create a bot", "https://t.me/BotFather"], ["Get API credentials", "https://my.telegram.org"]),
      card("rich", "Rich messages", "code", [
        [".help", "Tap a command to copy it from a module card."],
        [".rich", "Switch between Rich and HTML across system modules."],
        [".cfg", "Set RICH_MODE per module or RICH_LOGS in Tester."]
      ]),
      card("manage", "Modules and service", "monitoring", [
        [".dlm", "Browse repositories configured in Installer."],
        [".reload Name", "Reload a module from disk after editing its source."],
        [".backup", "Save your database and installed modules."],
        ["feroku", "Run in the terminal to check logs or restart the service."]
      ]),
      links(["Bundled modules", "feroku/Modules"], ["Release checklist", "Readme/3.1.0-checklist.md"], ["Tests", "tests"], ["AGPL v3", "LICENSE"]),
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
    heroSvg: heroSvg,
    waveSvg: waveSvg,
    blockSvg: blockSvg,
    progressLine: progressLine
  };
});
