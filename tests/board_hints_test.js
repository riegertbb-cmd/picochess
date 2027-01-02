// Runs static/js/board-hints.js with a page and a view that are only made up here.
// Called by tests/test_board_hints.py: node board_hints_test.js <board-hints.js>
// Copyright (C) 2026 Andreas Rieger und Claude (KI von Anthropic)
// This file is part of the PicoChess fork riegertbb-cmd/picochess.
// License: GPL-3.0-or-later, see LICENSE.
'use strict';
const assert = require('assert');
const fs = require('fs');
const vm = require('vm');

const source = fs.readFileSync(process.argv[2], 'utf8');

function open(ivory) {
    const page = { calls: [], events: 0, places: {}, classes: new Set(['natural-wood', 'fantasy']), observe: null };
    const element = (name) => ({
        name, children: [], listeners: {}, hidden: false, textContent: '',
        appendChild(child) { this.children.push(child); },
        setAttribute() {},
        addEventListener(kind, then) { this.listeners[kind] = then; },
        querySelector: () => page.places.container,
        classList: { contains: (value) => page.classes.has(value) }
    });
    page.places = { container: element('container'), xboardsection: element('section'), boardcontrol: element('control') };
    if (ivory) { page.places.ivory = element('ivory'); }
    page.window = { chessground1: { state: { orientation: 'white' } }, webExploreMovesActive: false };
    page.window.PicoBoardView = {
        create(place, options) {
            Object.assign(page, { place, options });
            return {
                show: (picture) => page.calls.push(picture), clear: () => page.calls.push(null),
                setBlink: (on) => { page.blink = on; }, setPieceSet: (name) => { page.pieceSet = name; }
            };
        }
    };
    vm.runInNewContext(source, {
        window: page.window,
        document: {
            getElementById: (id) => page.places[id],
            querySelector: () => page.places.ivory || null,
            createElement: element,
            dispatchEvent: () => { page.events += 1; }
        },
        MutationObserver: class { constructor(then) { page.observe = then; } observe() {} },
        Event: class {},
        Object
    });
    page.hints = page.window.PicoBoardHints;
    page.last = () => page.calls[page.calls.length - 1];
    return page;
}

const WRONG = { board: 'x', count: 1, stay: false, blink: true, say: 'a' };
const APP = { board: 'x', count: 0, stay: true, blink: false, say: '' };

// Nothing is put into the page before there is something to show
let page = open(false);
page.hints.show(null);
assert.strictEqual(page.place, undefined);
page.hints.refresh();
page.hints.show(WRONG);
assert.strictEqual(page.places.container.children[0], page.place);
assert.strictEqual(page.options.pieceSet, 'fantasy');
assert.strictEqual(page.options.coordinates, true);
assert.strictEqual(page.last().flipped, false);
assert.strictEqual(page.blink, true);

// The words: under the board in the classic look
const strip = page.places.boardcontrol.children[0];
page.options.onSay('Rook');
assert.deepStrictEqual([strip.textContent, strip.hidden, page.hints.words, page.events], ['Rook', false, 'Rook', 1]);
page.options.onSay('');
assert(strip.hidden);

// The board of the page is turned, or gets other pieces; other changes mean nothing
let before = page.calls.length;
page.observe();
assert.strictEqual(page.calls.length, before);
page.window.chessground1.state.orientation = 'black';
page.observe();
assert.strictEqual(page.last().flipped, true);
page.classes.delete('fantasy');
page.classes.add('merida');
page.observe();
assert.strictEqual(page.pieceSet, 'merida');

// A tap takes hints away until the pieces stand right again
const tap = () => page.place.listeners.click({ stopPropagation() {} });
tap();
assert.strictEqual(page.last(), null);
page.hints.show(Object.assign({}, WRONG, { board: 'y' }));
assert.strictEqual(page.last(), null);
page.hints.show(null);
page.hints.show(WRONG);
assert.strictEqual(page.last().board, 'x');

// Moves that are tried in the browser are not covered
page.window.webExploreMovesActive = true;
page.hints.refresh();
assert.strictEqual(page.last(), null);
page.window.webExploreMovesActive = false;
page.hints.refresh();
assert.strictEqual(page.last().board, 'x');

// The lamps of an app stay, whatever is tapped or tried
page.hints.show(APP);
assert.strictEqual(page.blink, false);
tap();
page.window.webExploreMovesActive = true;
page.hints.refresh();
assert.strictEqual(page.last().stay, true);

// In the look "Ivory and Black" the page has a place for the words, and coordinates of its own
page = open(true);
page.hints.show(WRONG);
assert.strictEqual(page.places.ivory.children[0], page.place);
assert.strictEqual(page.options.coordinates, false);
assert.strictEqual(page.places.boardcontrol.children.length, 0);
page.options.onSay('Rook');
assert.strictEqual(page.hints.words, 'Rook');
console.log('ok');
