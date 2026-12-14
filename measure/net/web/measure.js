/* Spike: boot the net guest and expose a command channel (serial1, the
   image's vf-check-agent) as window.vf, for measure.py. No UI. */
(function () {
  "use strict";
  var q = new URLSearchParams(location.search);
  var kernel = q.get("k") || "vflab.bzImage";
  var enc = new TextEncoder(), buf = "", waiters = [], seq = 0;
  var t0 = performance.now();
  window.vf = { bootMs: null, error: null, csp: [] };
  document.addEventListener("securitypolicyviolation", function (e) { window.vf.csp.push(e.violatedDirective); });
  function waitFor(re, ms) {
    return new Promise(function (resolve, reject) {
      var timer = setTimeout(function () { reject(new Error("timeout waiting for " + re)); }, ms);
      function test() { var m = buf.match(re); if (m) { clearTimeout(timer); resolve(m); return true; } return false; }
      if (!test()) waiters.push(test);
    });
  }
  Promise.all([kernel, "vflab.cpio"].map(function (u) {
    return fetch(u).then(function (r) { if (!r.ok) throw new Error(u + " " + r.status); return r.arrayBuffer(); });
  })).then(function (b) {
    t0 = performance.now();
    var emu = new V86({
      wasm_path: "v86.wasm",
      memory_size: Number(q.get("mem") || 192) * 1024 * 1024,
      vga_memory_size: 2 * 1024 * 1024,
      bios: { url: "seabios.bin" }, vga_bios: { url: "vgabios.bin" },
      bzimage: { buffer: b[0] }, initrd: { buffer: b[1] },
      cmdline: "console=ttyS0 quiet",
      uart1: true, autostart: true,
      disable_keyboard: true, disable_mouse: true, disable_speaker: true
      /* no net_device and no relay: the guest has no network adapter */
    });
    window.vf.emu = emu;
    emu.add_listener("serial1-output-byte", function (c) {
      buf += String.fromCharCode(c);
      if (buf.length > 400000) buf = buf.slice(-200000);
      waiters = waiters.filter(function (w) { return !w(); });
    });
    return waitFor(/VF-READY/, 180000);
  }).then(function () {
    window.vf.bootMs = performance.now() - t0;
    document.getElementById("status").textContent = "Ready";
  }).catch(function (e) { window.vf.error = String(e); });

  window.vf.run = function (cmd, ms) {
    var id = "c" + (++seq);
    var line = "printf '@@%s\\n' B" + id + "; ( " + cmd + " ) 2>&1; printf '@@%s:%s\\n' E" + id + " $?\n";
    /* The check channel truncates long lines: send in chunks. */
    var bytes = enc.encode(line);
    for (var i = 0; i < bytes.length; i += 256) window.vf.emu.serial_send_bytes(1, bytes.slice(i, i + 256));
    var re = new RegExp("@@B" + id + "\\r?\\n([\\s\\S]*?)@@E" + id + ":(\\d+)");
    var t = performance.now();
    return waitFor(re, ms || 120000).then(function (m) {
      return { out: m[1].replace(/\r/g, ""), code: Number(m[2]), ms: Math.round(performance.now() - t) };
    });
  };
})();
