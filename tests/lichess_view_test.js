// Runs game-keys.js and lichess-view.js with a page that is only made up here.
// Called by tests/test_lichess_view.py: node lichess_view_test.js <lichess-view.js> <game-keys.js>
// Copyright (C) 2026 riegertbb-cmd and PicoChess contributors.
// This file is part of PicoChess and is licensed under the GNU General Public
// License, version 3 or (at your option) any later version. See LICENSE.
'use strict';
const assert = require('assert');
const fs = require('fs');

const sources = process.argv.slice(2, 4).map((path) => fs.readFileSync(path, 'utf8'));
const settle = async () => { for (let i = 0; i < 6; i++) { await new Promise((then) => setImmediate(then)); } };

class Element {
    constructor(page, tag) {
        Object.assign(this, { page, tag, childNodes: [], className: '', own: '', dataset: {}, listeners: {}, style: {}, hidden: false });
        const marks = this.marks = new Set();
        this.classList = { toggle: (name, on) => { marks[on ? 'add' : 'delete'](name); }, contains: (name) => marks.has(name) };
    }
    get textContent() { return this.own + this.childNodes.map((one) => one.textContent).join(''); }
    set textContent(text) { this.own = text; this.childNodes = []; }
    get firstChild() { return this.childNodes[0]; }
    closest(tag) { for (let at = this; at; at = at.parent) { if (at.tag === tag) { return at; } } return null; }
    appendChild(child) { child.parent = this; this.childNodes.push(child); return child; }
    before(child) { child.parent = this.parent; this.parent.childNodes.splice(this.parent.childNodes.indexOf(this), 0, child); }
    remove() { this.parent.childNodes.splice(this.parent.childNodes.indexOf(this), 1); }
    setAttribute() {}
    addEventListener(name, then) { (this.listeners[name] = this.listeners[name] || []).push(then); }
    focus() { this.page.document.activeElement = this; }
    all() { return this.childNodes.reduce((found, child) => found.concat(child, child.all()), []); }
    querySelectorAll() { return []; }
    querySelector(name) { return name === 'span' ? this.word || (this.word = new Element(this.page, 'span')) : this.parts ? this.parts[name] : null; }
    click() {
        const event = { target: this, stopPropagation() {}, preventDefault() {} };
        (this.listeners.click || []).forEach((then) => then(event));
    }
}

