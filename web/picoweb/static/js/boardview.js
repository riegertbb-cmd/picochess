/*
  The board view: the pieces as they stand on the board, with what has to be
  moved, taken away or put down, and the lamps that an app has lit.
  Copyright (C) 2026 riegertbb-cmd and PicoChess contributors.
  This file is part of PicoChess and is licensed under the GNU General Public
  License, version 3 or (at your option) any later version. See LICENSE.

  It draws what boardview/picture.py says and decides only when to show it: hints
  to set up pieces wait a moment, so that they do not disturb a move that is
  being made, and the lamps of an app are shown at once. A lamp blinks only when
  the app lets it blink. A picture with "anew" takes hints off the screen and lets
  them wait again: the hand has just finished a move, and the program needs a
  moment to follow. A picture with "stay" keeps the view on the screen when
  there is nothing to mark. Colour is never the only
  sign: every kind of mark has a frame and a sign of its own.

      var view = PicoBoardView.create(element, { pieceSet: 'merida', onSay: function (text) {} });
      view.show(picture);   // again after every change, also when nothing is left to do
      view.clear();
*/
(function (root) {
    'use strict';

    var SQUARE = /^[a-h][1-8]$/;
    var PIECE = /^[prnbqkPRNBQK]$/;
    var HINTS = { remove: 1, aside: 1, from: 1, to: 1, put: 1 };
    var MOST_ARROWS = 6;  // more cannot be told apart

    /** The name of a piece set; a test of the pattern alone would take "undefined". */
    function isName(value) {
        return typeof value === 'string' && /^[a-z]+$/.test(value);
    }

    function create(container, options) {
        options = options || {};
        var delay = options.delay === undefined ? 1500 : options.delay;
        var path = options.piecePath || '/static/css/chessground/images/pieces/';
        var pieceSet = isName(options.pieceSet) ? options.pieceSet : 'merida';
        var latest = null;       // the picture of the last show()
        var told = false;        // hints are on the screen
        var timer = null;
        var waitingFor = '';     // what the timer waits for
        var drawn = '';          // what stands in the view
        var box = document.createElement('div');
        box.className = 'bv';
        box.hidden = true;
        container.appendChild(box);
        setBlink(options.blink !== false);

        function setBlink(on) {
            box.classList.toggle('bv-calm', !on);
        }

        function say(text) {
            if (options.onSay) { options.onSay(text); }
        }

        function stopWaiting() {
            if (timer !== null) { clearTimeout(timer); }
            timer = null;
            waitingFor = '';
        }

        function hide() {
            if (box.hidden) { return; }
            box.hidden = true;
            box.innerHTML = drawn = '';
            say('');
        }

        function draw(picture, withHints) {
            var markup = svg(picture, withHints, path + pieceSet + '/', options.coordinates !== false);
            // Some apps write their lamps several times a second. Drawn anew each time, the blinking would never go on.
            if (markup !== drawn) { box.innerHTML = drawn = markup; }
            box.hidden = false;
            say(withHints ? String(picture.say || '') : '');
        }

        /** Draw without hints, or take the view away if there is nothing to see then. */
        function drawWithoutHints(picture, lamps) {
            if (lamps || picture.stay) { draw(picture, false); } else { hide(); }
        }

        function show(picture) {
            var moved = !latest || latest.board !== picture.board;
            latest = picture;
            var marks = picture.marks || [];
            var hints = marks.filter(function (mark) { return HINTS[mark.kind] === 1; });
            var lamps = marks.length > hints.length;
            if (!hints.length) {
                stopWaiting();
                told = false;
                drawWithoutHints(picture, lamps);
                return;
            }
            if (picture.anew && moved) { told = false; }
            if (told) {
                draw(picture, true);
                return;
            }
            var wait = typeof picture.wait === 'number' ? picture.wait : delay;
            var key = picture.board + ' ' + wait + ' ' + JSON.stringify(hints);
            if (key !== waitingFor) {  // the pieces have moved: wait anew
                stopWaiting();
                waitingFor = key;
                timer = setTimeout(function () {
                    timer = null;
                    waitingFor = '';
                    told = true;
                    draw(latest, true);
                }, wait);
            }
            drawWithoutHints(picture, lamps);
        }

        function clear() {
            stopWaiting();
            told = false;
            latest = null;
            hide();
        }

        return {
            element: box,
            show: show,
            clear: clear,
            setBlink: setBlink,
            setPieceSet: function (name) {
                if (isName(name)) { pieceSet = name; }
                if (latest && !box.hidden) { draw(latest, told); }
            }
        };
    }

    /* -- drawing ---------------------------------------------------------- */

    function tag(name, attributes, inner) {
        var text = '<' + name;
        Object.keys(attributes).forEach(function (key) { text += ' ' + key + '="' + attributes[key] + '"'; });
        return inner === undefined ? text + '/>' : text + '>' + inner + '</' + name + '>';
    }

    /** The left upper corner of a square, one unit per square. */
    function corner(square, flipped) {
        var file = 'abcdefgh'.indexOf(square.charAt(0));
        var rank = Number(square.charAt(1)) - 1;
        return { x: flipped ? 7 - file : file, y: flipped ? rank : 7 - rank };
    }

    /** The squares and pieces of the first field of a FEN, as far as it can be read. */
    function pieces(placement) {
        var found = {};
        String(placement || '').split(' ')[0].split('/').forEach(function (row, fromTop) {
            var file = 0;
            row.split('').forEach(function (letter) {
                if (/[1-8]/.test(letter)) {
                    file += Number(letter);
                } else {
                    if (PIECE.test(letter) && file < 8 && fromTop < 8) { found['abcdefgh'.charAt(file) + (8 - fromTop)] = letter; }
                    file += 1;
                }
            });
        });
        return found;
    }

    function image(piece, x, y, size, path, className) {
        var name = (piece === piece.toUpperCase() ? 'w' : 'b') + piece.toUpperCase();
        return tag('image', { href: path + name + '.svg', x: x, y: y, width: size, height: size, 'class': className });
    }

    function label(x, y, text, onDark, anchor) {
        return tag('text', { x: x, y: y, 'text-anchor': anchor, 'class': onDark ? 'bv-on-dark' : 'bv-on-light' }, text);
    }

    function line(x1, y1, x2, y2, className) {
        return tag('line', { x1: x1, y1: y1, x2: x2, y2: y2, 'class': className });
    }

    /** A round badge in the upper right corner (or the upper left one) with a sign. */
    function badge(x, y, left, kind) {
        var cx = x + (left ? 0.2 : 0.8);
        var cy = y + 0.2;
        var sign;
        if (kind === 'remove') {  // a cross
            sign = line(cx - 0.08, cy - 0.08, cx + 0.08, cy + 0.08, 'bv-sign') +
                line(cx - 0.08, cy + 0.08, cx + 0.08, cy - 0.08, 'bv-sign');
        } else if (kind === 'put') {  // a plus
            sign = line(cx - 0.1, cy, cx + 0.1, cy, 'bv-sign') + line(cx, cy - 0.1, cx, cy + 0.1, 'bv-sign');
        } else if (kind === 'to') {  // an arrow that comes down
            sign = line(cx, cy - 0.1, cx, cy + 0.09, 'bv-sign') +
                tag('path', { d: 'M' + (cx - 0.08) + ' ' + (cy + 0.01) + 'L' + cx + ' ' + (cy + 0.1) + 'L' + (cx + 0.08) + ' ' + (cy + 0.01), 'class': 'bv-sign' });
        } else {  // where an arrow begins: a dot
            sign = tag('circle', { cx: cx, cy: cy, r: 0.065, 'class': 'bv-dot' });
        }
        return tag('circle', { cx: cx, cy: cy, r: 0.17, 'class': 'bv-badge' }) + sign;
    }

    /** An arrow from one square to another; with ``both`` one head at each end, for pieces that swap squares. */
    function arrow(from, to, flipped, both) {
        var a = corner(from, flipped);
        var b = corner(to, flipped);
        var dx = b.x - a.x;
        var dy = b.y - a.y;
        var length = Math.sqrt(dx * dx + dy * dy);
        if (!length) { return ''; }
        dx /= length;
        dy /= length;
        var heads = '';
        function head(x, y, ux, uy) {  // a head with its tip at x, y that points along ux, uy
            var baseX = x - ux * 0.26;
            var baseY = y - uy * 0.26;
            heads += tag('path', { d: 'M' + x + ' ' + y + 'L' + (baseX - uy * 0.17) + ' ' + (baseY + ux * 0.17) +
                'L' + (baseX + uy * 0.17) + ' ' + (baseY - ux * 0.17) + 'Z' });
            return { x: baseX, y: baseY };
        }
        var short = both ? 0.12 : 0.18;  // how far the tip stays before the middle of the square
        var start = { x: a.x + 0.5 + dx * 0.3, y: a.y + 0.5 + dy * 0.3 };
        if (both) { start = head(a.x + 0.5 + dx * short, a.y + 0.5 + dy * short, -dx, -dy); }
        var end = head(b.x + 0.5 - dx * short, b.y + 0.5 - dy * short, dx, dy);
        return tag('g', { 'class': 'bv-arrow' },
            line(start.x, start.y, end.x, end.y, 'bv-halo') + line(start.x, start.y, end.x, end.y, 'bv-shaft') + heads);
    }

    function svg(picture, withHints, path, coordinates) {
        var flipped = !!picture.flipped;
        var standing = pieces(picture.board);
        var out = '';
        var rank, file;
        for (rank = 0; rank < 8; rank++) {
            for (file = 0; file < 8; file++) {
                out += tag('rect', { x: file, y: rank, width: 1, height: 1, 'class': (file + rank) % 2 ? 'bv-dark' : 'bv-light' });
            }
        }
        Object.keys(standing).forEach(function (square) {
            var at = corner(square, flipped);
            out += image(standing[square], at.x, at.y, 1, path, 'bv-piece');
        });
        if (coordinates) {  // the words name squares; on top of the pieces
            for (file = 0; file < 8; file++) {
                out += label(file + 0.97, 7.95, 'abcdefgh'.charAt(flipped ? 7 - file : file), (file + 7) % 2, 'end');
            }
            for (rank = 0; rank < 8; rank++) {
                out += label(0.04, rank + 0.22, String(flipped ? rank + 1 : 8 - rank), rank % 2, 'start');
            }
        }
        var marks = (picture.marks || []).filter(function (mark) {
            return SQUARE.test(mark.square) && (mark.kind === 'lamp' || (withHints && HINTS[mark.kind] === 1));
        });
        var leaving = {};  // squares from which a piece has to go
        marks.forEach(function (mark) {
            if (mark.kind === 'remove' || mark.kind === 'aside' || mark.kind === 'from') { leaving[mark.square] = true; }
        });
        marks.forEach(function (mark) {
            var at = corner(mark.square, flipped);
            var incoming = mark.kind === 'put' || mark.kind === 'to';
            if (mark.kind === 'lamp') {
                out += tag('g', { 'class': 'bv-mark bv-lamp' },
                    tag('circle', { cx: at.x + 0.5, cy: at.y + 0.5, r: 0.43, 'class': 'bv-ring-edge' }) +
                    tag('circle', { cx: at.x + 0.5, cy: at.y + 0.5, r: 0.43, 'class': 'bv-ring' }));
                return;
            }
            // the piece that has to come is shown faintly, or small in the corner while another one stands there
            if (incoming && PIECE.test(mark.piece)) {
                out += standing[mark.square]
                    ? image(mark.piece, at.x + 0.54, at.y + 0.54, 0.44, path, 'bv-coming')
                    : image(mark.piece, at.x, at.y, 1, path, 'bv-ghost');
            }
            var inset = incoming && leaving[mark.square] ? 0.16 : 0.06;  // two frames on one square
            out += tag('g', { 'class': 'bv-mark bv-' + mark.kind },
                tag('rect', { x: at.x + inset, y: at.y + inset, width: 1 - 2 * inset, height: 1 - 2 * inset, 'class': 'bv-frame' }) +
                badge(at.x, at.y, incoming && leaving[mark.square], mark.kind));
        });
        if (withHints) {
            var arrows = (picture.arrows || []).filter(function (pair) { return SQUARE.test(pair[0]) && SQUARE.test(pair[1]); });
            var drawn = {};
            var shown = 0;
            arrows.forEach(function (pair) {
                var key = [pair[0], pair[1]].sort().join('');
                if (drawn[key] || shown === MOST_ARROWS) { return; }
                drawn[key] = true;
                shown += 1;
                var back = arrows.some(function (other) { return other[0] === pair[1] && other[1] === pair[0]; });
                out += arrow(pair[0], pair[1], flipped, back);
            });
        }
        return tag('svg', { viewBox: '0 0 8 8', xmlns: 'http://www.w3.org/2000/svg', 'aria-hidden': 'true' }, out);
    }

    root.PicoBoardView = { create: create };
})(typeof window === 'undefined' ? this : window);
