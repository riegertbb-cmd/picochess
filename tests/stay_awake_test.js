// Copyright (C) 2026 riegertbb-cmd and PicoChess contributors.
// This file is part of PicoChess and is licensed under the GNU General Public
// License, version 3 or (at your option) any later version. See LICENSE.
//
// Runs stay-awake.js with a pretended browser. Called by tests/test_stay_awake.py with the path of the script.
'use strict';

const assert = require('assert');
const source = require('fs').readFileSync(process.argv[2], 'utf8');

const FIREFOX = 'Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:150.0) Gecko/20100101 Firefox/150.0';
const CHROME = 'Mozilla/5.0 (Linux; Android 16) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/150.0.0.0 Mobile Safari/537.36';
const IPAD_FIREFOX = 'Mozilla/5.0 (iPad; CPU OS 26_0 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) FxiOS/150.0 Mobile/15E148 Safari/605.1.15';

function open(options) {
    const page = Object.assign({ host: 'picochess', agent: FIREFOX, saved: {}, now: 1e6, looks: [], listeners: {}, videos: [],
        locks: [], playing: true, mayPlay: true, lock: false }, options);
    const document = {
        hidden: false,
        body: { appendChild() {} },
        addEventListener: (name, then) => { (page.listeners[name] = page.listeners[name] || []).push(then); },
        createElement: (kind) => kind === 'canvas'
            ? { getContext: () => ({ fillRect() {} }), captureStream: () => ({ getTracks: () => [{ stop() {} }] }) }
            : { style: {}, setAttribute() {}, pause() {}, remove() { this.gone = true; },
                play() {
                    if (!page.mayPlay) { return Promise.reject(new Error('NotAllowedError')); }
                    page.videos.push(this);
                    return Promise.resolve();
                } }
    };
    page.document = document;
    page.window = {
        location: { hostname: page.host },
        localStorage: { getItem: (key) => page.saved[key] || null, setItem: (key, value) => { page.saved[key] = value; } },
        HTMLCanvasElement: { prototype: { captureStream() {} } },
        fenHash: { last: { fen: 'a' } },
        PicoGame: { canEnd: () => page.playing }
    };
    const navigator = { userAgent: page.agent };
    if (page.lock) {
        navigator.wakeLock = { request: () => {
            const lock = { addEventListener: (name, then) => { lock.gone = then; }, release() { lock.released = true; } };
            page.locks.push(lock);
            return Promise.resolve(lock);
        } };
    }
    new Function('window', 'document', 'navigator', 'Date', 'setInterval', 'clearInterval', 'setTimeout', source)(
        page.window, document, navigator, { now: () => page.now },
        (then, time) => { if (time > 1000) { page.looks.push(then); } return 1; }, () => {}, (then) => then());
    page.awake = page.window.PicoAwake;
    page.does = async (name) => { (page.listeners[name] || []).forEach((then) => then()); await new Promise(setImmediate); };
    page.look = async (time) => { page.now += time || 0; page.looks.forEach((then) => then()); await new Promise(setImmediate); };
    page.plays = () => page.videos.filter((video) => !video.gone).length;
    return page;
}

const tests = {
    async 'a small video keeps the screen on, only while a game is running'() {
        for (const agent of [FIREFOX, CHROME]) {
            const page = open({ agent, playing: false });
            await page.look();
            assert.strictEqual(page.plays(), 0);
            page.playing = true;
            await page.look();
            await page.look();
            assert.deepStrictEqual([page.plays(), page.videos.length, page.awake.isHolding()], [1, 1, true]);
            page.playing = false;
            await page.look();
            assert.deepStrictEqual([page.plays(), page.awake.isHolding()], [0, false]);
        }
    },

    async 'it can be switched off, and the browser remembers'() {
        const page = open();
        await page.look();
        page.awake.toggle();
        assert.deepStrictEqual([page.plays(), page.awake.isWanted()], [0, false]);
        const again = open({ saved: page.saved });
        await again.look();
        assert.strictEqual(again.plays(), 0);
        again.awake.toggle();
        await again.look();
        assert.strictEqual(again.plays(), 1);
    },

    async 'a game that was left alone lets the screen go dark, a move or a touch counts'() {
        const page = open();
        const half = 40 * 60 * 1000;
        await page.look();
        await page.look(half);
        page.window.fenHash.last = { fen: 'b' };
        await page.look();
        await page.look(half);
        assert.strictEqual(page.plays(), 1);
        await page.does('pointerdown');
        await page.look(half);
        assert.strictEqual(page.plays(), 1);
        await page.look(half);
        assert.strictEqual(page.plays(), 0);
        await page.does('pointerdown');
        await page.does('pointerup');
        assert.strictEqual(page.plays(), 1);
    },

    async 'nothing is held for a page that is not seen'() {
        const page = open();
        await page.look();
        page.document.hidden = true;
        await page.does('visibilitychange');
        assert.strictEqual(page.plays(), 0);
        page.document.hidden = false;
        await page.does('visibilitychange');
        assert.strictEqual(page.plays(), 1);
    },

    async 'a browser that wants a touch first gets it later'() {
        const page = open({ mayPlay: false });
        await page.look();
        assert.strictEqual(page.awake.isHolding(), false);
        page.mayPlay = true;
        await page.does('pointerup');
        assert.strictEqual(page.awake.isHolding(), true);
    },

    async 'with HTTPS the way that was made for it is taken, also again after the browser took it back'() {
        const page = open({ lock: true, agent: IPAD_FIREFOX });
        await page.look();
        assert.deepStrictEqual([page.locks.length, page.plays(), page.awake.isPossible()], [1, 0, true]);
        page.locks[0].gone();
        await page.look();
        assert.strictEqual(page.locks.length, 2);
        page.playing = false;
        await page.look();
        assert.strictEqual(page.locks[1].released, true);
    },

    async 'an iPad without HTTPS is told, and the display of the chess computer is left alone'() {
        const ipad = open({ agent: IPAD_FIREFOX });
        await ipad.look();
        assert.deepStrictEqual([ipad.awake.isPossible(), ipad.plays(), ipad.looks.length], [false, 0, 0]);
        const here = open({ host: '127.0.0.1', agent: CHROME, lock: true });
        await here.look();
        assert.deepStrictEqual([here.awake.isRemote(), here.locks.length, here.looks.length], [false, 0, 0]);
    }
};

(async function () {
    for (const [name, test] of Object.entries(tests)) {
        try {
            await test();
        } catch (error) {
            console.error('FAILED: ' + name);
            console.error(error);
            process.exitCode = 1;
        }
    }
}());
