/* Runs the script of clockview/analog.html with a stand-in for the few things of a browser that it uses.
   Started by tests/test_clockview.py. Copyright (C) 2026 Andreas Rieger and Claude (AI by Anthropic).
   This file is part of PicoChess and is licensed under the GNU General Public License, version 3 or (at your option)
   any later version. See LICENSE. */
'use strict';
var assert = require('assert');
var fs = require('fs');

function node(name) {
    var classes = {};
    var n = {
        name: name, children: [], attributes: {}, style: {}, dataset: {}, listeners: {}, textContent: '',
        appendChild: function (child) { n.children.push(child); },
        setAttribute: function (key, value) { n.attributes[key] = value; },
        addEventListener: function (type, call) { n.listeners[type] = call; },
        setPointerCapture: function () {},
        getBoundingClientRect: function () { return { left: 0, top: 0, width: 200, height: 200 }; },
        classList: {
            add: function (c) { classes[c] = true; },
            remove: function (c) { delete classes[c]; },
            toggle: function (c, on) { if (on) { classes[c] = true; } else { delete classes[c]; } },
            contains: function (c) { return !!classes[c]; }
        }
    };
    Object.defineProperty(n, 'className', {
        get: function () { return Object.keys(classes).join(' '); },
        set: function (value) { classes = {}; String(value).split(' ').forEach(function (c) { if (c) { classes[c] = true; } }); }
    });
    return n;
}
global.document = { createElement: node, createElementNS: function (ns, name) { return node(name); } };
var later = [];
global.setTimeout = function (call, ms, argument) { later.push({ call: call, ms: ms, argument: argument }); };

var source = fs.readFileSync(process.argv[2], 'utf8').split('<script>')[1].split('</script>')[0];
var dialSource = fs.readFileSync(process.argv[3], 'utf8');
var AnalogClock = new Function(dialSource + source + 'return AnalogClock;')();

function find(start, wanted) {
    var found = wanted(start) ? [start] : [];
    start.children.forEach(function (child) { found = found.concat(find(child, wanted)); });
    return found;
}
function side(color, leftS, extra) {
    var s = { color: color, left_s: leftS, over_s: 0, dial: 21600 - leftS, flag: '', moves: 0, period: '', time: '',
              to_move: color === 'white' };
    Object.keys(extra || {}).forEach(function (key) { s[key] = extra[key]; });
    return s;
}
function state(phase, white, black, extra) {
    var s = { phase: phase, digits: false, red: true, sides: { left: white, right: black } };
    Object.keys(extra || {}).forEach(function (key) { s[key] = extra[key]; });
    return s;
}

var box = node('div'), sent = [], equal = node('button');
var clock = AnalogClock(box, function (m) { sent.push(m); }, function (key) { return key; });
clock.bindEqual(equal);
function half(at) { return clock.half(at); }
function button(at, text) { return find(half(at), function (n) { return n.name === 'button' && n.textContent === text; })[0]; }
function dial(at) { return find(half(at), function (n) { return n.className === 'dial'; })[0]; }
function flag(at) { return find(half(at), function (n) { return n.style.transition !== undefined && n.style.transform !== undefined && n.name === 'g' && !n.attributes.class; })[0]; }
function star(at) { return find(half(at), function (n) { return n.attributes.class === 'star'; })[0]; }
function plate(at) { return find(half(at), function (n) { return n.className === 'plate'; })[0]; }

// "Both like ..." gives away the time of the side that it names, also after a touch that changes nothing.
clock.draw(state('paused', side('white', 2400), side('black', 40)), true);
assert.strictEqual(equal.textContent, 'equal white');
button('right', '\u22121 min').listeners.click();  // below one minute: the server has nothing to tell
assert.strictEqual(equal.textContent, 'equal black');
equal.listeners.click();
assert.deepStrictEqual(sent.pop(), { cmd: 'equal', at: 'right' });
clock.draw(state('paused', side('white', 0), side('black', 40)), true);
dial('left').listeners.pointerdown({ pointerId: 1, clientX: 100, clientY: 0, preventDefault: function () {} });
assert.strictEqual(equal.textContent, 'equal white');
assert.strictEqual(equal.disabled, true);

