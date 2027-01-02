// Runs page-sound.js with a browser that is only made up here.
// Called by tests/test_page_sound.py: node page_sound_test.js <page-sound.js> <words as JSON>
// Copyright (C) 2026 riegertbb-cmd and PicoChess contributors.
// This file is part of PicoChess and is licensed under the GNU General Public
// License, version 3 or (at your option) any later version. See LICENSE.
'use strict';
const assert = require('assert');
const fs = require('fs');

const source = fs.readFileSync(process.argv[2], 'utf8');
const words = JSON.parse(process.argv[3]);
const settle = () => new Promise((resolve) => setImmediate(resolve));

function open(options) {
    const page = Object.assign({ host: 'picochess', allowed: false, saved: {}, now: 100000, timers: [], elements: [],
        spoken: [], sent: [], listeners: {}, muted: true, news: 0, again: [] }, options);
    class FakeAudio {
        constructor() { this.heard = []; page.elements.push(this); }
        play() {
            this.heard.push(this.src);
            if (page.stuck) { return new Promise(() => {}); }
            return page.allowed ? Promise.resolve() : Promise.reject(Object.assign(new Error(), { name: 'NotAllowedError' }));
        }
        pause() { this.paused = true; }
    }
    page.document = {
        hidden: false,
        createElement: () => ({ canPlayType: (type) => (/ogg/.test(type) && page.deaf ? '' : 'probably') }),
        getElementById: () => ({ classList: { toggle: (name, on) => { page.muted = on; } } }),
        addEventListener: (name, then) => { (page.listeners[name] = page.listeners[name] || []).push(then); },
        dispatchEvent: () => { page.news++; }
    };
    page.window = {
        location: { hostname: page.host },
        localStorage: { getItem: (key) => page.saved[key] || null, setItem: (key, value) => { page.saved[key] = value; } },
        addEventListener: (name, then) => { (page.listeners[name] = page.listeners[name] || []).push(then); },
        setTimeout: (then, time) => { page.timers.push({ then, at: page.now + time }); return page.timers.length; },
        setInterval: (then, time) => { page.again.push({ then, every: time, at: page.now + time }); },
        clearTimeout: (id) => { if (id) { page.timers[id - 1].then = null; } },
        speechSynthesis: { cancel() {}, getVoices: () => [{ lang: 'en-US' }, { lang: 'de_DE', name: 'Anna' }], speak: (one) => page.spoken.push(one) },
        SpeechSynthesisUtterance: class { constructor(text) { this.text = text; } }
    };
    new Function('window', 'document', 'Audio', 'Date', 'CustomEvent', source)(
        page.window, page.document, FakeAudio, { now: () => page.now }, class {});
    page.sound = page.window.PicoSound;
    page.tap = () => { page.allowed = true; ['pointerup', 'click'].forEach((name) => (page.listeners[name] || []).forEach((then) => then({}))); };
    page.key = () => { page.tap(); page.sound.toggle(); };
    page.wait = (time) => {
        page.now += time;
        page.timers.forEach((timer) => { if (timer.then && timer.at <= page.now) { const then = timer.then; timer.then = null; then(); } });
        page.again.forEach((timer) => { while (timer.at <= page.now) { timer.at += timer.every; timer.then(); } });
    };
    page.clip = (name) => page.sound.clip({ base64: name, mime_type: 'audio/ogg', rate: 1.1 });
    page.heard = () => [].concat(...page.elements.map((one) => one.heard)).filter((one) => /ogg/.test(one)).map((one) => one.split(',')[1]);
    page.connect = () => page.sound.connected({ readyState: 1, send: (text) => page.sent.push(JSON.parse(text)) });
    page.ends = () => page.elements[page.elements.length - 1].onended();
    return page;
}

const plain = { in_checkmate: () => false, in_check: () => false };

