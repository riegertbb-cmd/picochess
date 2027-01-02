// Runs static/js/boardview.js with a page and timers that are only made up here.
// Called by tests/test_boardview.py: node boardview_test.js <boardview.js> <pictures.json>
// Copyright (C) 2026 riegertbb-cmd and PicoChess contributors.
// This file is part of PicoChess and is licensed under the GNU General Public
// License, version 3 or (at your option) any later version. See LICENSE.
'use strict';
const assert = require('assert');
const fs = require('fs');
const vm = require('vm');

const source = fs.readFileSync(process.argv[2], 'utf8');
const pictures = JSON.parse(fs.readFileSync(process.argv[3], 'utf8'));

function open(options) {
    const timers = new Map();
    let next = 1;
    const said = [];
    const classes = new Set();
    const box = {
        innerHTML: '', hidden: false, className: '',
        classList: { toggle: (name, on) => { if (on) { classes.add(name); } else { classes.delete(name); } } }
    };
    const window = {};
    vm.runInNewContext(source, {
        window: window,
        document: { createElement: () => box },
        setTimeout: (then, delay) => { timers.set(next, { then, delay }); return next++; },
        clearTimeout: (id) => timers.delete(id),
        JSON, Object, Number, String, Math
    });
    const view = window.PicoBoardView.create({ appendChild: () => {} },
        Object.assign({ onSay: (text) => said.push(text) }, options));
    const fire = () => {
        const due = [...timers.values()];
        timers.clear();
        due.forEach((timer) => timer.then());
        return due;
    };
    return { view, box, said, timers, fire, classes };
}

const count = (text, part) => text.split(part).length - 1;
const ids = () => [...page.timers.keys()].join();
let page;

// Hints wait, and then are drawn with arrows and words
page = open({ delay: 700 });
page.view.show(pictures.move);
assert(page.box.hidden, 'nothing while the pieces may still be moving');
assert.strictEqual(page.fire()[0].delay, 700);
assert(!page.box.hidden);
assert.strictEqual(count(page.box.innerHTML, 'class="bv-mark bv-from"'), 1);
assert.strictEqual(count(page.box.innerHTML, 'class="bv-mark bv-to"'), 1);
assert.strictEqual(count(page.box.innerHTML, 'class="bv-arrow"'), 1);
assert.strictEqual(count(page.box.innerHTML, '<rect x='), 64 + 2);  // the squares and two frames
assert.strictEqual(page.said[page.said.length - 1], pictures.move.say);

// Once shown, a change is drawn at once, and nothing left hides the view
page.view.show(pictures.other);
assert.strictEqual(page.timers.size, 0);
assert.strictEqual(count(page.box.innerHTML, 'class="bv-mark bv-remove"'), 1);
page.view.show(pictures.right);
assert(page.box.hidden && page.box.innerHTML === '');
assert.strictEqual(page.said[page.said.length - 1], '');
page.view.show(pictures.move);
assert(page.box.hidden, 'a new difference waits again');

// The same picture again does not start the wait anew, a moved piece does
page = open();
page.view.show(pictures.move);
const first = ids();
page.view.show(JSON.parse(JSON.stringify(pictures.move)));
assert.strictEqual(ids(), first);
page.view.show(pictures.other);
assert.notStrictEqual(ids(), first);
assert.strictEqual(page.timers.size, 1);
page.view.show(pictures.right);
assert.strictEqual(page.timers.size, 0, 'put right in time: no hint at all');
assert(page.box.hidden);

// The hand has finished a move: hints go away and wait again. The same pieces once more change nothing.
page = open();
page.view.show(pictures.move);
page.fire();
const finished = Object.assign({}, pictures.other, { anew: true, wait: 5000 });
page.view.show(finished);
assert(page.box.hidden, 'nobody is asked to undo a move that is about to be taken');
assert.strictEqual(page.said[page.said.length - 1], '');
assert.strictEqual(page.fire()[0].delay, 5000);
assert(!page.box.hidden);
page.view.show(Object.assign({}, finished, { flipped: true }));
assert(!page.box.hidden && page.timers.size === 0);
page.view.show(pictures.right);
assert(page.box.hidden);