// At the end stop of one minute the hand rests; it does not jump between 1:00 and 1:10.
function at(degrees) {
    var a = degrees * Math.PI / 180;
    return { pointerId: 2, type: 'pointerup', clientX: 100 + 80 * Math.sin(a), clientY: 100 - 80 * Math.cos(a) };
}
box = node('div');
clock = AnalogClock(box, function (m) { sent.push(m); }, function (key) { return key; });
clock.draw(state('paused', side('white', 250), side('black', 300)), true);
var grab = at(0);
grab.preventDefault = function () {};
dial('left').listeners.pointerdown(grab);
for (var a = 6; a <= 40; a += 6) { dial('left').onpointermove(at(a)); }
var shown = [];
[41, 40, 42, 41, 43].forEach(function (d) { dial('left').onpointermove(at(d)); shown.push(plate('left').textContent); });
shown.forEach(function (text) { assert.strictEqual(text, 'white: remaining 1 min'); });
dial('left').onpointerup(at(43));
assert.deepStrictEqual(sent.pop(), { cmd: 'hands', at: 'left', by: -4 });

// The flag sign and red only for a time that is up; with the red display off the sign stays.
box = node('div');
clock = AnalogClock(box, function () {}, function (key) { return key; });
clock.draw(state('running', side('white', 0, { flag: 'fallen', over_s: 2 }), side('black', 100)), false);
assert.ok(half('left').classList.contains('alarm'));
assert.ok(plate('left').textContent.indexOf('\u2691') === -1 && plate('left').textContent.indexOf('flag') === 0);
clock.draw(state('running', side('white', 0, { flag: 'fallen', over_s: 2 }), side('black', 100), { red: false }), false);
assert.ok(!half('left').classList.contains('alarm'));
assert.ok(plate('left').textContent.indexOf('flag') === 0);
clock.draw(state('running', side('white', 3600, { flag: 'period', period: '2/2' }), side('black', 100)), false);
assert.ok(!half('left').classList.contains('alarm'));

// The hand catches the flag five minutes before the full hour, not earlier and not later.
[[301, true], [290, false]].forEach(function (time) {
    clock.draw(state('running', side('white', time[0]), side('black', 1000)), false);
    assert.strictEqual(flag('left').style.transform.replace('-0.000', '0.000') === 'rotate(0.000deg)', time[1], String(time[0]));
});

// DGT 06: the hands of the other side are turned back at the control. They glide, and its flag glides with them; the
// flag of the side whose period ended falls.
box = node('div');
clock = AnalogClock(box, function () {}, function (key) { return key; });
clock.draw(state('running', side('white', 1), side('black', 100)), false);
assert.notStrictEqual(flag('right').style.transform, 'rotate(0.000deg)');
var turned = star('left').style.transform;
clock.draw(state('running', side('white', 1800, { flag: 'period', dial: 19800 }), side('black', 1900, { dial: 19700 })), false);
assert.ok(half('right').classList.contains('sweep'));
assert.ok(!half('left').classList.contains('sweep'));
assert.ok(flag('left').style.transition.indexOf('.22s') > 0);
assert.ok(flag('right').style.transition.indexOf('.8s') > 0);
assert.notStrictEqual(star('left').style.transform, turned);  // the star steps on over the jump
// With the tick on, the star waits for its sound; without it, it steps at once.
box = node('div');
clock = AnalogClock(box, function () {}, function (key) { return key; });
var ticking = { tick: true, tick_delay: 120 };
clock.draw(state('running', side('white', 60), side('black', 100), ticking), false);
var before = star('left').style.transform;
later = [];
clock.draw(state('running', side('white', 59), side('black', 100), ticking), false);
assert.strictEqual(star('left').style.transform, before);
assert.strictEqual(later.length, 1);
assert.strictEqual(later[0].ms, 120);
later[0].call();
assert.strictEqual(star('left').style.transform, 'rotate(24deg)');
clock.draw(state('running', side('white', 58), side('black', 100), { tick: false, tick_delay: 120 }), false);
assert.strictEqual(star('left').style.transform, 'rotate(48deg)');
console.log('ok');
