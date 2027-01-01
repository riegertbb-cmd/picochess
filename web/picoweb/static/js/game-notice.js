/*
  What has to be known in a game (check, mate, a draw, a move that is not allowed, the time is up), in large letters
  for a moment, when nobody hears it here.
  Copyright (C) 2027 riegertbb-cmd and PicoChess contributors.
  This file is part of PicoChess and is licensed under the GNU General Public
  License, version 3 or (at your option) any later version. See LICENSE.

  PicoTalker tells what it had to say and whether it was heard (announcements.py). Words: web/sound_texts.py.
  Nothing here takes a tap: the board stays in use underneath.
*/
(function () {
    'use strict';

    var SHORT_MS = 3000;  // check, and a move that is not allowed
    var LONG_MS = 7000;
    var SHORT = ['check', 'illegal'];
    var NOT_SAID_ELSEWHERE = ['illegal', 'draw_offer', 'time'];  // by the voice of the browser, see page-sound.js
    var words = {};
    var timer = null;

    function text(what) {
        return what.map(function (one) { return words['notice.' + one] || ''; }).filter(Boolean).join('. ');
    }

    /** Is this page silent for what was announced? At the chess computer itself its loudspeaker counts. */
    function isSilent(news) {
        var sound = window.PicoSound;
        if (!sound.isRemote()) { return Boolean(news.silent); }
        if (sound.speaksItself()) { return false; }
        return !sound.isOn() || !news.spoken;
    }

    /** Over the keys, where it hides neither the board nor the clock nor the last move. They can still be tapped. */
    function place(box) {
        var keys = document.querySelector('.iv-keys');
        var at = keys ? keys.getBoundingClientRect() : { width: 0 };
        box.classList.toggle('is-over-keys', at.width > 0);
        ['left', 'top', 'width', 'height'].forEach(function (side) {
            box.style[side] = at.width > 0 ? at[side] + 'px' : '';
        });
    }

    function show(line, time) {
        var box = document.getElementById('pico-notice');
        if (!box) {
            box = document.createElement('div');
            box.id = 'pico-notice';
            box.setAttribute('role', 'alert');
            document.body.appendChild(box);
        }
        box.textContent = line;
        place(box);
        clearTimeout(timer);
        timer = setTimeout(function () { box.remove(); }, time);
    }

    window.PicoGameNotice = {
        setWords: function (catalog) { words = catalog || {}; },
        /** news: {what: ['mate', 'white_wins'], spoken: a speaker says it, silent: not to be heard at the computer} */
        needed: function (news) {
            var what = news.what || [];
            var line = text(what);
            if (!line) { return; }
            if (window.PicoSound.speaksItself() && NOT_SAID_ELSEWHERE.indexOf(what[0]) >= 0) { window.PicoSound.say(line); }
            if (isSilent(news)) { show(line, SHORT.indexOf(what[0]) >= 0 ? SHORT_MS : LONG_MS); }
        }
    };
}());
