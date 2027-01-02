// Runs screen-play.js with a page that is only made up here: no move of the page may stay without an answer.
// Called by tests/test_screenplay.py: node screen_play_test.js <screen-play.js>
// Copyright (C) 2026 riegertbb-cmd and PicoChess contributors.
// Copyright (C) 2026 Andreas Rieger and Claude (AI by Anthropic)
// This file is part of PicoChess and is licensed under the GNU General Public
// License, version 3 or (at your option) any later version. See LICENSE.
'use strict';
const assert = require('assert');
const source = require('fs').readFileSync(process.argv[2], 'utf8');
const settled = () => new Promise((then) => setTimeout(then, 1));

function element() {
    return {
        children: [], dataset: {}, hidden: false, textContent: '', listeners: {},
        appendChild(child) { this.children.push(child); return child; }, insertBefore(child) { this.children.unshift(child); },
        setAttribute() {}, addEventListener(name, then) { this.listeners[name] = then; }, click() { this.listeners.click(); }
    };
}

/** A page. ``status`` is what the server says, ``answer`` what the next question is answered with. */
function open(status, more) {
    const page = { asked: [], sent: [], said: [], listeners: {}, timers: [], back: 0, explore: [], keys: element(), reply: {}, marks: {} };
    const info = Object.assign({ has_board: true, interaction_mode: 'normal', screen_play: status }, more);
    page.info = info;
    page.document = {
        body: { classList: { toggle(name, on) { page.marks[name] = on; } } },
        createElement: element, getElementById: () => page.classic ? null : {}, querySelector: () => page.keys,
        addEventListener: (name, then) => { page.listeners[name] = then; }
    };
    page.ask = (options) => { page.asked.push(options); return new Promise((then) => { page.answer = then; }); };
    page.ask.isOpen = () => Boolean(page.dialog);
    page.window = {
        _picoSystemInfo: info, chessground1: {}, webExploreMode: true, webExploreMovesActive: false, currentPosition: { fen: 'after w - 0 1' },
        PicoControl: { watches: () => Boolean(page.watches) },
        PicoAsk: page.ask, PicoLichess: { isOn: () => Boolean(page.lichess) }, PicoBoardHints: { refresh() {} },
        PicoGame: {
            say: (text) => page.said.push(text), ownSide: () => 'white', isOver: () => Boolean(page.over), canEnd: () => page.runs !== false,
            resign: () => { page.resigned = true; return Promise.resolve(); }
        },
        isLiveMoveEntryPosition: () => !page.looksBack, canSubmitWebBoardMove: () => info.has_board === false,
        updateChessGround: () => { page.back++; }, goToDGTFen: () => { page.back++; },
        setWebExploreMode: (on) => { page.explore.push(on); page.window.webExploreMode = on; }
    };
    page.fetch = (address, options) => {
        if (!options || !options.method) { return Promise.resolve({ json: () => Promise.resolve(page.server) }); }
        page.sent.push(options.body.get('do'));
        return page.offline ? Promise.reject(new Error('gone')) : Promise.resolve({ json: () => Promise.resolve(page.reply) });
    };
    new Function('window', 'document', 'fetch', 'setTimeout', 'setInterval', source)(
        page.window, page.document, page.fetch, (then) => page.timers.push(then), () => 0);
    page.play = page.window.PicoScreenPlay;
    page.play.setWords({});
    page.tell = (now) => { info.screen_play = Object.assign({}, info.screen_play, now); page.play.refresh(); };
    return page;
}
const MISSING = { on: false, there: false, missing: true, question: '', squares: null, anew: true, anew_failed: false };
const ON = Object.assign({}, MISSING, { on: true, missing: false });
const values = (page) => page.asked[page.asked.length - 1].choices.map((choice) => choice.value);