// Lamps are shown at once, hints join them later
page = open();
page.view.show(pictures.lamps);
assert(!page.box.hidden);
assert.strictEqual(count(page.box.innerHTML, 'class="bv-mark bv-lamp"'), 2);
assert.strictEqual(page.timers.size, 0);
page.view.show(pictures.both);
assert.strictEqual(count(page.box.innerHTML, 'bv-mark bv-lamp'), 2);
assert.strictEqual(count(page.box.innerHTML, 'bv-mark bv-from'), 0);
assert.strictEqual(count(page.box.innerHTML, 'bv-arrow'), 0);
page.fire();
assert.strictEqual(count(page.box.innerHTML, 'bv-mark bv-from'), 1);

// clear() forgets the wait
page = open();
page.view.show(pictures.move);
page.view.clear();
assert.strictEqual(page.timers.size, 0);
assert(page.box.hidden);

// Swapped pieces: two arrows, and two frames on each square
page = open({ delay: 0 });
page.view.show(pictures.swap);
page.fire();
assert.strictEqual(count(page.box.innerHTML, 'class="bv-arrow"'), 1, 'one arrow with two heads');
assert.strictEqual(count(page.box.innerHTML.split('class="bv-arrow"')[1], '<path '), 2);
assert.strictEqual(count(page.box.innerHTML, '<rect x='), 64 + 4);
assert.strictEqual(count(page.box.innerHTML, 'class="bv-coming"'), 2);

// Many moves: all marks, only the first arrows
page = open();
page.view.show(pictures.many);
page.fire();
assert.strictEqual(count(page.box.innerHTML, 'class="bv-arrow"'), 6);
assert.strictEqual(count(page.box.innerHTML, 'bv-mark bv-from'), 8);

// With "stay" the view remains while an app lets its lamps blink, and the same picture is not drawn anew
page = open();
page.view.show(pictures.lit);
let drawings = 0;
let markup = page.box.innerHTML;
Object.defineProperty(page.box, 'innerHTML', { get: () => markup, set: (value) => { drawings += 1; markup = value; } });
page.view.show(pictures.lit);
assert.strictEqual(drawings, 0);
page.view.show(pictures.unlit);
assert(!page.box.hidden && drawings === 1);
assert.strictEqual(count(markup, 'bv-lamp'), 0);
assert.strictEqual(count(markup, '<image '), 1);
assert.strictEqual(count(markup, '<text '), 16);
page = open({ coordinates: false });
page.view.show(pictures.lit);
assert.strictEqual(count(page.box.innerHTML, '<text '), 0);

// Black at the bottom: a8 is at the lower right corner
page = open();
page.view.show(pictures.flipped);
page.fire();
assert(page.box.innerHTML.includes('href="/static/css/chessground/images/pieces/merida/wR.svg" x="0" y="0"'), 'h1 is at the top left');

// Blinking can be switched off, another piece set chosen
page = open({ blink: false, pieceSet: 'cburnett' });
assert(page.classes.has('bv-calm'));
page.view.setBlink(true);
assert(!page.classes.has('bv-calm'));
page.view.show(pictures.lamps);
assert(page.box.innerHTML.includes('pieces/cburnett/'));
page.view.setPieceSet('../x');
assert(page.box.innerHTML.includes('pieces/cburnett/'));
page.view.setPieceSet('fantasy');
assert(page.box.innerHTML.includes('pieces/fantasy/'));

// Nothing from outside gets into the markup
page = open();
page.view.show({
    board: '8/8/8/8/8/8/8/<script>', marks: [{ square: '"><script>', kind: 'lamp' }, { square: 'a1', kind: 'lamp' }],
    arrows: [['a1', '<b>']]
});
assert(!page.box.innerHTML.includes('script'));
assert(!page.box.innerHTML.includes('<b>'));
console.log('ok');
