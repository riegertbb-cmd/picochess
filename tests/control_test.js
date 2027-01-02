// Runs control.js with a page that is only made up here: who watches, who asks, who answers.
// Called by tests/test_gamecontrol.py: node control_test.js <control.js>
// Copyright (C) 2026 riegertbb-cmd and PicoChess contributors.
// Copyright (C) 2026 Andreas Rieger and Claude (AI by Anthropic)
// This file is part of PicoChess and is licensed under the GNU General Public
// License, version 3 or (at your option) any later version. See LICENSE.
'use strict';
const assert = require('assert');
const source = require('fs').readFileSync(process.argv[2], 'utf8');
const settled = () => new Promise((then) => setTimeout(then, 1));

function element(tag, page) {
    return {
        tag, children: [], dataset: {}, hidden: false, text: '', listeners: {}, className: '', value: '',
        classList: { toggle() {} },
        get textContent() { return this.text + this.children.map((one) => one.textContent).join('|'); },
        set textContent(text) { this.text = text; this.children = []; },
        appendChild(child) { this.children.push(child); return child; },
        insertBefore(child) { this.children.unshift(child); page.strip = child; },
        before(child) { page.strip = child; },
        querySelector(name) {
            for (const one of this.children) {
                if (('.' + one.className) === name) { return one; }
                const found = one.querySelector(name);
                if (found) { return found; }
            }
            return null;
        },
        setAttribute() {}, addEventListener(name, then) { this.listeners[name] = then; }
    };
}

/** A page with this status. ``host`` is where it is open: the display is localhost. */
function open(status, host) {
    const page = { now: 1000, sent: [], said: [], asked: [], marks: {}, listeners: {}, told: 0, drawn: 0, back: 0, reply: {}, status };
    page.document = {
        body: { classList: { toggle(name, on) { page.marks[name] = on; } } },
        createElement: (tag) => element(tag, page), getElementById: () => element('div', page),
        querySelector: () => page.classic ? null : (page.ivory = page.ivory || element('div', page)),
        addEventListener: (name, then) => { page.listeners[name] = then; }, dispatchEvent() { page.told++; }
    };
    page.window = {
        location: { hostname: host || 'picochess' }, chessground1: {},
        updateChessGround: () => { page.drawn++; }, goToDGTFen: () => { page.back++; },
        PicoGame: { say: (text) => page.said.push(text), refresh() {}, newGame: () => { page.begins = true; } },
        PicoSound: { playedHere: (now) => { page.speaks = now; } },
        PicoLichess: { isOn: () => Boolean(page.lichess) },
        PicoAsk: (options) => { page.asked.push(options); return new Promise((then) => { page.answer = then; }); },
        jQuery: () => ({ ajaxError(then) { page.fails = then; } })
    };
    page.fetch = (address, options) => {
        if (!options.method) { return Promise.resolve({ ok: true, json: () => Promise.resolve(page.status) }); }
        page.sent.push(Object.fromEntries(options.body));
        return Promise.resolve({ json: () => Promise.resolve(page.reply) });
    };
    new Function('window', 'document', 'fetch', 'performance', 'setInterval', 'CustomEvent', source)(
        page.window, page.document, page.fetch, { now: () => page.now }, (then) => { page.tick = then; }, function () {});
    page.control = page.window.PicoControl;
    page.listeners.DOMContentLoaded();
    page.control.setWords({ 'control.watch_user': '{name} plays', 'control.happens': 'in {time}', 'control.left': 'left {time}', 'control.asked_take': '{name} asks', 'control.own_text': '{name} {time}' });
    page.control.news(status);
    page.keys = () => page.strip.children[0].children.filter((one) => one.tag === 'button').map((one) => one.textContent);
    page.press = (word) => {
        page.now += 1000;
        page.strip.children[0].children.find((one) => one.tag === 'button' && one.textContent === word).listeners.click();
    };
    page.words = () => page.strip && !page.strip.hidden ? page.strip.children[0].children[0].textContent : '';
    return page;
}
const WATCHES = { runs: true, watches: true, offer: 'take', board: false, player: '', why_not: '', where: 'device' };
const ANNA = Object.assign({}, WATCHES, { offer: 'own', player: 'Anna' });
const PLAYS = { runs: true, watches: false, offer: '', board: false };

