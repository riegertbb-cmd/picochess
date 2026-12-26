// Runs game-keys.js with a page that is only made up here.
// Called by tests/test_game_keys.py: node game_keys_test.js <game-keys.js>
// Copyright (C) 2026 riegertbb-cmd and PicoChess contributors.
// This file is part of PicoChess and is licensed under the GNU General Public
// License, version 3 or (at your option) any later version. See LICENSE.
'use strict';
const assert = require('assert');
const fs = require('fs');

const source = fs.readFileSync(process.argv[2], 'utf8');

class Element {
    constructor(page, tag) {
        Object.assign(this, { page, tag, childNodes: [], className: '', textContent: '', attributes: {}, dataset: {}, listeners: {} });
    }
    appendChild(child) { child.parent = this; this.childNodes.push(child); return child; }
    remove() { this.parent.childNodes.splice(this.parent.childNodes.indexOf(this), 1); this.parent = null; }
    setAttribute(name, value) { this.attributes[name] = value; }
    getAttribute(name) { return this.attributes[name]; }
    addEventListener(name, then) { (this.listeners[name] = this.listeners[name] || []).push(then); }
    focus() { this.page.document.activeElement = this; }
    all() { return this.childNodes.reduce((found, child) => found.concat(child, child.all()), []); }
    querySelectorAll() { return this.all().filter((one) => one.tag === 'button' && !one.disabled); }
    /** An event goes up through the page as in a browser. */
    fire(name, more) {
        const event = Object.assign({ target: this, preventDefault() {}, stopPropagation() { this.stopped = true; } }, more);
        for (let at = this; at && !event.stopped; at = at.parent) { (at.listeners[name] || []).forEach((then) => then(event)); }
        return event;
    }
    click() { return this.fire('click'); }
}

function open(info) {
    const page = { now: 1000, sent: [], opened: [], closed: 0, timers: [] };
    const body = new Element(page, 'body');
    const ids = {};
    page.document = {
        body, activeElement: body, contains: () => true, createElement: (tag) => new Element(page, tag),
        getElementById: (id) => ids[id] || body.all().find((one) => one.id === id) || null,
        querySelectorAll: () => []
    };
    ['newGameBtn', 'drawBtn', 'resignBtn', 'flipOrientationBtn'].forEach((id) => { ids[id] = new Element(page, 'button'); });
    ids.flipOrientationBtn.addEventListener('click', () => {
        const state = page.window.chessground1.state;
        state.orientation = state.orientation === 'white' ? 'black' : 'white';
    });
    page.window = {
        _picoSystemInfo: info, location: { href: '' }, chessground1: { state: { orientation: 'white' } },
        picoOverlay: { close() { page.closed++; }, openAt(id) { page.opened.push(id); } }
    };
    new Function('window', 'document', 'performance', 'fetch', 'setTimeout', 'clearTimeout', source)(
        page.window, page.document, { now: () => page.now },
        (address, options) => { page.sent.push(address + ' ' + options.body); return Promise.resolve(); },
        (then) => page.timers.push(then), () => {}
    );
    page.ids = ids;
    page.window.PicoGame.refresh();
    page.dialog = () => body.childNodes.find((one) => one.className === 'gk-ask');
    page.words = () => page.dialog().all().map((one) => one.textContent).filter(Boolean);
    page.key = (word) => page.dialog().all().find((one) => one.tag === 'button' &&
        [one].concat(one.all()).some((part) => part.textContent === word));
    /** Presses a key of the dialog as a person does who has read it. */
    page.press = async (word) => {
        page.now += 1000;
        assert(page.key(word), word + ' is not among ' + page.words());
        page.key(word).click();
        await new Promise((then) => setImmediate(then));
    };
    return page;
}

const playing = (more) => Object.assign({ interaction_mode: 'normal', game_started: true }, more);
const lichess = (game) => playing({ interaction_mode: 'remote', lichess: { enabled: true, game } });