/** The page, as somebody sees it who may play here unless the server says "busy". */
async function open(lichess, state) {
    const page = { now: 100000, sent: [], asked: 0, moved: 0, state: state || 'idle' };
    const body = new Element(page, 'body');
    const ids = {};
    const listeners = {};
    const listen = (name, then) => { (listeners[name] = listeners[name] || []).push(then); };
    const byId = (id) => body.all().find((one) => one.id === id) || ids[id] ||
        (id.startsWith('gk-') || id.startsWith('lv-') ? null : body.appendChild(ids[id] = new Element(page, 'div')));
    ['xboardsection', 'row-game-keys', 'row-tabs', 'DGTClockText'].forEach(byId);
    page.document = {
        body, activeElement: body, contains: () => true, createElement: (tag) => new Element(page, tag),
        getElementById: byId, querySelectorAll: () => [], querySelector: () => null,
        addEventListener: (name, then) => { if (name !== 'keydown') { listen(name, then); } }, removeEventListener() {},
        dispatchEvent(event) { (listeners[event.type] || []).forEach((then) => then(event)); }
    };
    byId('xboardsection').parts = { '.board-container': byId('board') };
    page.window = {
        _picoSystemInfo: { interaction_mode: 'normal', has_board: true, lichess }, location: { href: '' }, currentPosition: { fen: 'one' },
        chessground1: { state: { orientation: 'white' }, set() {}, getFen: () => '', setShapes() {}, setAutoShapes() {} },
        updateChessGround() { page.moved++; }, setWebExploreMode(on) { page.tries = on; }, dispatchEvent() {},
        localizeSanPieceLetters: (san) => san, analysisClockLanguage: () => 'en', PicoBoardHints: { refresh() {} }, PicoControl: { watches: () => false }, picoOverlay: { close() {} }
    };
    const timers = [];
    const fetch = (address, options) => {
        if (address === '/lichess/status') { page.asked++; return Promise.resolve({ ok: true, status: 200, json: async () => ({ state: page.state }) }); }
        if (address.startsWith('/dgt?')) {
            page.looked = (page.looked || 0) + 1;
            return page.away ? Promise.reject(new Error('no network')) : Promise.resolve({ json: async () => ({ fen: page.really }) });
        }
        page.sent.push(String(options.body));
        return Promise.resolve(page.refuses ? { ok: false, status: 409, json: async () => ({ error: page.refuses }) } : { ok: true, status: 200 });
    };
    const storage = {};
    sources.forEach((source) => {
        new Function('window', 'document', 'performance', 'fetch', 'setTimeout', 'clearTimeout', 'setInterval', 'localStorage', 'Event', source)(
            page.window, page.document, { now: () => page.now }, fetch,
            (then, after) => { if (after) { timers.push(then); } else { setImmediate(then); } }, () => {}, (then) => { page.tick = then; },
            { getItem: (key) => (key in storage ? storage[key] : null), setItem: (key, value) => { storage[key] = value; } },
            class { constructor(type) { this.type = type; } }
        );
    });
    (listeners.DOMContentLoaded || []).forEach((then) => then());
    page.ids = byId;
    page.window.goToDGTFen = () => { page.back = (page.back || 0) + 1; };
    page.later = async () => { timers.splice(0).forEach((then) => then()); await settle(); };
    /** The server tells how things stand. */
    page.tell = async (more) => {
        Object.assign(lichess, more);
        page.document.dispatchEvent({ type: 'picoinfo' });
        await settle();
    };
    page.dialog = () => body.childNodes.find((one) => one.className === 'gk-ask');
    page.strip = () => { const one = body.all().find((part) => part.className === 'lv-strip'); return one && !one.hidden ? one : null; };
    page.key = (word, where) => (where || page.dialog()).all().find((one) => one.tag === 'button' && one.textContent === word);
    page.press = async (word, where) => {
        page.now += 1000;
        const found = page.key(word, where);
        assert(found, word + ' is not in: ' + (where || page.dialog()).textContent);
        found.click();
        await settle();
    };
    page.shown = () => ['newGameBtn', 'drawBtn', 'resignBtn', 'lichessOffBtn'].filter((id) => !byId(id).hidden).map((id) => id.replace('Btn', ''));
    await page.tell({});
    return page;
}

const game = (more) => Object.assign({ id: 'g1', color: 'white', opponent: 'Eve', opponent_rating: 1500, clock: '10+5', moves: 10, finished: false }, more);
const on = (more) => Object.assign({ enabled: true, state: 'idle', account: 'Ann', there: true, question: '' }, more);
const plays = (more) => on(Object.assign({ state: 'playing', game: game() }, more));

