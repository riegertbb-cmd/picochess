// Runs the script of the look "Ivory and Black" with a page that is only made up here.
// Called by tests/test_ivory.py: node ivory_page_test.js <ivory.js> <chess960.min.js>
// Copyright (C) 2026 riegertbb-cmd and PicoChess contributors.
// This file is part of PicoChess and is licensed under the GNU General Public
// License, version 3 or (at your option) any later version. See LICENSE.
'use strict';
const assert = require('assert');
const fs = require('fs');
const vm = require('vm');

const source = fs.readFileSync(process.argv[2], 'utf8');
const end = source.indexOf('    buildGame();\n    loadSettings();');
assert(end > 0, 'the script starts in another way now');
const body = source.slice(source.indexOf("'use strict';"), end) + `
    return { complete, describe, whatToSay, names, runningGame, liveNode, readClock, listen, loadSettings, refresh, show, showHands, part, times, dials,
             draw: function () { draw(); }, setReady: function () { ready = true; }, setWords: function (catalog) { words = catalog; } };`;

const rules = {};
vm.runInNewContext(fs.readFileSync(process.argv[3], 'utf8') + '\nthis.Chess = Chess;', rules);
const START = 'rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1';

/** A page with the functions and variables of app.js that the look uses. */
function open(fetch) {
    const elements = {};
    const observers = [];
    const timers = new Map();
    let nextTimer = 1;
    let menu = false;
    const element = function () {
        return {
            textContent: '', parts: {}, dataset: {}, parentNode: { classList: { contains: () => false } }, hidden: false, style: {}, offsetWidth: 0, scrollTop: 0, scrollHeight: 0,
            classes: new Set(),
            classList: { contains: () => false, toggle: () => {} },
            querySelector(name) { return this.parts[name] || null; },
            querySelectorAll: () => [], addEventListener: () => {}
        };
    };
    const byId = (id) => elements[id] || (elements[id] = element());
    const window = {
        Chess: rules.Chess, chessGameType: 0, livePgnTreeActive: true, webExploreMovesActive: false,
        _picoSystemInfo: {}, analysis: false,
        localizeSanPieceLetters: (san) => san, analysisClockLanguage: () => 'en', isAnalysisClockMode: () => analysing,
        isCurrentPicoLivePosition: () => window.currentPosition === window.fenHash.last,
        dispatchEvent: () => {}, matchMedia: () => ({ matches: false, addEventListener: () => {} }), PicoBoardHints: { words: '' },
        PicoLichess: { line: () => lichess.line, isOn: () => Boolean(lichess.line), isBlank: () => lichess.blank, nobody: () => 'nobody', account: () => 'Account', searchWord: () => 'game.new' }, PicoScreenPlay: { isOn: () => onScreen }, PicoGame: { ownSide: () => 'white', drawIsOffered: () => offered, isOver: () => false, isOff: () => false },
        loadGame(lines, options) {
            window.livePgnTreeActive = (options || {}).livePgnTree !== false;
            window.gameHistory = tree(lines.moves, lines.headers.Result);
            window.setHeaders(lines.headers);
        },
        setHeaders(headers) { window.gameHistory.originalHeader = headers; window.gameHistory.result = headers.Result; }
    };
    let analysing = false;
    let offered = false;
    const lichess = { line: '', blank: false };
    let onScreen = false;  // playing on the screen although a board is set
    ['highlightBoard', 'removeHighlights', 'updateStatus', 'updateWebExploreButton', 'syncClockControls',
        'setClockMenuActive', 'getAllInfo'].forEach((name) => { window[name] = () => {}; });
    /** Moves as [from, to, san] or complete ones, one after the other. */
    function tree(moves, result) {
        const root = { fen: START, previous: null, variations: [], result: result };
        let last = root;
        moves.forEach((move) => {
            const node = { move: move, fen: move.fen, previous: last, variations: [] };
            last.variations = [node];
            last = node;
        });
        window.fenHash = { last: last };
        window.currentPosition = last;
        return root;
    }
    const look = new Function('window', 'document', 'MutationObserver', 'Event', 'fetch', 'setTimeout', 'clearTimeout', body)(
        window,
        { getElementById: byId, querySelector: () => (menu ? element() : null), querySelectorAll: () => [], documentElement: {}, addEventListener: () => {} },
        class { constructor(then) { this.then = then; } observe(target) { observers.push([target, this.then]); } },
        class {},
        fetch || (() => new Promise(() => {})),
        (then) => { timers.set(nextTimer, then); return nextTimer++; },
        (id) => timers.delete(id)
    );
    const words = {};
    ['no_server', 'no_board', 'trying', 'earlier', 'other_game', 'starts', 'plays', 'played', 'move', 'draw_offered'].forEach((word) => { words[word] = word; });
    look.setWords(words);
    look.listen();
    return {
        look, window, byId, timers, tree,
        analyse(on) { analysing = on; },
        offerDraw(on) { offered = on; },
        openMenu(on) { menu = on; },
        playOnScreen(on) { onScreen = on; },
        write(id, text) {
            byId(id).textContent = text;
            observers.filter(([target]) => target === byId(id)).forEach(([, then]) => then([]));
        },
        play(moves) {
            const game = new rules.Chess(START, 0);
            window.loadGame({
                headers: { White: 'Mia', Black: 'Engine', Result: '*' },
                moves: moves.map((san) => Object.assign(game.move(san), { fen: game.fen() }))
            });
        }
    };
}

