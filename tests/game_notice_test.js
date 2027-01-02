// Runs game-notice.js with a page that is only made up here.
// Called by tests/test_page_sound.py: node game_notice_test.js <game-notice.js> <words as JSON>
// Copyright (C) 2027 riegertbb-cmd and PicoChess contributors.
// This file is part of PicoChess and is licensed under the GNU General Public
// License, version 3 or (at your option) any later version. See LICENSE.
'use strict';
const assert = require('assert');
const fs = require('fs');

const source = fs.readFileSync(process.argv[2], 'utf8');
const words = JSON.parse(process.argv[3]);

function open(sound, keys) {
    const page = { said: [], box: null, timers: [] };
    const state = Object.assign({ remote: false, on: false, itself: false }, sound);
    const window = { PicoSound: {
        isRemote: () => state.remote, isOn: () => state.on, speaksItself: () => state.itself, say: (text) => page.said.push(text)
    } };
    const document = {
        getElementById: () => page.box,
        querySelector: () => keys && { getBoundingClientRect: () => keys },
        createElement: () => ({
            style: {}, setAttribute() {}, remove() { page.box = null; },
            classList: { toggle: (name, yes) => { page.overKeys = yes; } }
        }),
        body: { appendChild: (box) => { page.box = box; } }
    };
    new Function('window', 'document', 'setTimeout', 'clearTimeout', source)(window, document,
        (then, time) => page.timers.push({ then, time }), (id) => { if (id) { page.timers[id - 1].then = () => {}; } });
    window.PicoGameNotice.setWords(words.de);
    page.tell = (what, spoken, silent) => {
        window.PicoGameNotice.needed({ what, spoken, silent });
        return page.box && page.box.textContent;
    };
    return page;
}

// [the sound of the page, spoken, silent at the computer, shown]
[
    [{}, true, false, false],
    [{}, true, true, true],  // the volume is zero
    [{}, false, true, true],
    [{ remote: true }, true, false, true],  // nobody knows whether somebody here hears the computer
    [{ remote: true, on: true }, true, true, false],
    [{ remote: true, on: true }, false, true, true],
    [{ remote: true, on: true, itself: true }, false, true, false]
].forEach(([sound, spoken, silent, shown]) => {
    assert.strictEqual(open(sound).tell(['check'], spoken, silent), shown ? 'Schach!' : null, JSON.stringify([sound, spoken, silent]));
});

const page = open({});
assert.strictEqual(page.tell(['mate', 'white_wins'], false, true), 'Schachmatt. Weiß gewinnt');
assert.strictEqual(page.tell(['illegal'], false, true), 'Ungültiger Zug');
page.timers[0].then();  // that of the mate
assert.ok(page.box);
page.timers[1].then();
assert.strictEqual(page.box, null);
assert.ok(page.timers[0].time > page.timers[1].time);
assert.strictEqual(page.tell(['something new'], false, true), null);

const browser = open({ remote: true, on: true, itself: true });
browser.tell(['check'], false, true);  // said with the move
browser.tell(['time', 'white_wins'], false, true);
assert.deepStrictEqual(browser.said, ['Zeit abgelaufen. Weiß gewinnt']);

// over the keys where there are some, or the board or the clock would be hidden
const placed = open({}, { left: 600, top: 459, width: 424, height: 140 });
placed.tell(['check'], false, true);
assert.ok(placed.overKeys);
assert.deepStrictEqual(placed.box.style, { left: '600px', top: '459px', width: '424px', height: '140px' });
const hidden = open({}, { left: 0, top: 0, width: 0, height: 0 });
hidden.tell(['check'], false, true);
assert.ok(!hidden.overKeys);
assert.strictEqual(hidden.box.style.left, '');