const tests = {
    async 'a move without a board: yes, and the move counts'() {
        const page = open(MISSING);
        let again = 0;
        const answer = page.play.settleMove('white', () => { again++; });
        assert.deepStrictEqual(values(page), [undefined, 'try', 'anew', 'on']);
        page.reply = { success: true, screen_play: ON, has_board: false };
        page.answer('on');
        assert.strictEqual(await answer, true);
        assert.deepStrictEqual([page.sent, again, page.back, page.explore], [['on'], 1, 0, [false]]);
    },
    async 'answered with no, or tapped away: the piece goes back'() {
        for (const value of ['', undefined]) {
            const page = open(MISSING);
            const answer = page.play.settleMove('white', () => assert.fail('no move'));
            page.answer(value);
            assert.strictEqual(await answer, true);
            assert.deepStrictEqual([page.sent, page.back], [[], 1]);
        }
    },
    async 'the move of the other side does not count, and the piece goes back'() {
        const page = open(MISSING);
        const answer = page.play.settleMove('black', () => assert.fail('no move'));
        page.reply = { success: true, screen_play: ON, has_board: false };
        page.answer('on');
        assert.strictEqual(await answer, true);
        assert.strictEqual(page.back, 1);
    },
    async 'the server refuses or is gone: the piece goes back'() {
        for (const offline of [false, true]) {
            const page = open(MISSING);
            page.offline = offline;
            page.reply = { success: false, error: 'board_is_there', has_board: true, screen_play: Object.assign({}, MISSING, { there: true, missing: false }) };
            const answer = page.play.settleMove('white', () => assert.fail('no move'));
            page.answer('on');
            assert.strictEqual(await answer, true);
            assert.deepStrictEqual([page.back, page.said], [1, offline ? [] : ['screen.board_is_there']]);
        }
    },
    async 'only trying something: asked again at the next move from the game'() {
        const page = open(MISSING);
        const answer = page.play.settleMove('white', () => assert.fail('no move'));
        page.answer('try');
        assert.strictEqual(await answer, false);
        page.window.webExploreMovesActive = true;
        assert.strictEqual(await page.play.settleMove('black'), false);
        assert.strictEqual(page.asked.length, 1);
        page.window.webExploreMovesActive = false;
        page.play.settleMove('white');
        assert.strictEqual(page.asked.length, 2);
    },
    async 'nobody is asked when it is not needed'() {
        const there = Object.assign({}, MISSING, { there: true, missing: false });
        for (const [status, more, page_] of [
            [there, {}, {}], [ON, { has_board: false }, {}], [MISSING, { has_board: false }, {}], [undefined, {}, {}],
            [MISSING, {}, { lichess: true }], [MISSING, {}, { over: true }], [MISSING, {}, { looksBack: true }]
        ]) {
            const page = Object.assign(open(status, more), page_);
            assert.strictEqual(await page.play.settleMove('white'), false);
            assert.strictEqual(page.asked.length, 0);
        }
    },
    async 'the other look says that a move with a board is only tried'() {
        const page = Object.assign(open(Object.assign({}, MISSING, { there: true, missing: false })), { classic: true });
        await page.play.settleMove('white');
        assert.deepStrictEqual(page.said, ['screen.only_tried']);
    },
    async 'pieces can be moved without a board, or nobody would be asked'() {
        const page = open(MISSING);
        page.window.webExploreMode = false;
        page.explore.length = 0;
        page.play.refresh();
        assert.deepStrictEqual(page.explore, [true]);
    },
    async 'before a new game'() {
        for (const [value, begins] of [['on', true], ['', false], ['anew', false]]) {
            const page = open(MISSING);
            assert(page.play.isMissing());
            const ready = page.play.beforeNewGame();
            page.reply = { success: true, screen_play: value === 'on' ? ON : MISSING, has_board: value !== 'on' };
            page.answer(value);
            assert.strictEqual(await ready, begins);
        }
    },
    async 'the board is gone: asked once, and whatever closes the question means waiting'() {
        const page = open(Object.assign({}, MISSING, { question: 'lost' }));
        page.play.refresh();
        assert.strictEqual(page.asked.length, 1);
        assert.deepStrictEqual(values(page), [undefined, 'anew', 'on', 'end']);
        assert(page.asked[0].still());
        page.reply = { success: true, screen_play: Object.assign({}, MISSING, { question: 'waiting' }), has_board: true };
        page.answer('');
        await settled();
        assert.deepStrictEqual(page.sent, ['wait']);
        assert.strictEqual(page.marks['sp-asks'], true);
        assert.strictEqual(page.keys.children[0].children[0].textContent, 'lv.waiting');
        page.keys.children[0].children[1].click();
        assert.deepStrictEqual(page.sent, ['wait', 'ask']);
    },
    async 'answered on another page: nothing is sent'() {
        const page = open(Object.assign({}, MISSING, { question: 'lost' }));
        page.tell({ question: '' });
        assert.strictEqual(page.asked[0].still(), false);
        page.answer('');
        await settled();
        assert.deepStrictEqual(page.sent, []);
    },
    async 'resigning asks once more and comes back'() {
        const page = open(Object.assign({}, MISSING, { question: 'lost' }));
        page.answer('end');
        await settled();
        assert(page.resigned);
        page.play.refresh();
        assert.deepStrictEqual([page.sent.length, page.asked.length], [0, 2]);
    },
    async 'another question is answered first'() {
        const page = open(MISSING);
        page.dialog = true;
        page.tell({ question: 'lost' });
        assert.strictEqual(page.asked.length, 0);
        page.dialog = false;
        page.play.refresh();
        assert.strictEqual(page.asked.length, 1);
    },
    async 'the board is back, and the strip counts the squares'() {
        const page = open(Object.assign({}, ON, { there: true, question: 'back' }), { has_board: false });
        page.reply = { success: true, screen_play: Object.assign({}, ON, { there: true, question: 'moving', squares: [['e2', 'away']] }), has_board: false };
        page.answer('board');
        await settled();
        const text = () => page.keys.children[0].children[0].textContent;
        assert.deepStrictEqual([page.sent, text()], [['board'], 'lv.moving_one']);
        page.tell({ squares: [] });
        assert.strictEqual(text(), 'lv.moving_done');
        page.tell({ question: '' });
        assert.deepStrictEqual([page.keys.children[0].hidden, page.marks['sp-asks']], [true, false]);
    },
    async 'a move that was not taken does not stay on the screen'() {
        for (const [fen, back] of [['after w - 3 9', 0], ['before b - 0 1', 1]]) {
            const page = open(ON, { has_board: false });
            page.window.webExploreMode = false;
            page.server = { fen };
            page.play.checkMove();
            page.timers.pop()();
            await settled();
            assert.deepStrictEqual([page.back, page.said], [back, back ? ['screen.not_taken'] : []]);
        }
    },
    async 'the way back to the board in the question for a new game'() {
        for (const [status, rows] of [[ON, 0], [Object.assign({}, ON, { there: true }), 1], [MISSING, 0]]) {
            const page = open(status, { has_board: !status.on });
            let made = 0;
            page.play.addRow({}, (_body, _label, go, word) => { made++; go(); assert.strictEqual(word, 'screen.to_board'); return {}; });
            assert.deepStrictEqual([made, page.sent.length], [rows, rows]);
        }
    }
};

process.exitCode = 2;  // stays when a test waits for ever, because node ends then
(async () => {
    let failed = 0;
    for (const name of Object.keys(tests)) {
        try { await tests[name](); } catch (error) { console.error(name + '\n' + error.stack); failed = 1; }
    }
    process.exitCode = failed;
})();