/** draw() needs the whole page; what it does before whatToSay() is enough here. */
function say(page, message) {
    try { page.look.draw(); } catch (error) { assert(/undefined/.test(error.message), error.stack); }
    return page.look.whatToSay(message || '');
}

const tests = {
    'the times belong to the colours, not to the sides'() {
        const page = open();
        const text = page.byId('DGTClockText');
        text.parts = { '.ctime-black': { textContent: '0:09.00' }, '.ctime-white': { textContent: '1:01.00' } };
        assert.strictEqual(page.look.readClock(), '');
        assert.deepStrictEqual(page.look.times, { white: '1:01:00', black: '9:00' });
    },

    'a game from the list leaves names, result and position of the running game alone'() {
        const page = open();
        page.play(['e4', 'e5']);
        const running = page.window.gameHistory;
        page.window.loadGame({
            headers: { White: 'Kramnik', Black: 'Leko', Result: '1-0' }, moves: [{ from: 'd2', to: 'd4', san: 'd4', fen: 'x' }]
        }, { livePgnTree: false });
        assert.deepStrictEqual(page.look.names(), { white: 'Mia', black: 'Engine' });
        assert.strictEqual(page.look.runningGame(), running);
        assert.strictEqual(page.look.runningGame().result, '*');
        assert.strictEqual(page.look.liveNode().move.san, 'e5');
        assert.deepStrictEqual([say(page).text, say(page).back], ['other_game', true]);
        page.window.setHeaders({ White: 'Mia', Black: 'Engine', Result: '0-1' });  // the running game ends meanwhile
        assert.strictEqual(page.look.runningGame().result, '0-1');
        page.play(['e4', 'e5', 'Nf3']);
        assert.strictEqual(page.look.liveNode().move.san, 'Nf3');
        assert.strictEqual(say(page).back, false);
    },

    'moves of variants come without piece and colour'() {
        const page = open();
        const move = (from, to, san, fen) => page.look.complete({ from, to, san }, fen);
        const after = 'rnbqkbnr/pppppppp/8/8/4P3/8/PPPP1PPP/RNBQKBNR b KQkq - 0 1';
        assert.deepStrictEqual(move('e7', 'e5', 'e5', after), {
            from: 'e7', to: 'e5', san: 'e5', color: 'b', piece: 'p', captured: false
        });
        const queen = move('d1', 'h5', '', 'rnbqkbnr/pppp1pp1/8/4p2p/4P3/8/PPPP1PPP/RNBQKBNR w KQkq h6 0 3');
        assert.deepStrictEqual([queen.color, queen.piece, queen.captured], ['w', 'q', true]);
        assert.strictEqual(move('e5', 'd6', '', '4k3/8/8/3pP3/8/8/8/4K3 w - d6 0 1').captured, true);
        assert.strictEqual(move('e1', 'h1', 'O-O', '4k3/8/8/8/8/8/8/4K2R w K - 0 1').captured, false);
        const known = { piece: 'n', color: 'w' };
        assert.strictEqual(page.look.complete(known, after), known);
    },

    'only a lost connection is told, not a question without an answer'() {
        const page = open();
        page.play(['e4']);
        page.write('DGTClockStatus', 'error');
        assert.strictEqual(say(page).text, 'played');
        page.write('DGTClockStatus', 'connecting…');
        assert.strictEqual(say(page, 'message').text, 'no_server');
        page.write('DGTClockStatus', 'error');
        assert.strictEqual(say(page).text, 'no_server');
        page.window.getAllInfo();
        assert.strictEqual(say(page).text, 'played');
    },

    'an announced move stays while somebody looks at earlier positions'() {
        const page = open();
        page.play(['e4']);
        page.window._picoSystemInfo.pending_engine_move = true;
        page.window.highlightBoard('e7e5', 'computer');
        assert.deepStrictEqual([say(page).text, say(page).move], ['plays', 'e5']);
        page.window.currentPosition = page.window.gameHistory;  // one step back
        page.window.removeHighlights();
        assert.deepStrictEqual([say(page).move, say(page).back], ['e5', true]);
        page.window.currentPosition = page.window.fenHash.last;
        assert.strictEqual(say(page).move, 'e5');
        assert.deepStrictEqual([say(page, '-0.32').text, say(page, '-0.32').move], ['-0.32', 'e5']);
        page.window._picoSystemInfo.pending_engine_move = false;  // a takeback
        assert.strictEqual(say(page).move, 'e4');
        page.window._picoSystemInfo.pending_engine_move = true;
        assert.strictEqual(say(page).move, 'e4');
    },

    'the move is announced for the current position, also when the page shows another one'() {
        const page = open();
        page.play(['e4']);
        page.window.currentPosition = page.window.gameHistory;
        page.window._picoSystemInfo.pending_engine_move = true;
        page.window.highlightBoard('g8f6', 'computer');
        assert.strictEqual(say(page).move, 'Nf6');
    },

    'a draw offer is told together with the move that came with it'() {
        const page = open();
        page.play(['e4', 'e5']);
        page.offerDraw(true);
        assert.deepStrictEqual([say(page).text, say(page).move], ['draw_offered', '']);
        page.window._picoSystemInfo.pending_engine_move = true;
        page.window.highlightBoard('g1f3', 'computer');
        assert.deepStrictEqual([say(page).text, say(page).move], ['draw_offered', 'Nf3']);
        page.offerDraw(false);
        assert.strictEqual(say(page).text, 'plays');
    },

    'who plays on the screen does not read that there is no board'() {
        const page = open();
        page.tree([]);
        page.byId('picoFooterDgt').classList = { contains: () => true, toggle() {} };
        assert.strictEqual(page.look.whatToSay('').text, 'no_board');
        page.playOnScreen(true);
        assert.strictEqual(page.look.whatToSay('').text, 'starts');
    },

    'squares that are lit without an announced move say nothing'() {
        const page = open();
        page.play(['e4']);
        page.window.highlightBoard('e7e5', 'computer');
        assert.strictEqual(say(page).move, 'e4');
    },

    'an answer is seen at an earlier position, too, but not the standing evaluation'() {
        const page = open();
        page.play(['e4', 'e5']);
        page.window.currentPosition = page.window.gameHistory;
        assert.deepStrictEqual([say(page, 'Nf3').text, say(page, 'Nf3').back], ['Nf3', true]);
        page.analyse(true);
        assert.strictEqual(say(page, '+0.32').text, 'earlier');
    },

    async 'one question for the settings at a time'() {
        let asked = 0;
        const page = open(() => { asked++; return Promise.reject(new Error('no server')); });
        for (let i = 0; i < 5; i++) { page.look.loadSettings(); }
        await new Promise((then) => setImmediate(then));
        assert.strictEqual(asked, 5);
        assert.strictEqual(page.timers.size, 1);
    },

    'nothing is drawn before everything is built'() {
        const page = open();
        page.look.refresh();
        assert.strictEqual(page.timers.size, 0);
        page.look.setReady();
        page.look.refresh();
        assert.strictEqual(page.timers.size, 1);
    },

    'a page that is opened behind a text knows the times'() {
        const page = open();
        const text = page.byId('DGTClockText');
        text.parts = {};
        text.textContent = 'e2-e4';
        page.look.readClock();
        assert.strictEqual(page.look.times.white, null);
        page.window._picoSystemInfo.clock_times = { white: '1:02.05', black: '0:00.09' };
        page.look.readClock();
        assert.deepStrictEqual(page.look.times, { white: '1:02:05', black: '0:09' });
        page.window._picoSystemInfo.clock_times = { white: '0:30.00', black: '0:30.00' };
        page.look.readClock();  // from now on the page has times of its own
        assert.deepStrictEqual(page.look.times, { white: '1:02:05', black: '0:09' });
    },

    'the hands follow the times of the page'() {
        const page = open();
        const look = page.look;
        const marks = () => {
            const all = new Set();
            return { has: (name) => all.has(name), contains: (name) => all.has(name), toggle: (name, on) => { all[on ? 'add' : 'delete'](name); } };
        };
        const drawn = [];
        look.part.root = { classList: marks() };
        ['white', 'black'].forEach((colour) => {
            look.part[colour] = { classList: marks() };
            look.part[colour + 'Time'] = { textContent: '' };
            const clock = { place: (dial, glide, runs) => drawn.push([colour, dial, glide, runs]), step: () => drawn.push([colour, 'step']) };
            look.dials[colour] = { room: { classList: marks() }, clock: clock, shown: null };
        });
        const text = page.byId('DGTClockText');
        const info = page.window._picoSystemInfo;
        const at = (white, black) => {
            page.timers.clear();
            drawn.length = 0;
            text.parts = { '.ctime-white': { textContent: white }, '.ctime-black': { textContent: black } };
            look.readClock();
            look.showHands();
            page.timers.forEach((then) => then());
            return drawn.slice();
        };
        const root = look.part.root.classList;
        info.time_control = { mode: 'blitz' };
        assert.deepStrictEqual(at('0:15.00', '0:15.00'), []);  // digits, as delivered
        assert(!root.has('iv-hands'));
        info.clock_hands = { face: 'hands', tick_delay: 100 };
        const six = 6 * 3600;
        assert.deepStrictEqual(at('0:15.00', '1:00.00'), [['white', six - 900, false, false], ['black', six - 3600, false, false]]);
        assert(root.has('iv-hands') && !root.has('iv-no-digits'));
        assert.deepStrictEqual(at('0:15.00', '1:00.00'), []);
        assert.deepStrictEqual(at('0:14.59', '1:00.00'), [['white', six - 899, false, true], ['white', 'step']]);
        assert.deepStrictEqual(at('0:14.56', '1:00.00'), [['white', six - 896, true, false]]);  // no clock runs so fast
        at('0:14.59', '1:00.00');
        assert.deepStrictEqual(at('0:14.57', '1:00.00'), [['white', six - 897, false, true], ['white', 'step']]);
        assert.deepStrictEqual(at('0:20.00', '1:00.00'), [['white', six - 1200, true, false]]);  // set anew: it glides
        assert(look.dials.white.room.classList.has('sweep'));
        info.clock_hands = { face: 'hands-only' };
        at('0:00.01', '1:00.00');
        assert(root.has('iv-no-digits') && !look.part.white.classList.has('iv-fallen'));
        // The clock of the page is ahead: the hand waits a second before 6 until the server says that the time is up
        assert.deepStrictEqual(at('0:00.00', '1:00.00'), []);
        assert(!look.part.white.classList.has('iv-fallen'));
        assert.strictEqual(look.part.whiteTime.textContent, '0:01');
        info.clock_hands = { face: 'hands-only', fallen: ['white'] };
        assert.deepStrictEqual(at('0:00.00', '1:00.00'), [['white', six, false, true], ['white', 'step']]);
        assert(look.part.white.classList.has('iv-fallen') && !look.part.black.classList.has('iv-fallen'));
        at('0:00.01', '1:00.00');  // stopped before its last second
        assert.strictEqual(look.part.whiteTime.textContent, '0:00');
        assert(look.part.white.classList.has('iv-fallen'));
        at('0:00.05', '1:00.00');  // as SET_ANEW in clockhands.py
        assert(look.part.white.classList.has('iv-fallen'));
        at('0:00.06', '1:00.00');  // a new time
        assert(!look.part.white.classList.has('iv-fallen'));
        at('0:00.00', '1:00.00');
        info.time_control = { mode: 'fischer' };
        assert.deepStrictEqual(at('0:00.00', '1:00.00'), []);
        assert(!root.has('iv-hands') && !root.has('iv-no-digits') && !look.part.white.classList.has('iv-fallen'));
        info.time_control = { mode: 'blitz' };
        page.analyse(true);
        assert.deepStrictEqual(at('0:15.00', '1:00.00'), []);
    },

    'the list of moves shows its end when it can be seen again'() {
        const page = open();
        const button = { dataset: {}, parentNode: { classList: { contains: () => false } }, querySelector: () => ({ dataset: {}, setAttribute: () => {} }) };
        Object.assign(page.look.part, { root: { dataset: {} }, history: button, moves: { scrollTop: 0, scrollHeight: 243 } });
        page.look.show('game');
        assert.strictEqual(page.look.part.moves.scrollTop, 243);
    }
};

(async function () {
    for (const [name, test] of Object.entries(tests)) {
        try { await test(); } catch (error) { console.error(name + '\n' + error.stack); process.exitCode = 1; }
    }
}());
