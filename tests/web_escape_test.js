// Runs the parts of the web page that build HTML from names, comments and results.
// Called by tests/test_web_escape.py: node web_escape_test.js <app.js> <clock.html>
// Copyright (C) 2026 riegertbb-cmd and PicoChess contributors.
// This file is part of PicoChess and is licensed under the GNU General Public
// License, version 3 or (at your option) any later version. See LICENSE.
'use strict';
const assert = require('assert');
const fs = require('fs');
const vm = require('vm');

const app = fs.readFileSync(process.argv[2], 'utf8');
const page = fs.readFileSync(process.argv[3], 'utf8');

/** The source from `start` up to and including the next `end`. */
function cut(source, start, end) {
    const from = source.indexOf(start);
    assert(from >= 0, 'not found: ' + start);
    const to = source.indexOf(end, from);
    assert(to > from, 'no end: ' + start);
    return source.slice(from, to + end.length);
}
const named = (name) => cut(app, 'function ' + name + '(', '\n}\n');

// A value that would become an element of the page if it were not treated as text
const MARKUP = '<b title="x">A & B\'s</b>';
const TEXT = '&lt;b title=&quot;x&quot;&gt;A &amp; B&#39;s&lt;/b&gt;';

let written = '';
const context = {
    $: () => ({ html: (value) => { written = value; } }),
    bindPgnFenLinks() {},
    applyPgnVariationVisibility() {},
    window: {}
};
vm.createContext(context);
vm.runInContext(['escapeHtml', 'headerWord', 'shownName', 'getWebGameHeader', 'writeVariationTree', 'WebExporter'].map(named).join('\n'), context);

// Head of the move list: all seven values of the PGN header that it shows
const fields = ['White', 'WhiteElo', 'Black', 'BlackElo', 'Event', 'Site', 'Date'];
fields.forEach((field) => {
    const header = context.getWebGameHeader({ [field]: MARKUP });
    assert(header.includes(TEXT), field + ' is not escaped: ' + header);
    assert(!header.includes('<b'), field + ': ' + header);
});
assert.strictEqual(
    context.getWebGameHeader({ White: 'Mia', WhiteElo: '1500', Black: 'Müller', BlackElo: '-', Event: '?', Site: '?', Date: '?' }),
    '<h4>Mia (1500) vs Müller (-)</h4><h5>?, ? ?</h5>');

// Result of the PGN header, behind the moves
context.writeVariationTree(null, '', { gameHeader: '', result: MARKUP });
assert(written.includes(TEXT) && !written.includes('<b'), written);
context.writeVariationTree(null, '', { gameHeader: '', result: '1/2-1/2' });
assert(written.includes('>1/2-1/2</span>'), written);

// Comment of a PGN file, after a move and before a variation
['put_comment', 'put_starting_comment'].forEach((method) => {
    const exporter = new context.WebExporter();
    exporter[method](MARKUP);
    assert(String(exporter).includes(TEXT) && !String(exporter).includes('<b'), String(exporter));
});

// List of the games database: DataTables reads a cell without a renderer as HTML
let table = null;
const asText = { display: 'the renderer of DataTables for plain text' };
const jquery = () => ({ DataTable: (options) => { table = options; return { on() {} }; } });
jquery.fn = { dataTable: { render: { text: () => asText } } };
const games = { $: jquery, GAMES_SERVER_PREFIX: '', lichessFairPlayLock: () => false };
vm.createContext(games);
vm.runInContext(named('escapeHtml') + cut(app, "var gameDataTable = $('#GameTable')", '\n});\n'), games);
assert.deepStrictEqual(Array.from(table.columns, (column) => column.data), ['white', 'black', 'result', 'event']);
table.columns.forEach((column) => {
    if (column.data === 'result') {
        assert.strictEqual(column.render(MARKUP), TEXT);
        assert.strictEqual(column.render('1/2-1/2'), '½');
    } else {
        assert.strictEqual(column.render, asText, column.data);
    }
});

// Player name in the menu (Game > Player)
function element() {
    return {
        children: [], parts: {}, style: {}, markup: '', textContent: '',
        set innerHTML(value) { this.markup = value; this.parts = {}; },
        get innerHTML() { return this.markup; },
        querySelector(name) { return this.parts[name] || (this.parts[name] = element()); },
        appendChild(child) { this.children.push(child); },
        addEventListener() {}
    };
}
const elements = {};
const menu = {
    document: { getElementById: (id) => elements[id] || (elements[id] = element()), createElement: element },
    window: { _picoSystemInfo: { user_name: MARKUP, user_elo: MARKUP } }
};
vm.createContext(menu);
vm.runInContext(cut(page, 'function showPlayerOpts()', '\n            }\n') + 'showPlayerOpts();', menu);
const buttons = elements['ovl-game-opt-list'].children;
assert.strictEqual(buttons.length, 2);
buttons.forEach((button) => {
    assert(!button.innerHTML.includes('<b'), button.innerHTML);
    assert.strictEqual(button.querySelector('.picker-sub').textContent, MARKUP);
});

console.log('ok');
