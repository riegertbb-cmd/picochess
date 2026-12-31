/*
  The dial of the classic clock with hands: it draws what it is told and counts no time. The chess clock
  (clockview/analog.html) and the main page (ivory.js) use it.
  Drawn here from simple shapes; no picture, name or mark of a real clock.
  Copyright (C) 2026 Andreas Rieger and Claude (AI by Anthropic).
  This file is part of PicoChess and is licensed under the GNU General Public
  License, version 3 or (at your option) any later version. See LICENSE.
*/
function ClockDial(parent) {
    'use strict';
    var NS = 'http://www.w3.org/2000/svg';
    var hour, minute, flag, star, turned = 0, lifted = 0;
    // The flag hangs straight down from a pivot at the outer edge of the white dial, left of the 12, right above the
    // place where the tip of the minute hand is 5 minutes before the hour: there the tip catches it. The catching edge
    // is just so long that its lower end, a step in the flag, is at the tip when that is at the 12: there the tip slips
    // out.
    var TIP = 90, LIFT = 5 * 60;  // the radius of the tip; seconds before the hour
    var PIVOT_X = -TIP * Math.sin(LIFT * Math.PI / 1800);
    var PIVOT = { x: PIVOT_X, y: -Math.sqrt(96.5 * 96.5 - PIVOT_X * PIVOT_X) };
    var EDGE = Math.hypot(PIVOT.x, -TIP - PIVOT.y);
    var TAIL = 8;  // the narrower end below the step

    function svg(parent, name, attributes, text) {
        var node = document.createElementNS(NS, name);
        Object.keys(attributes || {}).forEach(function (key) { node.setAttribute(key, attributes[key]); });
        if (text !== undefined) { node.textContent = text; }
        parent.appendChild(node);
        return node;
    }
    function sheet(parent, className) {
        return svg(parent, 'svg', { viewBox: '-110 -110 220 220', class: className || '' });
    }

    function drawFace(dial) {
        var face = sheet(dial);
        svg(face, 'circle', { r: 108, fill: '#c3a056', stroke: '#5c4318', 'stroke-width': 1.5, class: 'ring' });
        svg(face, 'circle', { r: 101, fill: '#ffffff', stroke: '#7d5f25', 'stroke-width': 1.5, class: 'face' });
        for (var i = 0; i < 60; i++) {
            svg(face, 'line', { x1: 0, x2: 0, y1: i % 5 ? -93 : -89, y2: -98, stroke: '#1d1a14',
                                'stroke-width': i % 5 ? .8 : 2.4, transform: 'rotate(' + i * 6 + ')' });
        }
        for (var hour = 1; hour <= 12; hour++) {
            var angle = hour * Math.PI / 6;
            var radius = hour === 11 || hour === 1 ? 61 : 68;  // the hanging flag leaves the 11 readable
            svg(face, 'text', { x: (radius * Math.sin(angle)).toFixed(2), y: (-radius * Math.cos(angle) + 6.3).toFixed(2), 'text-anchor': 'middle',
                                'font-size': 18, 'font-weight': 700, fill: '#1d1a14',
                                'font-family': 'Georgia, "DejaVu Serif", serif' }, String(hour));
        }
    }

    /* The sign that a clock runs: a star that steps on to the right with every second of that clock. */
    function drawStar(dial) {
        var star = svg(dial, 'svg', { viewBox: '-10 -10 20 20', class: 'star' });
        for (var i = 0; i < 4; i++) {  // the four points of a compass rose
            svg(star, 'path', { d: 'M0,-9.6 L2.3,-2.3 L0,0 L-2.3,-2.3Z', fill: '#b3121f',
                                transform: 'rotate(' + i * 90 + ')' });
        }
        return star;
    }

    function drawHands(dial) {
        var top = sheet(dial);
        hour = svg(top, 'g', { class: 'hand' });
        svg(hour, 'path', { d: 'M-3,13 L-5,-34 L0,-55 L5,-34 L3,13Z', fill: '#14110c' });
        minute = svg(top, 'g', { class: 'hand' });
        svg(minute, 'path', { d: 'M-2.4,18 L-2.8,-20 L0,-90 L2.8,-20 L2.4,18Z', fill: '#14110c' });
        // The flag lies in front of the hands: before the tip catches it, the minute hand passes behind it. The
        // underside (the left edge while it hangs) is straight from the pivot down, with the pennant above the
        // numerals; at the step the underside ends and the strip goes on narrower, set back from it. The .3 keeps the outline off the tip.
        var hang = svg(top, 'g', { transform: 'translate(' + PIVOT.x.toFixed(3) + ',' + PIVOT.y + ')' });
        flag = svg(hang, 'g', {});
        var step = EDGE.toFixed(3), end = (EDGE + TAIL).toFixed(3);
        svg(flag, 'path', { d: 'M.3,0 L.3,' + step + ' L1.8,' + step + ' L1.8,' + end + ' L3.2,' + end +
                                    ' L3.2,22 L8,18 L8,10 L2.8,6 L2.8,0Z',
                                 fill: '#d8261b', stroke: '#6d0f08', 'stroke-width': .6, 'stroke-linejoin': 'round' });
        svg(hang, 'circle', { r: 2.8, fill: '#5c4318' });
        svg(top, 'circle', { r: 5.5, fill: '#c3a056', stroke: '#14110c', 'stroke-width': 1.5 });
    }

    function step() {
        turned += 24;  // well under half the 90 degrees between two points: it reads as turning right
        star.style.transform = 'rotate(' + turned + 'deg)';
    }

    /* The hands and the flag at a dial time, in seconds after 12 o'clock. ``glide`` belongs to the class "sweep" of an
       element around the dial; a flag drops only while the clock is ``running``. */
    function place(dial, glide, running) {
        hour.style.transform = 'rotate(' + (dial / 120) + 'deg)';
        minute.style.transform = 'rotate(' + (dial / 10) + 'deg)';
        swing(dial, glide, running);
    }

    /* Before every full hour the tip of the minute hand catches the flag from the left and lifts it; the flag lies on
       the tip, which slips out at the step at the 12, as in a mechanical clock. Its angle, from hanging straight down,
       follows from where the tip is, not from a curve of its own. */
    function swing(dial, glide, running) {
        var left = 3600 - (((dial % 3600) + 3600) % 3600);  // seconds of the dial to the next full hour
        var angle = 0;
        if (left <= LIFT) {
            var turn = -left * Math.PI / 1800;  // the minute hand before the 12
            angle = Math.atan2(TIP * Math.sin(turn) - PIVOT.x, -TIP * Math.cos(turn) - PIVOT.y) * 180 / Math.PI;
        }
        // Where the hands glide the flag glides with them; else it follows the tip at once and drops when it slips out.
        flag.style.transition = glide ? 'transform .8s ease-in-out'
            : (running && angle < lifted - 10 ? 'transform .22s cubic-bezier(.5,0,1,.6)' : 'none');
        flag.style.transform = 'rotate(' + (-angle).toFixed(3) + 'deg)';
        lifted = angle;
    }

    var node = document.createElement('div');
    node.className = 'dial';
    parent.appendChild(node);
    drawFace(node);
    star = drawStar(node);
    drawHands(node);
    return { node: node, place: place, step: step };
}