const tests = {
    async 'without Lichess the page is what it was'() {
        const page = await open({ enabled: false, state: 'off' });
        assert.deepStrictEqual(page.shown(), ['newGame', 'draw', 'resign']);
        assert(!page.document.body.marks.has('lv-on') && page.asked === 0 && !page.window.PicoLichess.blocksMove('white'));
        assert.strictEqual(await page.window.PicoLichess.confirmMove({ san: 'e4' }), true);
        assert.strictEqual(page.window.PicoLichess.line(), '');
    },

    async 'the keys follow what goes on'() {
        const page = await open(on());
        assert(page.document.body.marks.has('lv-on') && page.document.body.marks.has('lv-blank'));
        assert.deepStrictEqual(page.shown(), ['newGame', 'lichessOff']);
        assert.strictEqual(page.window.PicoLichess.searchWord(), 'lv.search');
        await page.tell({ state: 'seeking', seeking: '10+5' });
        assert.strictEqual(page.window.PicoLichess.searchWord(), 'lv.stop_search');
        page.window.PicoLichess.search();
        await page.tell(plays());
        assert.deepStrictEqual(page.shown(), ['draw', 'resign', 'lichessOff']);
        assert(!page.document.body.marks.has('lv-blank'));
        await page.tell({ state: 'idle', game: game({ finished: true, winner: 'white', status: 'mate' }) });
        assert.strictEqual(page.window.PicoLichess.searchWord(), 'lv.new_opponent');
        assert.deepStrictEqual(page.sent, ['action=cancel_seek']);
    },

    async 'a search is started in one question'() {
        const page = await open(on({ pieces_ready: false }));
        page.window.PicoLichess.setWords({ 'lv.set_up': 'SET UP' });
        page.window.PicoLichess.search();
        assert(page.dialog().textContent.includes('SET UP'));
        await page.press('10+5');
        assert.strictEqual(page.dialog(), undefined);
        assert.deepStrictEqual(page.sent, ['action=seek&minutes=10&increment=5&rated=false']);
    },

    async 'only a running game is asked about when Lichess is switched off'() {
        const page = await open(on({ state: 'seeking' }));
        page.ids('lichessOffBtn').click();
        assert.deepStrictEqual([page.sent, page.dialog()], [['action=off'], undefined]);
        await page.tell(plays());
        page.ids('lichessOffBtn').click();
        await page.press('');  // no words are loaded: the first key is the safe one
        assert.strictEqual(page.sent.length, 1, 'the game goes on');
    },

    async 'giving up is said with the command, and only for the game that was asked about'() {
        const page = await open(plays());
        page.window.PicoLichess.setWords({ 'lv.resign_off': 'RESIGN', 'lv.abort_off': 'ABORT', 'play.offer_draw': 'DRAW', 'play.go_on': 'GO ON' });
        page.window.PicoLichess.off();
        await page.press('RESIGN');
        page.window.PicoLichess.off();
        await page.press('DRAW');
        assert.deepStrictEqual(page.sent, ['action=off&how=resign', 'action=draw']);
        await page.tell({ game: game({ moves: 1 }) });
        page.window.PicoLichess.off();
        assert(!page.key('RESIGN') && !page.key('DRAW') && page.key('ABORT'));
        page.window._picoSystemInfo.lichess.game.moves = 2;  // both have moved: the game counts now
        page.tick();
        await page.tell({});
        page.window.PicoGame.refresh();
        assert.strictEqual(page.dialog(), undefined, 'the question means something else now');
        assert.strictEqual(page.sent.length, 2);
    },

    async 'a board that is gone is asked about, and a board that is back takes the question away'() {
        const page = await open(plays());
        page.window.PicoLichess.setWords({ 'lv.wait': 'WAIT', 'lv.anew': 'ANEW', 'lv.go_on_screen': 'SCREEN', 'play.offer_draw': 'DRAW', 'game.resign': 'RESIGN' });
        await page.tell({ question: 'lost', there: false, anew: true });
        ['WAIT', 'ANEW', 'SCREEN', 'DRAW', 'RESIGN'].forEach((word) => assert(page.key(word), word));
        assert.strictEqual(page.document.activeElement, page.key('WAIT'));
        await page.tell({ question: '', there: true });
        page.window.PicoGame.refresh();
        await settle();
        assert.deepStrictEqual([page.dialog(), page.sent], [undefined, []], 'nothing is sent by itself');
        await page.tell({ question: 'lost', there: false });
        await page.press('WAIT');
        await page.tell({ question: 'waiting' });
        assert(page.strip() && !page.dialog());
        await page.press('', page.strip());
        await page.tell({ question: 'lost' });
        await page.press('SCREEN');
        assert.deepStrictEqual(page.sent, ['action=board_wait', 'action=board_ask', 'action=play_screen']);
    },

    async 'somebody else sees no keys and no questions'() {
        const page = await open(plays({ question: 'lost' }), 'busy');
        assert.deepStrictEqual([page.shown(), page.dialog(), page.strip()], [[], undefined, null]);
        assert(page.window.PicoLichess.blocksMove('white'));
    },

    async 'on the screen only the own pieces move, and only after a second look'() {
        const page = await open(plays({ screen: true }));
        const lichess = page.window.PicoLichess;
        assert(!lichess.blocksMove('white') && lichess.blocksMove('black'));
        let first = lichess.confirmMove({ san: 'Nf3', from: 'g1', to: 'f3' });
        await settle();
        const before = page.moved;
        page.window.updateChessGround();
        assert.strictEqual(page.moved, before, 'the board goes on showing the move');
        await page.press('', page.strip());  // "back" is the first key
        assert.strictEqual(await first, false);
        first = lichess.confirmMove({ san: 'Nf3', from: 'g1', to: 'f3' });
        await settle();
        page.window.currentPosition = { fen: 'two' };  // a takeback, or the time has run out
        page.tick();
        assert.strictEqual(await first, false);
        await page.tell({ screen: false });
        assert(lichess.blocksMove('white'), 'the pieces count again');
        page.window._picoSystemInfo.has_board = true;
        assert.strictEqual(page.tries, true);
    },

    async 'a move that PicoChess has dropped is not shown as made'() {
        const page = await open(plays({ screen: true }));
        const look = async (really, fen) => {
            page.back = page.looked = 0;
            page.really = really;
            page.window.currentPosition = { fen: fen || 'made b KQkq - 0 1' };
            page.window.PicoLichess.checkMove();
            await page.later();
            return [page.looked, page.back];
        };
        assert.deepStrictEqual(await look('made b - - 0 1'), [1, 0], 'taken');
        assert.deepStrictEqual(await look('before w KQkq - 0 1'), [1, 1], 'dropped');
        page.away = true;
        assert.deepStrictEqual(await look('before w KQkq - 0 1'), [1, 0]);
        page.away = false;
        await page.later();
        assert.deepStrictEqual([page.looked, page.back], [2, 1], 'the network is back');
        page.window.PicoLichess.checkMove();
        page.window.currentPosition = { fen: 'the answer w - - 0 2' };
        await page.later();
        assert.deepStrictEqual([page.looked, page.back], [2, 1], 'the game has gone on');
        await page.tell({ enabled: false });
        assert.deepStrictEqual(await look('before w KQkq - 0 1'), [0, 0], 'without Lichess nothing is different');
    },

    async 'the squares that differ are marked while the pieces are set up'() {
        const page = await open(plays({ screen: true, question: 'moving', squares: [['a1', 'away'], ['h8', 'put']] }));
        const marks = () => page.ids('board').all().filter((one) => one.className.startsWith('lv-mark ')).map((one) => [one.className, one.style.left, one.style.top]);
        assert.deepStrictEqual(marks(), [['lv-mark lv-away', '0%', '87.5%'], ['lv-mark lv-put', '87.5%', '0%']]);
        page.window.chessground1.state.orientation = 'black';
        await page.tell({});
        assert.deepStrictEqual(marks()[0], ['lv-mark lv-away', '87.5%', '0%']);
        await page.tell({ question: '', squares: null, screen: false });
        assert.deepStrictEqual(marks(), []);
    },

    async 'a challenge is asked about once'() {
        const page = await open(on({ challenge: { id: 'c1', from: 'Eve', clock: '10+5' } }));
        page.window.PicoLichess.setWords({ 'lv.later': 'LATER', 'lv.accept': 'YES', 'lv.decline': 'NO' });
        await page.tell({ challenge: null });
        page.window.PicoGame.refresh();
        await page.tell({ challenge: { id: 'c2', from: 'Eve', clock: '10+5' } });
        await page.press('LATER');
        await page.tell({});
        assert.deepStrictEqual([page.dialog(), page.sent], [undefined, []]);
        await page.press('YES', page.ids('lv-panel'));  // it stays there
        assert.deepStrictEqual(page.sent, ['action=challenge_yes']);
    },

    async 'names are text'() {
        const page = await open(plays({ game: game({ opponent: '<b>Eve</b>' }) }));
        page.window.PicoLichess.setWords({ 'lv.off': 'aus', 'lv.opponent': 'against {name}' });
        await page.tell({ state: 'playing' });
        assert(page.ids('lv-panel').textContent.includes('against <b>Eve</b> (1500)'));
        assert(!sources[0].includes('innerHTML'));
    },

    async 'a refusal is shown'() {
        const page = await open(on());
        page.window.PicoLichess.setWords({ 'lv.reason.wait {n} minutes': 'noch {n} Minuten' });
        page.refuses = 'wait 29 minutes';
        page.window.PicoLichess.off();
        await settle();
        assert.strictEqual(page.window.PicoLichess.line(), 'noch 29 Minuten');
    }
};

(async () => {
    let failed = 0;
    for (const [name, test] of Object.entries(tests)) {
        try { await test(); } catch (error) { failed++; console.error(name + '\n' + error.stack + '\n'); }
    }
    process.exit(failed ? 1 : 0);
})();