const tests = {
    async 'who plays sees nothing of it'() {
        const page = open(PLAYS);
        assert.strictEqual(page.words(), '');
        assert.strictEqual(page.control.watches(), false);
        assert.deepStrictEqual(page.marks, { 'ct-strip-on': false, 'ct-watches': false });
    },
    async 'who watches reads who plays'() {
        for (const [status, words, keys] of [
            [WATCHES, 'watch_device', ['take']],
            [Object.assign({}, WATCHES, { where: 'board', board: true }), 'watch_board', ['take_board']],
            [ANNA, 'Anna plays', ['own']],
            [Object.assign({}, ANNA, { offer: 'here' }), 'elsewhere', ['here']],
            [Object.assign({}, WATCHES, { runs: false, offer: '' }), 'held', []]
        ]) {
            const page = open(status);
            assert.deepStrictEqual([page.words(), page.keys()], [words, keys]);
            assert(page.control.watches());
        }
    },
    async 'the pieces can no longer be moved, and can be again'() {
        const page = open(PLAYS);
        page.control.news(WATCHES);
        page.control.news(Object.assign({}, WATCHES, { why_not: 'busy' }));
        assert.strictEqual(page.drawn, 1);
        page.control.news(PLAYS);
        assert.strictEqual(page.drawn, 2);
    },
    async 'asks for the game of a guest'() {
        const page = open(WATCHES);
        page.reply = { success: true, status: Object.assign({}, WATCHES, { asking: { left: 60 } }) };
        page.press('take');
        await settled();
        assert.deepStrictEqual(page.sent, [{ do: 'ask' }]);
        assert.strictEqual(page.words(), 'askingleft 1:00');
        page.now += 5000;
        page.tick();
        assert.strictEqual(page.words(), 'askingleft 0:55');
        page.now += 90000;
        page.tick();
        assert.strictEqual(page.words(), 'askingleft 0:00');
        page.press('play.cancel');
        assert.deepStrictEqual(page.sent[1], { do: 'cancel' });
    },
    async 'a question before the game of a user is ended'() {
        const page = open(ANNA);
        page.press('own');
        assert.strictEqual(page.asked[0].text, 'Anna one_minute');
        page.answer('');
        await settled();
        assert.deepStrictEqual(page.sent, []);
        page.press('own');
        page.answer('ask');
        await settled();
        assert.deepStrictEqual(page.sent, [{ do: 'ask' }]);
        const board = open(Object.assign({}, ANNA, { board: true }));
        board.press('own');
        assert.strictEqual(board.asked[0].text, 'Anna five_minutes');
    },
    async 'why nobody can be asked now'() {
        const page = open(Object.assign({}, WATCHES, { why_not: 'quiet' }));
        page.press('take');
        assert.deepStrictEqual([page.said, page.sent], [['quiet'], []]);
    },
    async 'who plays answers'() {
        for (const answer of ['yes', 'no', 'never']) {
            const page = open(Object.assign({}, PLAYS, { asked: { left: 60, kind: 'take', name: 'Ben' } }));
            assert.strictEqual(page.words(), 'Ben asks' + 'in 1:00');
            assert.deepStrictEqual(page.keys(), ['yes', 'no', 'never']);
            page.press(answer);
            assert.deepStrictEqual(page.sent, [{ do: answer }]);
        }
    },
    async 'a tap that was meant for something else does not answer'() {
        const page = open(Object.assign({}, PLAYS, { asked: { left: 60, kind: 'take', name: '' } }));
        page.strip.children[0].children.find((one) => one.textContent === 'yes').listeners.click();
        assert.deepStrictEqual(page.sent, []);
    },
    async 'who touches the page is still there, and says so once'() {
        const page = open(Object.assign({}, PLAYS, { asked: { left: 60, kind: 'own', name: 'Ben' } }));
        page.listeners.pointerdown({ target: { closest: () => ({}) } });
        assert.deepStrictEqual(page.sent, []);
        page.listeners.pointerdown({ target: { closest: () => null } });
        page.listeners.pointerdown({ target: { closest: () => null } });
        assert.deepStrictEqual(page.sent, [{ do: 'here' }]);
        page.control.news(PLAYS);
        page.listeners.pointerdown({ target: { closest: () => null } });
        assert.strictEqual(page.sent.length, 1);
    },
    async 'the same user at the display'() {
        assert.deepStrictEqual(open(ANNA).keys(), ['own']);
        const page = open(ANNA, 'localhost');
        assert.deepStrictEqual(page.keys(), ['own', 'mine']);
        page.press('mine');
        page.asked[0].field.value = 'secret';
        page.answer('go');
        await settled();
        assert.deepStrictEqual(page.sent, [{ do: 'mine', password: 'secret' }]);
    },
    async 'an interrupted game'() {
        const parked = { runs: false, watches: false, offer: '', board: false, parked: [{ kennung: 'aaaaaaaa', name: 'Anna' }] };
        const page = open(parked);
        assert.deepStrictEqual(page.keys(), ['resume', 'drop']);
        page.press('resume');
        page.press('drop');
        assert.strictEqual(page.sent.length, 1);  // a question first
        page.answer('drop');
        await settled();
        assert.deepStrictEqual(page.sent, [{ do: 'resume' }, { do: 'drop' }]);
        const display = open(parked, 'localhost');
        assert.strictEqual(display.words(), '');  // everybody uses it: only in the question for a new game
        const rows = [];
        display.control.addRows({}, (_body, label, then) => { rows.push([label, then]); return {}; });
        rows[0][1]();
        display.asked[0].field.value = 'secret';
        display.answer('go');
        await settled();
        assert.deepStrictEqual(display.sent, [{ do: 'resume', password: 'secret', kennung: 'aaaaaaaa' }]);
    },
    async 'refused by the server: the board shows again how things stand'() {
        const page = open(PLAYS);
        page.status = WATCHES;
        page.fails({}, { getResponseHeader: () => null });
        assert.deepStrictEqual(page.said, []);
        page.fails({}, { getResponseHeader: () => 'other' });
        await settled();
        assert.deepStrictEqual([page.said, page.back, page.control.watches()], [['refused_here'], 1, true]);
        page.fails({}, { getResponseHeader: () => 'over' });
        assert.strictEqual(page.said.pop(), 'refused_over');
        assert.strictEqual(page.control.refused({ headers: new Map() }), false);
        assert.strictEqual(page.control.refused(undefined), false);
    },
    async 'what came of a request'() {
        const page = open(PLAYS);
        page.control.say('granted');
        assert.strictEqual(page.begins, undefined);
        page.control.say('begin');
        assert.deepStrictEqual([page.said, page.begins], [['granted', 'begin'], true]);
    },
    async 'Lichess has a page of its own'() {
        const page = open(WATCHES);
        page.lichess = true;
        page.tick();
        assert.strictEqual(page.words(), '');
    }
};

(async () => {
    let failed = 0;
    for (const [name, test] of Object.entries(tests)) {
        try { await test(); } catch (error) { failed++; console.error(name + '\n' + error.stack); }
    }
    process.exit(failed ? 1 : 0);
})();
