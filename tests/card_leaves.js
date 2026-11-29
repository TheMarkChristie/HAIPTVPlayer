// The card leaving the page (or changing channel) while a channel is still starting. The card's real script runs in a
// Node sandbox with a stand-in DOM, hass and players: nothing is fetched and nothing plays.
//
//     node tests/card_leaves.js [path to iptv-player-card.js]
"use strict";
const fs = require("fs");
const path = require("path");
const vm = require("vm");
const assert = require("assert");

const CARD = process.argv[2] || path.join(__dirname, "..", "custom_components", "iptv_player", "www", "iptv-player-card.js");
const SOURCE = fs.readFileSync(CARD, "utf8");

const settle = () => new Promise((resolve) => setImmediate(resolve));
function deferred() {
  let resolve, reject;
  const promise = new Promise((a, b) => { resolve = a; reject = b; });
  return { promise, resolve, reject };
}

function element() {
  const found = new Map();
  return {
    textContent: "", className: "", hidden: false, dataset: {}, style: {},
    querySelector(sel) { if (!found.has(sel)) found.set(sel, element()); return found.get(sel); },
    querySelectorAll() { return []; },
    prepend() {}, remove() {},
  };
}

// one page: its own copy of the card script, a clock that only moves when told to, and a record of what happened
function world({ kind = "hls", libsLoaded = true } = {}) {
  const log = { calls: [], released: [], players: [], plays: 0 };
  const timers = new Map();
  let timerId = 0;
  const lib = deferred();
  let Card = null;

  function Hls() {
    const p = { kind: "hls", url: null, destroyed: false, handlers: {} };
    log.players.push(p);
    return Object.assign(this, {
      on: (event, fn) => { p.handlers[event] = fn; },
      loadSource: (url) => { p.url = url; }, attachMedia: () => {}, recoverMediaError: () => {},
      destroy: () => { p.destroyed = true; },
    });
  }
  Hls.isSupported = () => true;
  Hls.Events = { ERROR: "error" };
  Hls.ErrorTypes = { MEDIA_ERROR: "mediaError" };
  const mpegts = {
    isSupported: () => true, getFeatureList: () => ({ mseLivePlayback: true }),
    Events: { ERROR: "error" }, ErrorTypes: { MEDIA_ERROR: "MediaError" },
    createPlayer: (source) => {
      const p = { kind: "mpegts", url: source.url, destroyed: false, handlers: {} };
      log.players.push(p);
      return { on: (event, fn) => { p.handlers[event] = fn; }, attachMediaElement() {}, load() {}, pause() {}, unload() {},
        detachMediaElement() {}, destroy: () => { p.destroyed = true; } };
    },
  };

  const registry = new Map([["home-assistant", class {}]]);
  const sandbox = {
    console,
    HTMLElement: class {
      constructor() { this.isConnected = true; }
      attachShadow() { this.shadowRoot = element(); return this.shadowRoot; }
    },
    customElements: { get: (n) => registry.get(n), define: (n, c) => { registry.set(n, c); Card = c; } },
    navigator: { userAgent: "test" },
    localStorage: { getItem: () => null, setItem: () => {} },
    document: { createElement: () => element() },
    setTimeout: (fn, ms) => { timers.set(++timerId, { fn, ms }); return timerId; },
    clearTimeout: (id) => { timers.delete(id); },
    setInterval: () => 0, clearInterval: () => {},
    // the player libraries as the card loads them: fetched, then run so that each sets its global
    fetch: () => lib.promise.then((src) => ({ ok: true, text: async () => src })),
    __libs: { Hls, mpegts },
  };
  sandbox.window = sandbox;
  vm.createContext(sandbox);
  if (libsLoaded) Object.assign(sandbox, { Hls, mpegts });
  vm.runInContext(SOURCE, sandbox, { filename: CARD });

  const card = new Card();
  card._video = { canPlayType: () => "", play: async () => { log.plays += 1; }, pause() {}, removeAttribute() {}, load() {} };
  card._data = { channels: ["101", "102"].map((key) => ({ uid: `E:${key}`, entry_id: "E", key, name: `Channel ${key}` })) };
  const streams = [];
  card._hass = {
    callWS: (msg) => {
      log.calls.push(msg.type);
      if (msg.type === "iptv_player/release") { log.released.push(msg.token); return Promise.resolve(); }
      const d = deferred();
      const token = `t${streams.length + 1}-${msg.key}`;
      streams.push({ key: msg.key, ...d, answer: () => d.resolve({ token, url: `/hls/${msg.key}`, kind }) });
      return d.promise;
    },
  };

  return {
    card, log, streams, timers,
    asked: () => log.calls.filter((t) => t === "iptv_player/stream").length,
    leave: () => { card.isConnected = false; card.disconnectedCallback(); },
    runRetry: async () => {
      for (const [id, t] of [...timers]) if (t.ms === 1500 || t.ms === 3000) { timers.delete(id); t.fn(); }
      await settle();
    },
    libArrives: async (name) => { lib.resolve(`this.${name === "hls" ? "Hls" : "mpegts"} = this.__libs.${name === "hls" ? "Hls" : "mpegts"};`); await settle(); await settle(); },
    live: () => log.players.filter((p) => !p.destroyed),
    veil: () => card.shadowRoot.querySelector(".veil"),
  };
}

