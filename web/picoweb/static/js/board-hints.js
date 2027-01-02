/* Copyright (C) 2026 Andreas Rieger und Claude (KI von Anthropic)
   This file is part of the PicoChess fork riegertbb-cmd/picochess.
   License: GPL-3.0-or-later, see LICENSE.

   Brings the board view (boardview.js) into the main page, in both looks. The server says what has to be
   shown (boardview/host.py), and app.js hands it on:

      PicoBoardHints.show(picture);   // or null
      PicoBoardHints.words;           // what stands beside the board in the look "Ivory and Black"

   The view lies over the board of the page, the same side below. A tap takes hints away until the pieces
   stand right again, because somebody may want to look at the board of the page.
*/
(function () {
    'use strict';

    var PIECE_SETS = ['cburnett', 'chessnut', 'fantasy', 'merida'];
    var section = document.getElementById('xboardsection');
    var ivory = document.querySelector('.iv-board');
    var view = null;
    var strip = null;     // the words in the classic look
    var latest = null;    // what the server has said last
    var tapped = false;   // somebody wants to see the board of the page

    function pieceSet() {
        return PIECE_SETS.filter(function (name) { return section.classList.contains(name); })[0];
    }

    function blackBelow() {
        var board = window.chessground1;
        return !!board && board.state.orientation === 'black';
    }

    function say(text) {
        window.PicoBoardHints.words = text;
        if (strip) {
            strip.textContent = text;
            strip.hidden = !text;
        }
        document.dispatchEvent(new Event('picoboardhints'));
    }

    function create() {
        var place = document.createElement('div');
        place.className = 'pico-board-hints';
        (ivory || section.querySelector('.board-container')).appendChild(place);
        if (!ivory) {
            strip = document.createElement('div');
            strip.className = 'pico-board-words';
            strip.setAttribute('role', 'status');
            strip.hidden = true;
            document.getElementById('boardcontrol').appendChild(strip);
        }
        view = window.PicoBoardView.create(place, { pieceSet: pieceSet(), onSay: say, coordinates: !ivory });
        place.addEventListener('click', function (event) {
            event.stopPropagation();
            if (latest && !latest.stay) {
                tapped = true;
                draw();
            }
        });
        // The board is turned, or gets other pieces. Its pieces change their classes, too, and that means nothing here.
        var before = pieceSet() + blackBelow();
        new MutationObserver(function () {
            if (before === pieceSet() + blackBelow()) { return; }
            before = pieceSet() + blackBelow();
            view.setPieceSet(pieceSet());
            draw();
        }).observe(section, { attributes: true, attributeFilter: ['class'], subtree: true });
    }

    function draw() {
        // moves of the browser, not of the pieces; or Lichess is on, and the game before it is not shown
        var trying = window.webExploreMovesActive === true || (window.PicoLichess && window.PicoLichess.isBlank());
        if (!latest || (!latest.stay && (tapped || trying))) {
            if (view) { view.clear(); }
            return;
        }
        if (!view) { create(); }
        view.setBlink(latest.blink !== false);
        view.show(Object.assign({}, latest, { flipped: blackBelow() }));
    }

    window.PicoBoardHints = {
        words: '',
        show: function (picture) {
            latest = picture || null;
            if (!latest || !latest.count) { tapped = false; }
            if (section && window.PicoBoardView) { draw(); }
        },
        refresh: draw
    };
}());