const tests = {
    async 'nothing ends a game without a question'() {
        for (const key of ['resignBtn', 'drawBtn', 'newGameBtn']) {
            const page = open(playing());
            page.ids[key].click();
            assert(page.dialog(), key);
            assert.deepStrictEqual(page.sent, [], key);
            await page.press(key === 'newGameBtn' ? 'play.cancel' : 'play.go_on');
            assert.strictEqual(page.dialog(), undefined);
            assert.deepStrictEqual(page.sent, [], key);
        }
    },

    async 'a double tap does not answer the question'() {
        const page = open(playing());
        page.ids.resignBtn.click();
        page.now += 200;
        page.key('game.resign').click();
        page.dialog().click();
        assert(page.dialog());
        await page.press('game.resign');
        assert.deepStrictEqual(page.sent, ['/channel action=resign_game']);
        assert.strictEqual(page.closed, 1, 'the menu may be open below');
    },

    async 'the safe answer has the focus, Escape and a tap beside it mean it'() {
        const page = open(playing());
        page.ids.resignBtn.click();
        assert.strictEqual(page.document.activeElement, page.key('play.go_on'));
        assert(page.document.activeElement.fire('keydown', { key: 'e' }).stopped, 'the page would take it for a move');
        page.document.activeElement.fire('keydown', { key: 'Escape' });
        assert.strictEqual(page.dialog(), undefined);
        page.ids.resignBtn.click();
        page.now += 1000;
        page.dialog().click();
        await new Promise((then) => setImmediate(then));
        assert.strictEqual(page.dialog(), undefined);
        assert.deepStrictEqual(page.sent, []);
    },

    async 'Tab stays inside the question'() {
        const page = open(playing());
        page.ids.resignBtn.click();
        const seen = [0, 1, 2].map(() => { page.dialog().fire('keydown', { key: 'Tab' }); return page.document.activeElement.textContent; });
        assert.deepStrictEqual(seen, ['game.resign', 'play.go_on', 'game.resign']);
    },

    async 'the colour of a new game'() {
        const page = open(playing({ engine_name: 'Stockfish', time_label: '15+10' }));
        page.ids.newGameBtn.click();
        assert(page.words().includes('play.ends_running') && page.words().includes('Stockfish') && page.words().includes('15+10'));
        await page.press('play.start');
        assert.strictEqual(page.window.chessground1.state.orientation, 'white');
        page.ids.newGameBtn.click();
        await page.press('common.black');
        await page.press('play.start');
        assert.strictEqual(page.window.chessground1.state.orientation, 'black');
        const drawn = Math.random;
        try {
            for (const chance of [0.2, 0.8]) {
                Math.random = () => chance;
                page.ids.newGameBtn.click();
                await page.press('play.random');
                await page.press('play.start');
            }
        } finally { Math.random = drawn; }
        assert.deepStrictEqual(page.sent.map((one) => one.split('side=')[1]), ['white', 'black', 'white', 'black']);
        page.ids.newGameBtn.click();
        page.dialog().all().find((one) => one.className === 'gk-change').click();
        assert.deepStrictEqual([page.dialog(), page.opened[0]], [undefined, 'ovl-engine']);
    },

    async 'without an engine there is no colour to choose'() {
        const page = open(playing({ interaction_mode: 'analysis' }));
        page.ids.newGameBtn.click();
        assert(!page.words().includes('play.your_colour'));
        await page.press('play.start');
        assert.deepStrictEqual(page.sent, ['/channel action=new_game']);
    },

    async 'two people at the board: who resigns, and an agreed draw'() {
        const page = open(playing({ interaction_mode: 'kibitz' }));
        page.ids.resignBtn.click();
        await page.press('play.white_resigns');
        page.ids.resignBtn.click();
        await page.press('play.black_resigns');
        page.ids.drawBtn.click();
        assert(page.words().includes('play.draw_agreed'));
        await page.press('game.draw');
        assert.deepStrictEqual(page.sent, [
            '/channel action=game_end&result=black', '/channel action=game_end&result=white', '/channel action=offer_draw'
        ]);
    },

    async 'Lichess decides about its games'() {
        const page = open(lichess({ moves: 0 }));
        page.ids.resignBtn.click();
        assert(page.words().includes('play.abort_question'));
        await page.press('play.abort');
        page.window._picoSystemInfo = lichess({ moves: 2 });
        page.ids.resignBtn.click();
        await page.press('game.resign');
        page.ids.drawBtn.click();
        assert(page.words().includes('play.draw_player'));
        await page.press('play.offer_draw');
        assert.deepStrictEqual(page.sent, [
            '/lichess/action action=abort', '/lichess/action action=resign', '/channel action=offer_draw'
        ]);
        page.ids.newGameBtn.click();
        await page.press('play.to_lichess');
        assert.strictEqual(page.window.location.href, '/lichess');
    },

    async 'an app has its games for itself'() {
        const page = open(playing({ appboard: { enabled: true } }));
        assert(page.ids.drawBtn.disabled && page.ids.resignBtn.disabled);
        page.ids.newGameBtn.click();
        await page.press('play.to_app');
        assert.strictEqual(page.window.location.href, '/appboard');
        assert.deepStrictEqual(page.sent, []);
    },

    'the keys work only when there is something to end'() {
        const cases = [
            [{}, false, false], [playing(), true, true], [playing({ game_started: false }), false, false],
            [playing({ interaction_mode: 'ponder' }), false, false], [playing({ interaction_mode: 'pgnreplay' }), false, false],
            [lichess(null), false, false], [lichess({ moves: 4 }), true, true], [lichess({ moves: 4, finished: true }), false, false],
            [lichess({ moves: 4, own_draw_offer: true }), true, false]
        ];
        cases.forEach(([info, end, draw]) => {
            const page = open(info);
            assert.deepStrictEqual([!page.ids.resignBtn.disabled, !page.ids.drawBtn.disabled], [end, draw], JSON.stringify(info));
        });
    },

    async 'a question whose game has ended meanwhile goes away'() {
        const page = open(playing());
        page.ids.resignBtn.click();
        page.window._picoSystemInfo = playing({ game_started: false });
        page.window.PicoGame.refresh();
        assert.strictEqual(page.dialog(), undefined);
        page.ids.newGameBtn.click();
        page.window.PicoGame.refresh();
        assert(page.dialog(), 'a new game can begin at any time');
    },

    async 'a result set by hand asks as well'() {
        const page = open(playing());
        page.window.PicoGame.setResult('white', 'White wins');
        assert.deepStrictEqual(page.sent, []);
        await page.press('White wins');
        assert.deepStrictEqual(page.sent, ['/channel action=game_end&result=white']);
    },

    'the answer to a draw offer is shown for a moment'() {
        const page = open(playing());
        page.window.PicoGame.setWords({ 'play.draw_refused': 'No <b>draw</b>' });
        page.window.PicoGame.drawRefused();
        assert.strictEqual(page.document.getElementById('gk-toast').textContent, 'No <b>draw</b>');
        page.timers.forEach((then) => then());
        assert.strictEqual(page.document.getElementById('gk-toast'), null);
    }
};

(async function () {
    for (const [name, test] of Object.entries(tests)) {
        try { await test(); } catch (error) { console.error(name + '\n' + error.stack); process.exitCode = 1; }
    }
}());
