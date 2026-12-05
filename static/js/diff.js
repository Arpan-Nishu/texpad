/* Line-based diff (Myers O(ND)) used by History and AI edit previews. */
window.Diff = (function () {
  function diffLines(aText, bText) {
    const a = aText.split("\n"), b = bText.split("\n");
    // trim common prefix/suffix for speed
    let pre = 0;
    while (pre < a.length && pre < b.length && a[pre] === b[pre]) pre++;
    let suf = 0;
    while (suf < a.length - pre && suf < b.length - pre && a[a.length - 1 - suf] === b[b.length - 1 - suf]) suf++;
    const A = a.slice(pre, a.length - suf), B = b.slice(pre, b.length - suf);
    const mid = myers(A, B);
    const ops = [];
    for (let i = 0; i < pre; i++) ops.push({ t: "eq", text: a[i], a: i + 1, b: i + 1 });
    let ia = pre, ib = pre;
    for (const op of mid) {
      if (op === "=") { ops.push({ t: "eq", text: a[ia], a: ++ia, b: ++ib }); }
      else if (op === "-") { ops.push({ t: "del", text: a[ia], a: ++ia }); }
      else { ops.push({ t: "add", text: b[ib], b: ++ib }); }
    }
    for (let i = 0; i < suf; i++) ops.push({ t: "eq", text: a[ia], a: ++ia, b: ++ib });
    return ops;
  }

  function myers(a, b) {
    const n = a.length, m = b.length, max = n + m;
    if (n === 0) return Array(m).fill("+");
    if (m === 0) return Array(n).fill("-");
    if (n * m > 25e6) return Array(n).fill("-").concat(Array(m).fill("+")); // too big: whole replace
    const v = new Int32Array(2 * max + 2), trace = [];
    const off = max + 1;
    outer:
    for (let d = 0; d <= max; d++) {
      trace.push(v.slice());
      for (let k = -d; k <= d; k += 2) {
        let x;
        if (k === -d || (k !== d && v[off + k - 1] < v[off + k + 1])) x = v[off + k + 1];
        else x = v[off + k - 1] + 1;
        let y = x - k;
        while (x < n && y < m && a[x] === b[y]) { x++; y++; }
        v[off + k] = x;
        if (x >= n && y >= m) { trace.push(v.slice()); break outer; }
      }
    }
    // backtrack
    const out = [];
    let x = n, y = m;
    for (let d = trace.length - 2; d >= 0 && (x > 0 || y > 0); d--) {
      const vv = trace[d], k = x - y;
      let pk;
      if (k === -d || (k !== d && vv[off + k - 1] < vv[off + k + 1])) pk = k + 1; else pk = k - 1;
      const px = vv[off + pk], py = px - pk;
      while (x > px && y > py) { out.push("="); x--; y--; }
      if (d > 0) { if (x === px) { out.push("+"); y--; } else { out.push("-"); x--; } }
    }
    while (x > 0 && y > 0) { out.push("="); x--; y--; }
    while (x > 0) { out.push("-"); x--; }
    while (y > 0) { out.push("+"); y--; }
    return out.reverse();
  }

  function esc(s) { return (s || "").replace(/[&<>]/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;" }[c])); }

  // render ops to HTML, collapsing long unchanged runs
  function render(ops, context = 3) {
    const keep = new Array(ops.length).fill(false);
    ops.forEach((o, i) => {
      if (o.t !== "eq") for (let j = Math.max(0, i - context); j <= Math.min(ops.length - 1, i + context); j++) keep[j] = true;
    });
    let html = "", skipped = 0, changes = 0;
    ops.forEach((o, i) => {
      if (o.t !== "eq") changes++;
      if (!keep[i]) { skipped++; return; }
      if (skipped) { html += `<div class="skip">… ${skipped} unchanged line${skipped > 1 ? "s" : ""} …</div>`; skipped = 0; }
      const n = o.t === "del" ? o.a : o.b;
      html += `<div class="${o.t}"><i>${n}</i>${esc(o.text) || " "}</div>`;
    });
    if (skipped) html += `<div class="skip">… ${skipped} unchanged line${skipped > 1 ? "s" : ""} …</div>`;
    if (!changes) html = `<div class="skip">No differences.</div>`;
    return html;
  }
  return { diffLines, render, esc };
})();