const tests = {
    async 'a page is silent until its key is pressed'() {
        const page = open();
        page.connect();
        page.clip('early');
        assert.deepStrictEqual([page.heard(), page.sent], [[], [{ sound: false }]]);
        page.key();
        await settle();
        page.clip('one');
        page.clip('two');
        assert.deepStrictEqual(page.heard(), ['one']);
        page.ends();
        assert.deepStrictEqual(page.heard(), ['one', 'two']);
        assert.strictEqual(page.elements.length, 1);
        assert.strictEqual(page.elements[0].playbackRate, 1.1);
        assert.deepStrictEqual([page.sent[1], page.saved['pico-sound'], page.muted], [{ sound: true }, 'on', false]);
        page.now += 5000;
        page.key();
        page.clip('three');
        assert.deepStrictEqual([page.heard().length, page.sent[2], page.saved['pico-sound'], page.muted], [2, { sound: false }, 'off', true]);
    },

    async 'a page that is opened again speaks after the first tap'() {
        const page = open({ saved: { 'pico-sound': 'on' } });
        await settle();
        assert.strictEqual(page.sound.isOn(), false);
        page.tap();
        assert.strictEqual(page.sound.isOn(), true);
        await settle();
        assert.strictEqual(page.sound.isOn(), true);
    },

    async 'when that tap is on the sound key, the sound stays on'() {
        const page = open({ saved: { 'pico-sound': 'on' } });
        await settle();
        page.key();
        assert.strictEqual(page.sound.isOn(), true);
        page.now += 2000;
        page.key();
        assert.strictEqual(page.sound.isOn(), false);
    },

    async 'where the browser allows it, no tap is needed'() {
        const page = open({ saved: { 'pico-sound': 'on' }, allowed: true });
        await settle();
        assert.strictEqual(page.sound.isOn(), true);
    },

    async 'a tap does nothing when the sound was switched off'() {
        const page = open({ saved: { 'pico-sound': 'off' }, allowed: true });
        await settle();
        page.tap();
        assert.strictEqual(page.sound.isOn(), false);
    },

    async 'a new connection hears at once that the page speaks, and nothing goes silent'() {
        const page = open();
        page.connect();
        page.key();
        page.connect();
        page.sound.info({ web_audio_backend_remote: true, language: 'de' });
        assert.deepStrictEqual(page.sent.pop(), { sound: true });
        assert.strictEqual(page.sound.isOn(), true);
    },

    async 'a clip that never ends does not hold up the others'() {
        const page = open();
        page.key();
        page.stuck = true;
        page.clip('one');
        page.clip('two');
        page.wait(10000);
        assert.deepStrictEqual(page.heard(), ['one', 'two']);
        assert.strictEqual(page.elements.length, 2);
        page.elements[1].duration = 1.1;
        page.elements[1].onloadedmetadata();
        page.clip('three');
        page.wait(3000);
        assert.deepStrictEqual(page.heard(), ['one', 'two', 'three']);
    },

    async 'after a sleep old clips are forgotten'() {
        const page = open();
        page.key();
        page.clip('one');
        page.clip('two');
        page.now += 3600000;
        page.listeners.visibilitychange.forEach((then) => then());
        page.clip('fresh');
        assert.deepStrictEqual(page.heard(), ['one', 'fresh']);
    },

    async 'when the browser refuses, the key shows it'() {
        const page = open();
        page.connect();
        page.key();
        await settle();
        page.allowed = false;
        page.clip('one');
        await settle();
        assert.deepStrictEqual([page.sound.isOn(), page.muted, page.sent.pop()], [false, true, { sound: false }]);
        page.tap();
        assert.strictEqual(page.sound.isOn(), true);
    },

    async 'of two pages of one browser only one speaks'() {
        const saved = {};
        const first = open({ saved });
        const second = open({ saved });
        first.connect();
        first.key();
        await settle();
        const said = saved['pico-sound-page'];
        second.key();
        await settle();
        const change = { key: 'pico-sound-page', newValue: saved['pico-sound-page'] };
        assert.notStrictEqual(change.newValue, said);
        first.listeners.storage.forEach((then) => then(change));
        first.clip('one');
        assert.deepStrictEqual([first.sound.isOn(), first.muted, first.heard(), first.sent.pop(), saved['pico-sound']],
            [false, true, [], { sound: false }, 'on']);
        // looked at again, the first page takes over
        first.listeners.visibilitychange.forEach((then) => then());
        assert.deepStrictEqual([first.sound.isOn(), first.sent.pop(), saved['pico-sound-page']], [true, { sound: true }, said]);
    },

    async 'a page does not take over when the sound was switched off elsewhere'() {
        const saved = {};
        const first = open({ saved });
        first.key();
        await settle();
        saved['pico-sound-page'] = 'another';
        first.listeners.storage.forEach((then) => then({ key: 'pico-sound-page', newValue: 'another' }));
        saved['pico-sound'] = 'off';
        first.listeners.visibilitychange.forEach((then) => then());
        assert.strictEqual(first.sound.isOn(), false);
    },

    async 'a page on which a game is played speaks by itself, and nothing counts as chosen'() {
        const page = open({ allowed: true });
        page.connect();
        page.sound.playedHere(true);
        await settle();
        assert.deepStrictEqual([page.sound.isOn(), page.muted, page.sent.pop(), page.saved['pico-sound']],
            [true, false, { sound: true, by_itself: true }, undefined]);
        page.sound.playedHere(false);  // somebody else plays now, or it is Lichess
        assert.deepStrictEqual([page.sound.isOn(), page.muted, page.sent.pop()], [false, true, { sound: false }]);
        page.sound.playedHere(true);
        page.sound.playedHere(false);  // before the browser has answered
        await settle();
        assert.strictEqual(page.sound.isOn(), false);
    },

    async 'the key shows off until the browser lets the page speak by itself'() {
        const page = open();
        page.connect();
        page.sound.playedHere(true);
        await settle();
        assert.deepStrictEqual([page.sound.isOn(), page.muted, page.sent], [false, true, [{ sound: false }]]);
        page.tap();
        assert.deepStrictEqual([page.sound.isOn(), page.sent.pop()], [true, { sound: true, by_itself: true }]);
    },

    async 'a page that is switched off stays silent in every game'() {
        const saved = {};
        const page = open({ saved, allowed: true });
        page.connect();
        page.sound.playedHere(true);
        await settle();
        page.key();
        assert.deepStrictEqual([page.sound.isOn(), page.sent.pop(), saved['pico-sound']], [false, { sound: false }, 'off']);
        const again = open({ saved, allowed: true });
        again.sound.playedHere(true);
        await settle();
        again.tap();
        assert.strictEqual(again.sound.isOn(), false);
        // on again in a game: as if the key had never been used
        again.connect();
        again.key();
        assert.deepStrictEqual([again.sound.isOn(), again.sent.pop(), saved['pico-sound']],
            [true, { sound: true, by_itself: true }, '']);
    },

    async 'a page that was switched on speaks without a game as well'() {
        const page = open({ saved: { 'pico-sound': 'on' }, allowed: true });
        await settle();
        page.connect();
        page.sound.playedHere(true);
        page.sound.playedHere(false);
        assert.deepStrictEqual([page.sound.isOn(), page.sent], [true, [{ sound: true }]]);
    },

    async 'without a speaker no page begins to speak by itself'() {
        const page = open({ allowed: true });
        page.sound.info({ recorded_voice: false });
        page.sound.playedHere(true);
        await settle();
        assert.strictEqual(page.sound.isOn(), false);
        page.sound.info({ recorded_voice: true });
        await settle();
        assert.strictEqual(page.sound.isOn(), true);
        page.sound.info({ recorded_voice: false });
        assert.strictEqual(page.sound.isOn(), false);
    },

    async 'of two pages that begin in the same moment one speaks'() {
        const saved = {};
        const pages = [open({ saved, allowed: true }), open({ saved, allowed: true })];
        const hidden = open({ saved, allowed: true });
        hidden.document.hidden = true;
        pages.concat(hidden).forEach((page) => page.sound.playedHere(true));
        await settle();
        pages.forEach((page) => page.listeners.storage.forEach((then) => then({ key: 'pico-sound-page', newValue: 'the other' })));
        assert.deepStrictEqual(pages.map((page) => page.sound.isOn()), [false, true]);
        assert.strictEqual(hidden.sound.isOn(), false);
        hidden.document.hidden = false;
        hidden.listeners.visibilitychange.forEach((then) => then());
        await settle();
        assert.strictEqual(hidden.sound.isOn(), true);
    },

    async 'a page that speaks by itself says so again and again, and no other does'() {
        const page = open({ allowed: true });
        page.connect();
        page.sound.playedHere(true);
        await settle();
        page.sent.length = 0;
        page.wait(16000);
        assert.deepStrictEqual(page.sent, [1, 2, 3].map(() => ({ sound: true, by_itself: true })));
        page.key();  // off
        page.sent.length = 0;
        page.wait(16000);
        assert.deepStrictEqual(page.sent, []);
        const chosen = open({ saved: { 'pico-sound': 'on' }, allowed: true });
        await settle();
        chosen.connect();
        chosen.sound.playedHere(true);
        chosen.sent.length = 0;
        chosen.wait(16000);
        assert.deepStrictEqual([chosen.sound.isOn(), chosen.sent], [true, []]);
    },

    async 'what came on by itself goes off while nobody sees the page'() {
        const page = open({ allowed: true });
        page.connect();
        page.sound.playedHere(true);
        await settle();
        page.clip('one');
        const hide = (hidden) => { page.document.hidden = hidden; page.listeners.visibilitychange.forEach((then) => then()); };
        hide(true);  // the phone is locked, or another window lies over this one
        assert.deepStrictEqual([page.sound.isOn(), page.muted, page.sent.pop(), page.elements[0].paused],
            [false, true, { sound: false }, true]);
        page.sent.length = 0;
        page.wait(16000);
        page.sound.playedHere(true);
        page.tap();
        await settle();
        assert.deepStrictEqual([page.sound.isOn(), page.sent, page.saved['pico-sound']], [false, [], undefined]);
        hide(false);
        await settle();
        assert.deepStrictEqual([page.sound.isOn(), page.muted, page.sent.pop()], [true, false, { sound: true, by_itself: true }]);
        // a browser that asks for a tap: the page waits for it, and does not while it is hidden
        const strict = open();
        strict.connect();
        strict.sound.playedHere(true);
        await settle();
        strict.document.hidden = true;
        strict.listeners.visibilitychange.forEach((then) => then());
        strict.tap();
        assert.strictEqual(strict.sound.isOn(), false);
    },

    async 'a browser that cannot play the clips leaves them to the chess computer'() {
        const page = open({ allowed: true, deaf: true });  // Safari before 18.4
        page.connect();
        page.sound.playedHere(true);
        await settle();
        page.tap();
        page.wait(6000);
        assert.deepStrictEqual([page.sound.isOn(), page.sent.filter((one) => one.sound)], [false, []]);
    },

    async 'there the sound key stays off and says why, or with "Only phone/PC speaks" nobody would speak'() {
        const page = open({ allowed: true, deaf: true });
        const told = [];
        page.window.PicoGame = { say: (text) => told.push(text) };
        page.connect();
        page.sound.setWords(words.de, 'de');
        page.key();
        page.sound.playedHere(true);
        page.key();
        page.sound.set(true);  // "Only phone/PC speaks" was switched on here
        await settle();
        assert.deepStrictEqual([page.sound.isOn(), page.muted, page.sent.filter((one) => one.sound), page.saved['pico-sound']],
            [false, true, [], undefined]);
        assert.deepStrictEqual([told.length, told[0]], [3, words.de['sound.cannot']]);
        assert.ok(/18\.4/.test(told[0]));
        page.sound.set(false);
        assert.deepStrictEqual([told.length, page.saved['pico-sound']], [3, 'off']);
    },

    async 'there a page that was switched on before is silent, unless the browser speaks with its own voice'() {
        const page = open({ saved: { 'pico-sound': 'on' }, allowed: true, deaf: true });
        await settle();
        page.connect();
        page.tap();
        page.wait(6000);
        assert.deepStrictEqual([page.sound.isOn(), page.sent.filter((one) => one.sound)], [false, []]);
        page.sound.info({ recorded_voice: false });  // "mute" was chosen as the speaker
        await settle();
        assert.deepStrictEqual([page.sound.isOn(), page.sound.speaksItself(), page.sent.pop()], [true, true, { sound: true }]);
        page.sound.info({ recorded_voice: true });
        assert.deepStrictEqual([page.sound.isOn(), page.sent.pop(), page.saved['pico-sound']], [false, { sound: false }, 'on']);
    },

    async 'there the key works as everywhere as long as the browser speaks with its own voice'() {
        const page = open({ allowed: true, deaf: true });
        page.connect();
        page.sound.info({ recorded_voice: false });
        page.key();
        assert.deepStrictEqual([page.sound.isOn(), page.sent.pop()], [true, { sound: true }]);
        page.wait(1000);
        page.key();
        assert.deepStrictEqual([page.sound.isOn(), page.sent.pop(), page.saved['pico-sound']], [false, { sound: false }, 'off']);
    },

    async 'a page that was switched on speaks also while nobody sees it'() {
        const page = open({ saved: { 'pico-sound': 'on' }, allowed: true });
        await settle();
        page.connect();
        page.sound.playedHere(true);
        page.document.hidden = true;
        page.listeners.visibilitychange.forEach((then) => then());
        assert.deepStrictEqual([page.sound.isOn(), page.sent.pop()], [true, { sound: true }]);
    },

    async 'a browser that remembers nothing obeys the key all the same'() {
        const page = open({ allowed: true });
        page.window.localStorage.getItem = page.window.localStorage.setItem = () => { throw new Error(); };
        page.sound.playedHere(true);
        await settle();
        page.key();
        page.sound.playedHere(false);
        page.sound.playedHere(true);
        await settle();
        assert.strictEqual(page.sound.isOn(), false);
    },

    'the display of the chess computer has no sound of its own'() {
        const page = open({ host: '127.0.0.1', saved: { 'pico-sound': 'on' } });
        page.sound.playedHere(true);
        page.tap();
        assert.deepStrictEqual([page.sound.isRemote(), page.sound.isOn(), page.elements.length], [false, false, 0]);
    },

    'the browser speaks only when there is no speaker, in the chosen language'() {
        const page = open();
        page.sound.setWords(words.de, 'de');
        page.key();
        const move = { piece: 'p', from: 'e2', to: 'e4', flags: 'b', san: 'e4' };
        page.sound.sayMove(move, plain);
        assert.deepStrictEqual(page.spoken, []);
        page.sound.info({ recorded_voice: false });
        page.sound.sayMove(move, plain);
        page.sound.sayEnd('draw');
        assert.deepStrictEqual(page.spoken.map((one) => [one.text, one.lang, one.voice.name]),
            [['Bauer E 4', 'de-DE', 'Anna'], ['Partie beendet. Remis.', 'de-DE', 'Anna']]);
    },

    'of an own move only check and mate are said, unless wanted'() {
        const page = open();
        page.sound.setWords(words.de, 'de');
        page.key();
        page.sound.info({ recorded_voice: false, announcements: { moves: 'opponent' } });
        const move = { piece: 'p', from: 'e2', to: 'e4', flags: 'b', san: 'e4' };
        const say = (own, board) => {
            page.spoken.length = 0;
            page.sound.sayMove(move, Object.assign({}, plain, board), own);
            return page.spoken.map((one) => one.text).join();
        };
        assert.deepStrictEqual([say(true), say(false)], ['', 'Bauer E 4']);
        assert.deepStrictEqual([say(true, { in_check: () => true }), say(true, { in_checkmate: () => true })], ['Schach', 'Schachmatt']);
        page.sound.info({ interaction_mode: 'pgnreplay' });
        assert.strictEqual(say(true), 'Bauer E 4');
        page.sound.info({ interaction_mode: 'normal' });
        assert.strictEqual(say(true), '');
        page.sound.info({ announcements: { moves: 'both' } });
        assert.strictEqual(say(true), 'Bauer E 4');
    },

    'moves are said as people say them'() {
        const page = open();
        const say = (move, board) => page.sound.moveText(Object.assign({ from: 'g1', to: 'f3', flags: 'n' }, move), Object.assign({}, plain, board));
        page.sound.setWords(words.de, 'de');
        assert.strictEqual(say({ piece: 'n', san: 'Nf3' }), 'Springer F 3');
        assert.strictEqual(say({ piece: 'n', san: 'Ngf3' }), 'Springer G 1 nach F 3');
        assert.strictEqual(say({ piece: 'n', san: 'N1xf3', captured: 'r', flags: 'c' }), 'Springer G 1 schlägt den Turm auf F 3');
        assert.strictEqual(say({ piece: 'k', san: 'O-O', to: 'g1', flags: 'k' }), 'kurze Rochade');
        assert.strictEqual(say({ piece: 'k', san: 'O-O-O+', to: 'c1', flags: 'q' }, { in_check: () => true }), 'lange Rochade, Schach');
        assert.strictEqual(say({ piece: 'p', san: 'exd8=Q#', from: 'e7', to: 'd8', captured: 'q', promotion: 'q', flags: 'cp' }, { in_checkmate: () => true }),
            'Bauer schlägt die Dame auf D 8, Dame, Schachmatt');
        const takes = { piece: 'p', san: 'exd5', from: 'e4', to: 'd5', captured: 'n', flags: 'c', color: 'w' };
        const other = (color) => ({ get: (square) => square === 'c4' ? { type: 'p', color: color } : null });
        assert.strictEqual(say(takes, other('b')), 'Bauer schlägt den Springer auf D 5');
        assert.strictEqual(say(takes, other('w')), 'Bauer E schlägt den Springer auf D 5');
        const pawn = { piece: 'p', san: 'e4', from: 'e2', to: 'e4', flags: 'b' };
        page.sound.info({ announcements: { pawn: false, captures: 'brief', castling_name: 'small' } });
        assert.strictEqual(say(pawn), 'E 4');
        assert.strictEqual(say(takes), 'Bauer schlägt Springer, D 5');
        assert.strictEqual(say({ piece: 'k', san: 'O-O', to: 'g1', flags: 'k' }), 'kleine Rochade');
        page.sound.info({ announcements: { captures: 'natural', origin: true } });
        assert.strictEqual(say(pawn), 'Bauer von E 2 nach E 4');
        assert.strictEqual(say(takes, other('w')), 'Bauer von E 4 schlägt den Springer auf D 5');
        page.sound.info({ announcements: { origin: false } });
        page.sound.setWords(words.en, 'xx');
        assert.strictEqual(say({ piece: 'q', san: 'Qxf3+', captured: 'n' }, { in_check: () => true }), 'queen takes the knight on F 3, check');
    }
};

(async function () {
    for (const [name, test] of Object.entries(tests)) {
        try { await test(); } catch (error) { console.error(name + '\n' + error.stack); process.exitCode = 1; }
    }
}());