async function playing(w, uid = "E:101") {
  w.card._play(uid);
  await settle();
  w.streams[w.streams.length - 1].answer();
  await settle();
}

const fatal = (player) => player.handlers.error("error", { fatal: true, type: "networkError", details: "levelLoadError", response: { code: 404 } });

const tests = {
  async "a channel that starts while the card is on the page plays"() {
    const w = world();
    await playing(w);
    assert.strictEqual(w.live().length, 1);
    assert.strictEqual(w.live()[0].url, "/hls/101");
    assert.strictEqual(w.log.plays, 1);
    assert.deepStrictEqual(w.log.released, []);
  },

  async "leaving before the stream is answered attaches nothing and gives the connection back"() {
    for (const kind of ["hls", "raw"]) {
      const w = world({ kind });
      w.card._play("E:101");
      await settle();
      w.leave();
      w.streams[0].answer();
      await settle();
      assert.strictEqual(w.log.players.length, 0, `${kind}: a player was made after the card left`);
      assert.strictEqual(w.log.plays, 0, `${kind}: play() was called after the card left`);
      assert.deepStrictEqual(w.log.released, ["t1-101"], kind);
    }
  },

  async "leaving while the player library is downloading attaches nothing"() {
    for (const [kind, name] of [["hls", "hls"], ["raw", "mpegts"]]) {
      const w = world({ kind, libsLoaded: false });
      await playing(w);
      w.leave();
      await w.libArrives(name);
      assert.strictEqual(w.log.players.length, 0, `${kind}: a player was made after the card left`);
      assert.strictEqual(w.log.plays, 0, `${kind}: play() was called after the card left`);
      assert.deepStrictEqual(w.log.released, ["t1-101"], kind);
    }
  },

  async "leaving while a retry is waiting does not open the channel again"() {
    const w = world();
    await playing(w);
    fatal(w.live()[0]);
    w.leave();
    await w.runRetry();
    assert.strictEqual(w.asked(), 1, "the card asked for the stream again after it left");
    assert.strictEqual(w.live().length, 0);
  },

  async "a waiting retry still opens the channel while the card stays"() {
    const w = world();
    await playing(w);
    fatal(w.live()[0]);
    await w.runRetry();
    assert.strictEqual(w.asked(), 2);
    w.streams[1].answer();
    await settle();
    assert.strictEqual(w.live().length, 1);
    assert.deepStrictEqual(w.log.released, ["t1-101"]);
  },

  async "a retry left over from the last channel does not stop the new one"() {
    const w = world();
    await playing(w, "E:101");
    fatal(w.live()[0]);
    await playing(w, "E:102");
    await w.runRetry();
    assert.strictEqual(w.asked(), 2);
    assert.deepStrictEqual(w.live().map((p) => p.url), ["/hls/102"]);
  },

  async "the same channel chosen twice while it starts keeps one session"() {
    const w = world();
    w.card._play("E:101");
    w.card._play("E:101");
    await settle();
    w.streams[0].answer();
    w.streams[1].answer();
    await settle();
    assert.strictEqual(w.log.players.length, 1);
    assert.deepStrictEqual(w.log.released, ["t1-101"]);
  },

  async "an old channel's player library arriving late does not take over the new one"() {
    const w = world({ libsLoaded: false });
    await playing(w, "E:101");
    await playing(w, "E:102");
    await w.libArrives("hls");
    assert.deepStrictEqual(w.log.players.map((p) => p.url), ["/hls/102"]);
  },

  async "a card put back after leaving mid-start does not show Starting for ever"() {
    const w = world();
    w.card._play("E:101");
    await settle();
    assert.strictEqual(w.veil().querySelector(".big").textContent, "Starting");
    w.leave();
    w.streams[0].answer();
    await settle();
    assert.strictEqual(w.veil().querySelector(".big").textContent, "Choose a channel to watch");
  },

  async "a refusal that arrives after the card left changes nothing"() {
    const w = world();
    w.card._play("E:101");
    await settle();
    w.leave();
    w.streams[0].reject({ code: "busy", message: "busy" });
    await settle();
    assert.strictEqual(w.veil().querySelector(".big").textContent, "Choose a channel to watch");
  },
};

(async () => {
  let failed = 0;
  for (const [name, test] of Object.entries(tests)) {
    try { await test(); console.log(`ok   ${name}`); } catch (e) { failed += 1; console.log(`FAIL ${name}: ${e.message.split("\n")[0]}`); }
  }
  console.log(`${Object.keys(tests).length - failed} passed, ${failed} failed`);
  process.exit(failed ? 1 : 0);
})();
