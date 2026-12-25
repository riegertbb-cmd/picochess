/* Runs the script of clockview/chessclock.html with stand-ins for the browser, the drawing and the connection.
   Started by tests/test_clockview.py. Copyright (C) 2026 Andreas Rieger and Claude (AI by Anthropic).
   This file is part of PicoChess and is licensed under the GNU General Public License, version 3 or (at your option)
   any later version. See LICENSE. */
'use strict';
var assert = require('assert');
var fs = require('fs');

function node() {
    var n = {
        style: {}, textContent: '', children: [], attributes: {}, listeners: {},
        classList: { add: function () {}, remove: function () {}, toggle: function () {}, contains: function () { return false; } },
        appendChild: function (child) { n.children.push(child); },
        append: function () {},
        setAttribute: function (key, value) { n.attributes[key] = value; },
        getAttribute: function (key) { return n.attributes[key]; },
        hasAttribute: function (key) { return key in n.attributes; },
        addEventListener: function (type, call) { n.listeners[type] = call; },
        querySelector: node,
        closest: function () { return n; }
    };
    return n;
}
var nodes = {}, listeners = {}, timers = [], sockets = [];
global.document = {
    getElementById: function (id) { nodes[id] = nodes[id] || node(); return nodes[id]; },
    querySelectorAll: function () { return []; },
    querySelector: node,
    createElement: node,
    addEventListener: function (type, call) { listeners[type] = call; }
};
global.location = { protocol: 'http:', host: 'clock' };
global.setTimeout = function (call) { timers.push(call); return timers.length; };
global.setInterval = function () {};  // the report of every second does not come here
global.AnalogClock = function () { return { draw: function () {}, half: node, bindEqual: function () {} }; };
global.WebSocket = function () {
    var socket = { readyState: 1, sent: [], send: function (text) { socket.sent.push(JSON.parse(text)); }, close: function () {} };
    sockets.push(socket);
    return socket;
};
WebSocket.OPEN = 1;

var source = fs.readFileSync(process.argv[2], 'utf8').split('<script>').pop().split('</script>')[0];
new Function(source.replace(/\{% raw choices %\}/, '[]'))();

var side = { color: 'white', time: '5:00', moves: 0, seen: 'idle 0' };
var state = JSON.stringify({ phase: 'idle', face: 'analog', face_chosen: 'analog', setting: '5 min', periods: 1,
                             sides: { left: side, right: side },
                             game: { mode: 'switch', remind: false, stage: 'off', board: 'none', notice: '', squares: '', promotion: false, plies: 0 } });
assert.strictEqual(sockets.length, 1);
sockets[0].onmessage({ data: state });
assert.deepStrictEqual(sockets[0].sent, []);
var button = node();
button.setAttribute('data-set', '');
listeners.click({ target: button });
assert.deepStrictEqual(sockets[0].sent, [{ cmd: 'here', setting: true }]);

// The connection breaks while the hands are being set. The new one says so at once, not with the next second.
sockets[0].onclose();
timers.pop()();
assert.strictEqual(sockets.length, 2);
sockets[1].onmessage({ data: state });
assert.deepStrictEqual(sockets[1].sent, [{ cmd: 'here', setting: true }]);
nodes['btn-set-done'].onclick();
assert.deepStrictEqual(sockets[1].sent.pop(), { cmd: 'here', setting: false });
console.log('ok');
