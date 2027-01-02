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
        this.marks = new Set();
        this.classList = { toggle: (name, on) => { this.marks[on ? 'add' : 'delete'](name); } };
    }
    closest(tags) { for (let at = this; at; at = at.parent) { if (tags.split(', ').includes(at.tag)) { return at; } } return null; }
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
        const event = Object.assign({
            target: this, preventDefault() { this.prevented = true; }, stopPropagation() { this.stopped = true; }
        }, more);
        if (this.page.keys && name === 'keydown') { this.page.keys(event); }  // before every element of the page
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
        querySelectorAll: () => [], querySelector: () => page.clockMenu || null,
        addEventListener: (name, then, capture) => { assert(name === 'keydown' && capture); page.keys = then; },
        removeEventListener: (name, then) => { assert.strictEqual(page.keys, then); page.keys = null; }
    };
    ['newGameBtn', 'drawBtn', 'resignBtn', 'flipOrientationBtn', 'clockPauseResumeBtn', 'clockSwitchSidesBtn', 'clockHintBtn',
        'clockEvalBtn'].forEach((id) => { ids[id] = new Element(page, 'button'); });
    ids.flipOrientationBtn.addEventListener('click', () => {
        const state = page.window.chessground1.state;
        state.orientation = state.orientation === 'white' ? 'black' : 'white';
    });
    page.window = {
        _picoSystemInfo: info, location: { href: '' }, chessground1: { state: { orientation: 'white' } },
        PicoControl: { watches: () => Boolean(page.watches), ask() { page.asks = (page.asks || 0) + 1; return Promise.resolve(false); }, refused() {}, addRows() {} }, 
        PicoLichess: { refresh() {}, search() { page.searches = (page.searches || 0) + 1; } },
        PicoScreenPlay: {
            isMissing: () => Boolean(page.boardIsMissing),
            beforeNewGame: () => Promise.resolve(page.ready),
            addRow() {}
        },
        picoOverlay: { close() { page.closed++; }, openAt(id, then, note) { page.opened.push(id); page.back = then; page.note = note; } }
    };
    new Function('window', 'document', 'performance', 'fetch', 'setTimeout', 'clearTimeout', source)(
        page.window, page.document, { now: () => page.now },
        (address, options) => { page.sent.push(address + ' ' + options.body); return Promise.resolve(); },
        (then, after) => page.timers.push({ then, at: page.now + after }), (number) => { delete page.timers[number - 1]; }
    );
    /** Time goes by. */
    page.wait = (span) => {
        page.now += span;
        page.timers.forEach((timer, i) => { if (timer.at <= page.now) { delete page.timers[i]; timer.then(); } });
    };
    /** The server tells how things stand. */
    page.tell = (more) => { Object.assign(page.window._picoSystemInfo, more); page.window.PicoGame.refresh(); };
    page.below = () => page.window.chessground1.state.orientation;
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

    'the focus stays in the question whatever is pressed'() {
        const page = open(playing());
        page.ids.resignBtn.click();
        assert(page.dialog().fire('mousedown').prevented, 'a press beside the box takes the focus away otherwise');
        assert(page.dialog().childNodes[0].childNodes[0].fire('mousedown').prevented);
        assert(!page.key('game.resign').fire('mousedown').prevented);
        for (const [key, back] of [['Tab', true], ['Enter', true], ['Escape', false]]) {
            const body = page.document.activeElement = page.document.body;  // something took it away all the same
            const event = body.fire('keydown', { key });
            assert(event.stopped, key);
            assert.strictEqual(page.dialog() ? page.document.activeElement : null, back ? page.key('play.go_on') : null, key);
        }
        assert.strictEqual(page.keys, null, 'the page gets its keys back');
    },

    'the board follows the side of the player on every page'() {
        const page = open({});
        assert.strictEqual(page.below(), 'white');
        page.tell(playing({ play_mode: 'user_black' }));
        assert.strictEqual(page.below(), 'black', 'at once when the page was opened');
        page.ids.flipOrientationBtn.click();
        page.tell({ engine_name: 'Stockfish' });
        page.wait(9000);
        assert.strictEqual(page.below(), 'white', 'turned by hand');
        page.tell({ play_mode: 'user_white' });
        page.wait(1000);
        page.tell({ play_mode: 'user_black' });
        assert.strictEqual(page.below(), 'white');
        page.wait(500);
        assert.strictEqual(page.below(), 'black');
        page.tell({ interaction_mode: 'analysis', play_mode: 'user_white' });
        page.wait(9000);
        assert.strictEqual(page.below(), 'black', 'nobody has a side in an analysis');
        page.tell({ interaction_mode: 'normal' });
        page.wait(500);
        assert.strictEqual(page.below(), 'white');
    },

    async 'without its board the page asks before a new game'() {
        const page = open(playing());
        page.boardIsMissing = true;
        for (page.ready of [false, true]) {
            page.ids.newGameBtn.click();
            assert(!page.dialog(), 'the other question comes first, see screen-play.js');
            await new Promise((then) => setImmediate(then));
            assert.strictEqual(Boolean(page.dialog()), page.ready);
        }
    },

    async 'White stays below if the player wants that'() {
        const page = open(playing({ play_mode: 'user_black', player_below: false }));
        assert.strictEqual(page.below(), 'white');
        page.ids.newGameBtn.click();
        await page.press('common.black');
        await page.press('play.start');
        assert.deepStrictEqual(page.sent, ['/channel action=new_game&side=black']);
        assert.strictEqual(page.below(), 'white');
        page.tell({ player_below: true });  // changed in the menu of any page
        page.wait(9000);
        assert.strictEqual(page.below(), 'black');
        page.tell({ player_below: false });
        page.wait(9000);
        assert.strictEqual(page.below(), 'white');
    },

    'the board does not turn to and fro'() {
        const page = open(playing({ play_mode: 'user_black' }));
        page.tell({ black_comes: true });
        page.tell({ play_mode: 'user_white' });  // every new game begins with White
        page.wait(9000);
        assert.strictEqual(page.below(), 'black', 'the pieces are being set up');
        page.tell({ play_mode: 'user_black', black_comes: false });
        page.wait(9000);
        assert.strictEqual(page.below(), 'black');
        // two moves taken back by hand: the side changes with each of them
        page.window.fenHash = { last: { fen: 'x w - - 0 5' } };
        page.tell({});
        page.tell({ play_mode: 'user_white' });
        page.window.fenHash.last = { fen: 'x b - - 0 4' };  // the moves come a moment later
        page.wait(3000);
        page.window.fenHash.last = { fen: 'x w - - 0 4' };
        page.tell({ play_mode: 'user_black' });
        page.wait(9000);
        assert.strictEqual(page.below(), 'black');
        page.window.fenHash.last = { fen: 'x b - - 0 3' };
        page.tell({ play_mode: 'user_white' });
        page.wait(3900);
        assert.strictEqual(page.below(), 'black');
        page.wait(200);
        assert.strictEqual(page.below(), 'white', 'only one was taken back');
    },

    async 'after the result nothing can be ended or paused'() {
        const page = open(playing());
        page.ids.resignBtn.click();
        page.tell({ game_over: true });
        assert.strictEqual(page.dialog(), undefined);
        const locked = () => ['drawBtn', 'resignBtn', 'clockPauseResumeBtn'].map((id) => page.ids[id].disabled);
        assert.deepStrictEqual(locked(), [true, true, true]);
        page.tell({ interaction_mode: 'pgnreplay' });
        assert.strictEqual(page.ids.clockPauseResumeBtn.disabled, false, 'it starts the replay');
        page.tell({ interaction_mode: 'normal', game_over: false });  // a move was taken back
        assert.deepStrictEqual(locked(), [false, false, false]);
    },

    async 'an offer of the opponent on Lichess is accepted, not answered with another one'() {
        const page = open(lichess({ moves: 8 }));
        page.ids.drawBtn.click();
        assert(page.words().includes('play.draw_player'));
        page.tell({ lichess: { enabled: true, game: { moves: 8, opponent_offers_draw: true } } });
        assert.strictEqual(page.dialog(), undefined, 'the answer would end the game now');
        assert(page.ids.drawBtn.marks.has('gk-attention'));
        page.ids.drawBtn.click();
        assert(page.words().includes('play.accept_question') && !page.words().includes('play.draw_player'));
        page.tell({ lichess: { enabled: true, game: { moves: 9 } } });
        assert.strictEqual(page.dialog(), undefined, 'the offer is over');
        assert(!page.ids.drawBtn.marks.has('gk-attention'));
        page.tell({ lichess: { enabled: true, game: { moves: 10, opponent_offers_draw: true } } });
        page.ids.drawBtn.click();
        await page.press('play.accept_draw');
        assert.deepStrictEqual(page.sent, ['/channel action=offer_draw']);
        page.tell({ lichess: { enabled: true, game: { moves: 1 } } });
        page.ids.resignBtn.click();
        page.tell({ lichess: { enabled: true, game: { moves: 2 } } });
        assert.strictEqual(page.dialog(), undefined, 'it would be a resignation now');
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
        assert.deepStrictEqual([page.searches, page.dialog()], [1, undefined], 'lichess-view.js asks instead');
    },

    async 'a new game can be one against people'() {
        const page = open(playing({ game_started: false }));
        page.window.PicoGame.setWords({ 'lv.against_people': 'against people' });
        page.ids.newGameBtn.click();
        await page.press('against people');
        assert.strictEqual(page.window.location.href, '/lichess');
        assert.deepStrictEqual(page.sent, []);
    },

    async 'an app has its games for itself'() {
        const page = open(playing({ appboard: { enabled: true } }));
        assert(page.ids.drawBtn.disabled && page.ids.resignBtn.disabled);
        page.ids.newGameBtn.click();
        await page.press('play.to_app');
        assert.strictEqual(page.window.location.href, '/appboard');
        assert.deepStrictEqual(page.sent, []);
    },

    async 'the trainer has the board for itself'() {
        const page = open(playing({ trainer: { enabled: true } }));
        const link = page.document.getElementById('gk-trainer');
        assert.deepStrictEqual([link.href, link.hidden], ['/trainer', false]);
        page.ids.newGameBtn.click();
        await page.press('play.to_trainer');
        assert.strictEqual(page.window.location.href, '/trainer');
        assert.deepStrictEqual(page.sent, []);
        for (const key of [page.ids.drawBtn, page.ids.resignBtn]) {
            assert(!key.disabled);
            page.window.location.href = '';
            key.click();
            assert(page.words().includes('play.trainer_on'));
            await page.press('play.to_trainer');
            assert.strictEqual(page.window.location.href, '/trainer');
        }
        assert.deepStrictEqual(page.sent, []);
        page.tell({ trainer: { enabled: false } });
        assert(link.hidden && !page.ids.drawBtn.disabled);
    },

    'without the trainer there is no way to it on the page'() {
        const page = open(playing());
        assert.strictEqual(page.document.getElementById('gk-trainer'), null);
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

    async 'the menu leads back to the question with the colour that was chosen'() {
        const page = open(playing({ engine_name: 'One', time_label: '5 min' }));
        page.ids.newGameBtn.click();
        page.dialog().all().find((one) => one.className.includes('gk-side-black')).click();
        page.dialog().all().filter((one) => one.className === 'gk-change')[1].click();
        assert.deepStrictEqual([page.opened, page.note, page.dialog()], [['ovl-time'], 'black', undefined]);
        page.window._picoSystemInfo.time_label = '10 min';
        page.back();
        assert(page.words().includes('10 min'));
        const pressed = page.dialog().all().filter((one) => one.getAttribute('aria-pressed') === 'true');
        assert(pressed.length === 1 && pressed[0].className.includes('gk-side-black'));
        await page.press('play.start');
        assert.deepStrictEqual(page.sent, ['/channel action=new_game&side=black']);
    },

    'a new game waits for the engine that was just chosen'() {
        const page = open(playing({ engine_name: 'One', time_label: '5 min' }));
        const start = () => page.dialog().all().find((one) => one.className.includes('gk-main'));
        page.window.PicoGame.engineChosen();
        page.ids.newGameBtn.click();
        assert(start().disabled && page.words().includes('play.loading'));
        page.window._picoSystemInfo.engine_name = 'Two';
        page.window.PicoGame.engineReady(false);
        assert(!start().disabled && page.words().includes('Two') && !page.document.getElementById('gk-toast'));

        page.window.PicoGame.engineChosen();
        page.window.PicoGame.engineReady(true);
        assert.strictEqual(page.document.getElementById('gk-toast').textContent, 'play.engine_failed');
        page.wait(5000);
        page.window.PicoGame.engineReady(true);  // crashed later
        assert(!page.document.getElementById('gk-toast'));

        page.window.PicoGame.engineChosen();
        page.window.PicoGame.engineChosen(true);  // refused
        page.window.PicoGame.refresh();
        assert(!start().disabled);
        page.window.PicoGame.engineChosen();
        page.window.PicoGame.refresh();
        assert(start().disabled);
        page.wait(31000);  // nobody says anything: better a game than a key that never works
        assert(!start().disabled);
    },

    'the keys for help rest while somebody else has the board, except in the menu of the clock'() {
        const keys = ['clockHintBtn', 'clockEvalBtn', 'clockSwitchSidesBtn', 'clockPauseResumeBtn'];
        const off = (page) => keys.map((id) => Boolean(page.ids[id].disabled));
        const page = open(playing());
        assert.deepStrictEqual(off(page), [false, false, false, false]);
        assert(page.window.PicoGame.isOff('takeback'), 'no move yet');
        page.window.fenHash = { last: { fen: '', move: {} } };
        assert(!page.window.PicoGame.isOff('takeback'));
        page.tell({ game_over: true });
        assert.deepStrictEqual(off(page), [false, false, true, true]);
        page.tell({ game_over: false, trainer: { enabled: true } });
        assert.deepStrictEqual(off(page), [true, true, true, true]);
        assert(page.window.PicoGame.isOff('takeback'));
        page.clockMenu = {};
        page.window.PicoGame.refresh();
        assert.deepStrictEqual(off(page), [false, false, false, true]);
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
        page.wait(5000);
        assert.strictEqual(page.document.getElementById('gk-toast'), null);
    }
};

(async function () {
    for (const [name, test] of Object.entries(tests)) {
        try { await test(); } catch (error) { console.error(name + '\n' + error.stack); process.exitCode = 1; }
    }
}());
