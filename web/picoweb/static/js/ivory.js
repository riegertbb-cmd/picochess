/*
  The look "Ivory and Black" of the main page: two big clocks, the last move in
  words, large keys with a label, and the menu as a chess board. On a computer
  with a mouse the menu stands at the side, and the moves are always there.
  Copyright (C) 2026 riegertbb-cmd and PicoChess contributors.
  This file is part of PicoChess and is licensed under the GNU General Public
  License, version 3 or (at your option) any later version. See LICENSE.

  It lies over the page of the original program and changes nothing in it. The
  board and the lists are moved into a layout of their own before app.js draws
  them. Everything else stays where it was, hidden: the keys here press the
  buttons of the original page, the clocks here read what it writes. clock.html
  loads this file and ivory.css only when the look is chosen.
*/
(function () {
    'use strict';

    // Own drawings, 24 x 24, drawn with the colour of the text
    var ICONS = {
        user: 'M12 12a4 4 0 1 0 0-8 4 4 0 0 0 0 8zM4 21c0-4.4 3.6-7 8-7s8 2.6 8 7',
        hint: 'M9 18h6M10 21h4M8.5 14.5A6 6 0 1 1 15.5 14.5c-.6.6-.9 1.2-.9 2H9.4c0-.8-.3-1.4-.9-2z',
        pause: 'M8 5v14M16 5v14',
        play: 'M7 5l12 7-12 7z',
        now: 'M5 5l8 7-8 7zM18 5v14',
        other: 'M4 7h3c5 0 5 10 10 10h3M4 17h3c2 0 3-1.5 4-3.3M20 7h-3c-2 0-3 1.5-4 3.3M17.5 4.5 20 7l-2.5 2.5M17.5 14.5 20 17l-2.5 2.5',
        undo: 'M9 5 4 10l5 5M4 10h10a5 5 0 0 1 0 10h-3',
        history: 'M6 3h9l4 4v14H6zM9 12h7M9 16h7',
        clock: 'M12 21a9 9 0 1 0 0-18 9 9 0 0 0 0 18zM12 7v5l3.5 2',
        menu: 'M4 7h16M4 12h16M4 17h16',
        chart: 'M4 20h16M7 16v-4M12 16V6M17 16V9',
        swap: 'M7 4v16M3.5 7.5 7 4l3.5 3.5M17 20V4M13.5 16.5 17 20l3.5-3.5',
        flip: 'M4 11a8 8 0 0 1 14-4.5L20 9M20 4v5h-5M20 13a8 8 0 0 1-14 4.5L4 15M4 20v-5h5',
        sync: 'M4 4h16v16H4zM8.5 12l2.5 2.5 4.5-5',
        first: 'M6 5v14M19 5l-9 7 9 7z',
        previous: 'M15 5l-7 7 7 7',
        next: 'M9 5l7 7-7 7',
        last: 'M18 5v14M5 5l9 7-9 7z',
        download: 'M12 4v11M7 10.5l5 5 5-5M4 20h16',
        sound: 'M4 9.5v5h4l5 4v-13l-5 4zM16.5 9a4 4 0 0 1 0 6M19 6.5a8 8 0 0 1 0 11',
        silent: 'M4 9.5v5h4l5 4v-13l-5 4zM16.5 9.5l5 5M21.5 9.5l-5 5',
        minus: 'M5 12h14',
        plus: 'M5 12h14M12 5v14',
        tick: 'M5 12.5l5 5 9-11',
        close: 'M6 6l12 12M18 6 6 18',
        mode: 'M8 21h8M9 18h6l-1-7h-4zM12 11a3.5 3.5 0 1 0 0-7 3.5 3.5 0 0 0 0 7z',
        engine: 'M7 7h10v10H7zM10 3v4M14 3v4M10 17v4M14 17v4M3 10h4M3 14h4M17 10h4M17 14h4',
        book: 'M12 6c-2-1.5-5-2-8-2v14c3 0 6 .5 8 2 2-1.5 5-2 8-2V4c-3 0-6 .5-8 2zM12 6v14',
        tutor: 'M2 12c3-5 6-7 10-7s7 2 10 7c-3 5-6 7-10 7s-7-2-10-7zM12 15a3 3 0 1 0 0-6 3 3 0 0 0 0 6z',
        display: 'M4 4h16v16H4zM4 12h16M12 4v16',
        phone: 'M7 3h10v18H7zM11 18h2',
        globe: 'M12 21a9 9 0 1 0 0-18 9 9 0 0 0 0 18zM3 12h18M12 3c3 3 3 15 0 18M12 3c-3 3-3 15 0 18',
        fresh: 'M12 8.5v7M8.5 12h7M4 4h16v16H4z',
        draw: 'M3 9h18M3 15h18',
        flag: 'M6 21V4M6 5h12l-3 4 3 4H6',
        network: 'M3 9.5a13 13 0 0 1 18 0M6.5 13a8 8 0 0 1 11 0M10 16.5a3 3 0 0 1 4 0M12 19.5h.01',
        cap: 'M2 9l10-5 10 5-10 5zM6 11.5V17c3.5 2.500 8.500 2.500 12 0v-5.500M22 9v6',
        power: 'M12 3v9M7 6.5a8 8 0 1 0 10 0',
        system: 'M4 7h9M17 7h3M4 17h3M11 17h9M15 9.5a2.5 2.5 0 1 0 0-5 2.5 2.5 0 0 0 0 5zM9 19.5a2.5 2.5 0 1 0 0-5 2.5 2.5 0 0 0 0 5z'
    };

    // What the original page writes in English into the part that stays visible
    var ENGLISH = {
        'Analyses': 'tab_analysis', 'Watcher': 'tab_watcher', 'Book': 'tab_book', 'Games': 'tab_games',
        'SHOW': 'show', 'HIDE': 'hide', 'ON': 'on', 'OFF': 'off',
        'Pico': 'pico', 'Web': 'web', 'Explore': 'explore',
        'Move': 'col_move', 'Results': 'col_results', 'Result': 'col_result', 'Event': 'col_event',
        'White': 'white', 'Black': 'black', 'Book:': 'book_label', 'No book': 'no_book',
        'No data available in table': 'no_data', 'Loading...': 'loading', 'No tutor mistakes yet': 'no_mistakes', 'No e-board': 'no_eboard'
    };
    var PIECES = { k: 'king', q: 'queen', r: 'rook', b: 'bishop', n: 'knight', p: 'pawn' };
    var TILES = {
        'ovl-mode': 'mode', 'ovl-engine': 'engine', 'ovl-time': 'clock', 'ovl-book': 'book', 'ovl-tutor': 'tutor',
        'ovl-position': 'sync', 'ovl-game': 'history', 'ovl-system': 'system', 'ovl-display': 'display'
    };
    // The menu, four in a row on a display. On a computer it stands at the side in three groups.
    var MENU = [
        ['menu_play', {
            'ovl-engine': 'tile.engine', 'ovl-time': 'tile.time', 'ovl-mode': 'tile.mode', 'ovl-book': 'tile.engine_book',
            'ovl-tutor': 'tile.tutor', 'ovl-game': 'tile.game', 'ovl-position': 'tile.position'
        }],
        ['menu_other', {
            'iv-tile-trainer': 'trainer', 'iv-tile-clock': 'system.chess_clock', 'iv-tile-lichess': 'lichess',
            'iv-tile-appboard': 'system.app_board'
        }],
        ['menu_device', {
            'ovl-sound': 'sound', 'ovl-display': 'tile.display', 'iv-tile-network': 'network', 'ovl-system': 'tile.system',
            'iv-tile-manual': 'manual', 'ovl-power': 'power'  // on a display the manual is a key on top, see ivory.css
        }]
    ];
    // The page of a computer with a mouse. The display of the chess computer itself is always for fingers, even if
    // something passes for a mouse there.
    var DESK = window.matchMedia('(min-width: 1100px) and (min-height: 560px) and (hover: hover) and (pointer: fine)');
    var OWN_DISPLAY = Boolean((window.picoWebConfig || {}).appliance) && window.location.hostname === '127.0.0.1';
    var EMOJI = /^(?:[\p{Extended_Pictographic}\u2600-\u27bf\u23fb\u21b3][\ufe0f\u200d]*)+\s+/u;

    var words = {};          // the catalog of the menu in the chosen language
    var times = { white: null, black: null };
    var seconds = { white: null, black: null };  // the same for the hands
    var dials = {};          // the clocks with hands, see clock-dial.js
    var announced = null;    // a move of the engine that is not on the board yet
    var playing = {};        // the headers of the running game, the page forgets them at move 0
    var aside = null;        // the running game, while the page shows a game of the database
    var connected = true;    // to the server, as long as the page says nothing else
    var retry = null;        // the timer that asks for the settings again
    var part = {};           // the elements that change
    var ready = false;       // everything is built and listened to
    var refreshing = false;
    var boardWidth = 0;
    var waits = false;       // the engine has announced a move, somebody has to make it on the board

    function byId(id) { return document.getElementById(id); }

    function t(key, values) {
        var text = words['ivory.' + key] || words[key] || '';
        Object.keys(values || {}).forEach(function (name) {
            text = text.split('{' + name + '}').join(values[name]);
        });
        return text;
    }

    function make(tag, className, parent) {
        var element = document.createElement(tag);
        if (className) { element.className = className; }
        if (parent) { parent.appendChild(element); }
        return element;
    }

    function setText(element, text) {
        if (element.textContent !== text) { element.textContent = text; }
    }

    function icon(name) {
        var svg = document.createElementNS('http://www.w3.org/2000/svg', 'svg');
        svg.setAttribute('viewBox', '0 0 24 24');
        svg.setAttribute('aria-hidden', 'true');
        svg.setAttribute('class', 'iv-icon');
        var path = document.createElementNS('http://www.w3.org/2000/svg', 'path');
        path.setAttribute('d', ICONS[name]);
        svg.appendChild(path);
        return svg;
    }

    /** A key with a drawing and a word. */
    function key(parent, name, drawing, word, press) {
        var button = make('button', 'iv-key', parent);
        button.type = 'button';
        button.dataset.key = name;
        button.appendChild(icon(drawing));
        make('span', '', button).dataset.iv = word;
        button.addEventListener('click', press);
        part[name] = button;
        return button;
    }

    function changeKey(button, drawing, word) {
        if (button.dataset.shows === drawing + word) { return; }
        button.dataset.shows = drawing + word;
        button.querySelector('path').setAttribute('d', ICONS[drawing]);
        var label = button.querySelector('span');
        label.dataset.iv = word;
        label.textContent = t(word);
        nameKey(button);
    }

    /** The keys above the moves show no word on a computer. It is said to who points at them or cannot see them. */
    function nameKey(button) {
        if (!button.parentNode.classList.contains('iv-steps')) { return; }
        var word = t(button.querySelector('span').dataset.iv);
        button.title = word;
        button.setAttribute('aria-label', word);
    }

    /** Presses a button of the original page. */
    function pressing(id) {
        return function () { byId(id).click(); };
    }

    function send(action) {
        fetch('/channel', {
            method: 'POST',
            headers: { 'Content-Type': 'application/x-www-form-urlencoded' },
            body: 'action=' + action
        }).catch(function () {});
    }

    /* -- the layout ------------------------------------------------------- */

    function clock(parent, colour) {
        var box = make('section', 'iv-clock iv-' + colour, parent);
        var head = make('div', 'iv-head', box);
        part[colour + 'Name'] = make('span', 'iv-name', head);
        part[colour + 'Tag'] = make('span', 'iv-tag', head);
        var room = make('div', 'iv-dial', box);
        room.setAttribute('aria-hidden', 'true');  // the digits say it, seen or not
        dials[colour] = { room: room, clock: window.ClockDial(room), shown: null };
        var space = make('div', 'iv-space', box);
        part[colour + 'Time'] = make('div', 'iv-time', space);
        part[colour] = box;
    }

    function coordinates(parent) {
        var box = make('div', 'iv-coordinates', parent);
        box.setAttribute('aria-hidden', 'true');
        for (var i = 0; i < 8; i++) {
            make('span', 'iv-rank', box).style.top = i * 12.5 + '%';
            make('span', 'iv-file', box).style.left = i * 12.5 + '%';
        }
        part.coordinates = box;
    }

    function buildGame() {
        var root = make('div');
        root.id = 'ivory';
        root.dataset.view = 'game';
        part.root = root;
        // chessground remembers where the board is until the window scrolls, but here this element does
        ['scroll', 'mousedown', 'touchstart'].forEach(function (name) {
            root.addEventListener(name, function () { window.dispatchEvent(new Event('scroll')); }, { capture: true, passive: true });
        });

        // The view that shows where pieces have to go belongs into iv-board (marks) and iv-say (words).
        var board = make('div', 'iv-board', root);
        board.appendChild(document.querySelector('.board-eval-wrapper'));
        board.appendChild(byId('checkCounters'));
        coordinates(board);

        clock(root, 'black');

        var say = make('section', 'iv-say', root);
        say.setAttribute('role', 'status');
        part.say = say;
        part.sayText = make('span', 'iv-say-text', say);
        part.sayMove = make('strong', 'iv-say-move', say);
        part.toNow = make('button', 'iv-to-now', say);
        part.toNow.type = 'button';
        part.toNow.dataset.iv = 'to_now';
        part.toNow.addEventListener('click', pressing('DgtSyncBtn'));

        clock(root, 'white');
        // At the own name: who has signed in. The button lies over the whole head of the clock, big enough for a finger.
        part.person = icon('user');
        part.account = make('button', 'iv-account');
        part.account.type = 'button';
        part.account.addEventListener('click', function (event) {
            event.stopPropagation();
            window.PicoAccount.openAt(part.account);
        });
        part.moves = make('div', 'iv-moves', root);

        var more = make('div', 'iv-more', root);
        var steps = make('div', 'iv-steps', more);
        key(steps, 'first', 'first', 'first', pressing('startBtn'));
        key(steps, 'previous', 'previous', 'previous', pressing('backBtn'));
        key(steps, 'next', 'next', 'next', pressing('fwdBtn'));
        key(steps, 'last', 'last', 'last', pressing('endBtn'));
        key(steps, 'flip', 'flip', 'flip', pressing('flipOrientationBtn'));
        key(steps, 'sync', 'sync', 'sync', pressing('DgtSyncBtn'));
        key(steps, 'download', 'download', 'save_pgn', pressing('downloadBtn'));
        key(steps, 'sound', 'silent', 'sound', pressing('btn-mute'));
        more.appendChild(byId('right-panel'));

        // Two rows: the help while playing, and below it what begins and ends a game and leads elsewhere
        var keys = make('nav', 'iv-keys', root);
        var help = make('div', 'iv-key-row iv-help', keys);
        key(help, 'takeback', 'undo', 'takeback', function () { send('take_back'); });
        key(help, 'hint', 'hint', 'hint', pressing('clockHintBtn'));
        key(help, 'evaluation', 'chart', 'evaluation', pressing('clockEvalBtn'));
        key(help, 'sides', 'swap', 'sides', pressing('clockSwitchSidesBtn'));
        key(help, 'pause', 'play', 'start', pressing('clockPauseResumeBtn'));
        var game = make('div', 'iv-key-row', keys);
        key(game, 'fresh', 'fresh', 'game.new', pressing('newGameBtn'));
        key(game, 'draw', 'draw', 'game.draw', pressing('drawBtn'));
        key(game, 'resign', 'flag', 'game.resign', pressing('resignBtn'));
        key(game, 'lichessOff', 'close', 'lv.off', pressing('lichessOffBtn'));  // while Lichess is on
        key(game, 'history', 'history', 'history', function () {
            show(part.root.dataset.view === 'game' ? 'more' : 'game');
        });
        key(game, 'menu', 'menu', 'menu', pressing('picoMenuBtn'));

        // The same four steps as on a DGT 3000, while its menu is open
        var clockKeys = make('nav', 'iv-keys iv-clock-keys', root);
        key(clockKeys, 'menuBack', 'undo', 'back', pressing('clockMenuBackBtn'));
        key(clockKeys, 'menuLess', 'minus', 'less', pressing('clockEvalBtn'));
        key(clockKeys, 'menuMore', 'plus', 'more', pressing('clockHintBtn'));
        key(clockKeys, 'menuChoose', 'tick', 'choose', pressing('clockMenuForwardBtn'));

        document.body.insertBefore(root, document.body.firstChild);
        root.appendChild(byId('moveForm'));  // moves typed on a keyboard, must not be hidden
        chooseLayout();
        DESK.addEventListener('change', chooseLayout);
    }

    /** On a computer the lists are always there, and the menu stands at the side. */
    function chooseLayout() {
        var desk = DESK.matches && !OWN_DISPLAY;
        document.documentElement.classList.toggle('iv-desk', desk);
        show(desk ? 'more' : 'game');
    }

    function show(view) {
        part.root.dataset.view = view;
        changeKey(part.history, view === 'game' ? 'history' : 'clock', view === 'game' ? 'history' : 'clocks');
        if (window.chessground1) { window.chessground1.redrawAll(); }
        window.dispatchEvent(new Event('resize'));
        part.moves.scrollTop = part.moves.scrollHeight;  // moves may have come while it was hidden
        refresh();
    }

    /* -- the menu --------------------------------------------------------- */

    /** A tile of the menu. Without an address clock.html knows what it opens. */
    function tile(id, drawing, word, sub, address) {
        var button = make('button', 'pico-tile', byId('overlay-tiles'));
        button.type = 'button';
        button.id = id;
        make('span', 'pico-tile-label', button).dataset.iv = word;
        part[id] = make('span', 'pico-tile-sub', button);
        if (sub) { part[id].dataset.iv = sub; }
        if (address) { button.addEventListener('click', function () { window.location.href = address; }); }
        TILES[id] = drawing;
    }

    /** Puts the tiles in order and makes the same menu for the side of the page. */
    function buildRail() {
        var rail = make('nav', 'iv-rail');
        part.root.insertBefore(rail, part.root.firstChild);
        MENU.forEach(function (group) {
            make('h2', '', rail).dataset.iv = group[0];
            Object.keys(group[1]).forEach(function (id) {
                var original = byId(id);
                byId('overlay-tiles').appendChild(original);
                var button = make('button', 'iv-rail-key', rail);
                button.type = 'button';
                button.dataset.opens = id;
                button.appendChild(icon(TILES[id]));
                make('span', '', button).dataset.iv = group[1][id];
                button.addEventListener('click', function () {
                    if (id.indexOf('ovl-') === 0) { window.picoOverlay.openAt(id); } else { original.click(); }
                    markRail(id);
                });
            });
        });
        part.rail = rail;
    }

    function markRail(id) {
        part.rail.querySelectorAll('.iv-rail-key').forEach(function (button) {
            button.classList.toggle('iv-open', button.dataset.opens === id && byId('pico-menu-overlay').classList.contains('open'));
        });
    }

    function takeEmojiAway(node) {
        if (node.nodeType === Node.TEXT_NODE) {
            var text = node.nodeValue.replace(EMOJI, '');
            if (text !== node.nodeValue) { node.nodeValue = text; }
            return;
        }
        node.childNodes.forEach(takeEmojiAway);
    }

    function buildMenu() {
        var overlay = byId('pico-menu-overlay');
        tile('iv-tile-trainer', 'cap', 'trainer', '', '/trainer');
        tile('iv-tile-clock', 'clock', 'system.chess_clock', 'for_two', '/chessclock');
        tile('iv-tile-lichess', 'globe', 'lichess', '', '/lichess');
        tile('iv-tile-appboard', 'phone', 'system.app_board', '', '/appboard');
        tile('ovl-sound', 'sound', 'sound', '');
        byId('ovl-sound').appendChild(byId('ovl-system-sub'));  // it speaks of the loudspeaker
        tile('iv-tile-network', 'network', 'network', '', '/network');
        tile('ovl-power', 'power', 'power', '');
        var manual = byId('picoOverlayManual');
        tile('iv-tile-manual', 'book', 'manual', '');
        byId('iv-tile-manual').addEventListener('click', function () { manual.click(); });
        buildRail();
        // Sixteen tiles make the board: the manual is hidden, and comes last so that the colours of the others stay.
        byId('overlay-tiles').appendChild(byId('iv-tile-manual'));
        Object.keys(TILES).forEach(function (id) { byId(id).prepend(icon(TILES[id])); });

        var clockMenu = make('button', 'iv-clock-menu');
        clockMenu.type = 'button';
        clockMenu.dataset.iv = 'clock_menu';
        clockMenu.addEventListener('click', function () {
            window.picoOverlay.close();
            show('game');
            byId('clockMenuForwardBtn').click();
        });
        manual.before(clockMenu);
        manual.textContent = '';
        make('span', '', manual).dataset.iv = 'manual';
        var close = byId('picoOverlayClose');
        close.textContent = '';
        make('span', '', close).dataset.iv = 'to_game';
        close.appendChild(icon('close'));

        overlay.querySelector('.pico-overlay-panel').appendChild(byId('pico-footer'));
        var content = overlay.querySelector('.pico-overlay-content');
        takeEmojiAway(content);
        new MutationObserver(function (records) {
            records.forEach(function (record) {
                if (record.type === 'characterData') { takeEmojiAway(record.target); }
                record.addedNodes.forEach(takeEmojiAway);
            });
        }).observe(content, { childList: true, subtree: true, characterData: true });
        // The language may have changed in the menu
        new MutationObserver(function () {
            if (!overlay.classList.contains('open')) {
                loadSettings();
                markRail('');
            }
        }).observe(overlay, { attributes: true, attributeFilter: ['class'] });
    }

    /* -- words ------------------------------------------------------------ */

    function translateLists(node) {
        if (node.nodeType !== Node.TEXT_NODE) {
            node.childNodes.forEach(translateLists);
            return;
        }
        var english = node.nodeValue.trim();
        if (Object.prototype.hasOwnProperty.call(ENGLISH, english)) {
            var cell = node.parentNode && node.parentNode.closest && node.parentNode.closest('td');
            if (cell && !cell.classList.contains('dataTables_empty')) { return; }  // a name in the list of games
            node.ivoryWord = ENGLISH[english];
            node.ivoryText = node.nodeValue;
        } else if (!node.ivoryWord || node.nodeValue !== node.ivoryText) {
            return;
        }
        var text = t(node.ivoryWord);
        if (text && node.nodeValue !== text) {
            node.nodeValue = text;
            node.ivoryText = text;
        }
    }

    function applyWords() {
        document.querySelectorAll('[data-iv]').forEach(function (element) {
            setText(element, t(element.dataset.iv));
        });
        part.root.querySelectorAll('.iv-steps .iv-key').forEach(nameKey);
        translateLists(byId('row-tabs'));
        translateLists(byId('pico-footer'));
    }

    function loadSettings() {
        clearTimeout(retry);
        fetch('/info?action=get_current_settings').then(function (answer) {
            return answer.json();
        }).then(function (settings) {
            window._picoCurrentSettings = Object.assign(window._picoCurrentSettings || {}, settings);
            words = settings.menu_catalog || {};
            words['ivory.lichess'] = 'Lichess';
            document.documentElement.lang = settings.language || 'en';
            applyWords();
            refresh();
        }).catch(function () {
            clearTimeout(retry);
            retry = setTimeout(loadSettings, 3000);
        });
    }

    /* -- the clocks ------------------------------------------------------- */

    /** "0:05.09" of the original page is 0 hours, 5 minutes, 9 seconds. */
    function shortTime(text) {
        var found = /^\s*(\d+):(\d\d)\.(\d\d)\s*$/.exec(text);
        if (!found) { return text.trim(); }
        if (Number(found[1])) { return found[1] + ':' + found[2] + ':' + found[3]; }
        return Number(found[2]) + ':' + found[3];
    }

    function inSeconds(text) {
        var found = /^\s*(\d+):(\d\d)\.(\d\d)\s*$/.exec(text);
        return found ? found[1] * 3600 + found[2] * 60 + Number(found[3]) : null;
    }

    /** The clock of the original page shows two times, or a message instead of them. */
    function readClock() {
        var clockText = byId('DGTClockText');
        var white = clockText.querySelector('.ctime-white');  // left or right, as the setting says
        var black = clockText.querySelector('.ctime-black');
        if (white && black) {
            times.white = shortTime(white.textContent);
            times.black = shortTime(black.textContent);
            seconds.white = inSeconds(white.textContent);
            seconds.black = inSeconds(black.textContent);
        } else if (times.white === null) {  // opened while the clock shows a text: the times of the server
            var known = (window._picoSystemInfo || {}).clock_times || {};
            ['white', 'black'].forEach(function (colour) {
                if (known[colour]) {
                    times[colour] = shortTime(known[colour]);
                    seconds[colour] = inSeconds(known[colour]);
                }
            });
        }
        return white && black ? '' : clockText.textContent.trim();
    }

    /* -- what is going on ------------------------------------------------- */

    function letters(san) {
        return window.localizeSanPieceLetters(san, window.analysisClockLanguage());
    }

    /** Adds what is missing: moves of variants that chess960.js does not know come without piece and colour. */
    function complete(move, fen) {
        if (move.piece && move.color) { return move; }
        var fields = String(fen || '').split(' ');
        var rows = fields[0].replace(/\d/g, function (empty) { return ' '.repeat(Number(empty)); }).split('/');
        function at(square) { return ((rows[8 - Number(square[1])] || '')['abcdefgh'.indexOf(square[0])] || '').trim(); }
        var piece = at(move.from);
        var target = at(move.to);
        var white = fields[1] !== 'b';
        return Object.assign({}, move, {
            color: white ? 'w' : 'b',
            piece: piece.toLowerCase(),
            captured: /x/.test(move.san) || (target !== '' && (target === target.toUpperCase()) !== white) ||
                (piece.toLowerCase() === 'p' && move.from[0] !== move.to[0])
        });
    }

    function shortForm(move) {
        return move.san ? letters(move.san) : move.from + '–' + move.to;
    }

    function describe(move) {
        var text;
        if (/^[O0]-[O0]-[O0]/.test(move.san)) {
            text = t('castle_long');
        } else if (/^[O0]-[O0]/.test(move.san)) {
            text = t('castle_short');
        } else {
            text = t(move.captured ? 'capture' : 'move', { piece: t(PIECES[move.piece]), from: move.from, to: move.to });
        }
        if (move.promotion) { text = t('promotion', { move: text, piece: t(PIECES[move.promotion]) }); }
        if (/#$/.test(move.san)) { return t('mate', { move: text }); }
        if (/\+$/.test(move.san)) { return t('check', { move: text }); }
        return text;
    }

    /** The last position of the game, also while the program has not answered to a move on the page yet. */
    function liveNode() {
        if (aside && !window.livePgnTreeActive) { return aside.node; }
        var last = (window.fenHash && window.fenHash.last) || window.gameHistory;
        var shown = window.currentPosition;
        if (!last) { return shown || {}; }
        return shown && shown.previous === last && !window.webExploreMovesActive ? shown : last;
    }

    /** The tree of the running game. A game of the database that is looked at takes its place in the page. */
    function runningGame() {
        return (aside && !window.livePgnTreeActive ? aside.game : window.gameHistory) || {};
    }

    function turnOf(fen) {
        return String(fen || '').split(' ')[1] === 'b' ? 'black' : 'white';
    }

    function names() {
        var headers = runningGame().originalHeader || {};
        function name(colour) {
            return [headers[colour], playing[colour]].map(function (given) {
                return String(given || '').trim();
            }).find(function (given) { return given && given !== '?'; });
        }
        function shown(given) { return given && window.shownName ? window.shownName(given) : given; }
        if (window.PicoLichess.isBlank()) {
            return { white: (window._picoSystemInfo || {}).user_name || t('white'), black: window.PicoLichess.nobody() };
        }
        return { white: shown(name('White')) || t('white'), black: shown(name('Black')) || t('black') };
    }

    /** True when the message is only the move that is shown here in words. */
    function isTheMove(message, move) {
        function bare(text) {
            return text.replace(/^\s*\d+\s*\.+/, '').replace(/[\s+#x=:-]/g, '').toLowerCase();
        }
        var said = bare(message);
        return [move.san, shortForm(move), move.from + move.to].some(function (text) { return bare(text) === said; });
    }

    /** What the blue strip says: words, a move in large letters, and whether a way back is offered. */
    function whatToSay(message) {
        var live = liveNode();
        var shown = window.currentPosition || live;
        var pending = waits && announced && announced.fen === live.fen ? announced.move : null;
        var move = pending || (live.move ? complete(live.move, (live.previous || {}).fen) : null);
        var elsewhere = !window.livePgnTreeActive || (shown !== live && !window.isCurrentPicoLivePosition());
        if (!connected) { return { text: t('no_server') }; }
        if (document.querySelector('.dgt-clock-menu-active')) { return { text: message, large: true }; }
        if (window.PicoLichess.line()) { return { text: window.PicoLichess.line() }; }
        if (!window.PicoLichess.isOn() && !window.PicoScreenPlay.isOn() && byId('picoFooterDgt').classList.contains('footer-disconnected')) { return { text: t('no_board') }; }
        if (window.webExploreMovesActive) { return { text: t('trying'), back: true }; }
        if (window.PicoGame.drawIsOffered()) { return { text: t('draw_offered'), move: pending ? shortForm(pending) : '' }; }
        if (window.PicoBoardHints.words) { return { text: window.PicoBoardHints.words }; }  // pieces stand wrong
        // An answer to a key counts more than the note that this is not the current position. Without a clock the
        // message stands there all the time.
        if (message && !(elsewhere && window.isAnalysisClockMode()) && !(move && isTheMove(message, move))) {
            // The name of an opening or a comment must not hide the move that has to be made on the board
            var withMove = move && !window.isAnalysisClockMode() &&
                (pending || (!elsewhere && (message.length > 15 || message.indexOf(': ') > 0)));
            return {
                text: message, move: withMove ? shortForm(move) : '',
                large: !withMove && !elsewhere && message.length < 16, back: elsewhere
            };
        }
        if (elsewhere && !pending) {
            // For a game from the list the page keeps no position until the first step through it
            var seen = (window.currentPosition || {}).move;
            return {
                text: t(window.livePgnTreeActive ? 'earlier' : 'other_game'),
                move: seen ? letters(seen.san) : '', back: true
            };
        }
        if (!move) { return { text: t('starts', { name: names()[turnOf(live.fen)] }) }; }
        return {
            text: t(pending ? 'plays' : 'played', {
                name: names()[move.color === 'b' ? 'black' : 'white'], move: describe(move)
            }),
            move: shortForm(move),
            back: elsewhere
        };
    }

    function showClocks(live, result) {
        var players = names();
        var turn = turnOf(live.fen);
        var points = { '1-0': ['1', '0'], '0-1': ['0', '1'], '1/2-1/2': ['½', '½'] }[result];
        var blank = window.PicoLichess.isBlank();  // no opponent on Lichess yet
        var hidden = blank || window.isAnalysisClockMode();  // no clock is running there
        ['white', 'black'].forEach(function (colour, index) {
            var other = colour === 'white' ? t('white') : t('black');
            var toMove = !points && !blank && turn === colour;
            setText(part[colour + 'Name'], players[colour]);
            setText(part[colour + 'Tag'], blank ? (index ? '' : window.PicoLichess.account()) : points ? points[index] : toMove ? t('to_move')
                : players[colour] === other ? '' : other);
            part[colour].classList.toggle('iv-to-move', toMove);
            part[colour].classList.toggle('iv-over', !!points);
            var time = hidden || times[colour] === null ? '–:––' : times[colour];
            setText(part[colour + 'Time'], time);
            part[colour + 'Time'].classList.toggle('iv-long', time.length > 5);
        });
    }

    /** Hands suit one fixed time for the whole game only: with a bonus they would have to jump back. */
    function handsAreShown() {
        var system = window._picoSystemInfo || {};
        var face = (system.clock_hands || {}).face;
        return (face === 'hands' || face === 'hands-only') && (system.time_control || {}).mode === 'blitz' &&
            seconds.white !== null && seconds.black !== null && !window.isAnalysisClockMode();
    }

    /**
     * What the hands show. The times of the page are up to a second ahead, so only the server knows when a flag has
     * fallen; until then the hand waits a second before 6.
     */
    function leftForHands(colour) {
        var fallen = ((window._picoSystemInfo || {}).clock_hands || {}).fallen || [];
        var left = seconds[colour];
        if (left > 5) { return left; }  // set anew after the flag had fallen, see SET_ANEW in clockhands.py
        return fallen.indexOf(colour) >= 0 ? 0 : Math.max(left, 1);
    }

    /** The hands follow the times of the page, nothing is counted here. A time is up at 6 o'clock. */
    function showHands() {
        var choice = (window._picoSystemInfo || {}).clock_hands || {};
        var on = handsAreShown();
        if (part.root.classList.contains('iv-hands') !== on) {
            part.root.classList.toggle('iv-hands', on);
            fitBoard();
        }
        part.root.classList.toggle('iv-no-digits', on && choice.face === 'hands-only');
        ['white', 'black'].forEach(function (colour) {
            var dial = dials[colour];
            var left = on ? leftForHands(colour) : null;
            if (on && left !== seconds[colour]) { setText(part[colour + 'Time'], '0:0' + left); }
            part[colour].classList.toggle('iv-fallen', left === 0);
            if (left === dial.shown) { return; }
            var before = dial.shown;
            dial.shown = left;
            if (left === null) { return; }
            // A second or two less is a clock that runs. Anything else was set, and the hands glide there.
            var runs = before !== null && left < before && before - left < 3;
            var glides = before !== null && !runs;
            dial.room.classList.toggle('sweep', glides);
            dial.clock.place(6 * 3600 - left, glides, runs);
            if (runs) { setTimeout(dial.clock.step, choice.tick_delay || 0); }
        });
    }

    /** Marks the name of the player, where a tap signs in or out. */
    function markOwnName() {
        var head = part[(window.PicoGame.ownSide() || 'white') + 'Name'].parentNode;
        part.account.setAttribute('aria-label', t('account.title'));
        if (part.account.parentNode === head) { return; }
        head.insertBefore(part.person, head.firstChild);
        head.appendChild(part.account);
    }

    function showMoves(live) {
        var signature = live.fen + (words['ivory.white'] || '');
        if (part.moves.dataset.shows === signature) { return; }
        part.moves.dataset.shows = signature;
        part.moves.textContent = '';
        var number = 0;
        for (var node = runningGame().variations; node && node[0]; node = node[0].variations) {
            var before = (node[0].previous || {}).fen;
            var move = complete(node[0].move, before);
            if (move.color === 'w' || !number) {
                number = Number(move.variant_fullmove || String(before).split(' ')[5]) || number + 1;
                var pair = make('span', '', part.moves);
                make('i', '', pair).textContent = number + (move.color === 'w' ? '.' : '…');
            }
            part.moves.lastChild.append(' ' + letters(move.san));
        }
        part.moves.scrollTop = part.moves.scrollHeight;
    }

    function showKeys(live) {
        var system = window._picoSystemInfo || {};
        var symbol = byId('clockPauseResumeBtn').querySelector('.fa').classList;
        var over = window.PicoGame.isOver();
        var game = window.PicoGame;
        var locked = game.isOff('help');
        if (over || locked) {
            changeKey(part.pause, 'pause', 'pause');
        } else if (symbol.contains('fa-random')) {
            changeKey(part.pause, 'other', 'other_move');
        } else if (symbol.contains('fa-stop')) {
            changeKey(part.pause, 'now', 'move_now');
        } else if (symbol.contains('fa-pause')) {
            changeKey(part.pause, 'pause', 'pause');
        } else {
            changeKey(part.pause, 'play', live.move || system.game_started ? 'resume' : 'start');
        }
        part.hint.disabled = part.evaluation.disabled = locked;
        part.takeback.disabled = game.isOff('takeback');
        part.pause.disabled = game.isOff('pause');
        part.sides.disabled = game.isOff('sides');
        part.draw.disabled = byId('drawBtn').disabled;
        part.draw.classList.toggle('iv-attention', byId('drawBtn').classList.contains('gk-attention'));  // an offer waits
        part.resign.disabled = byId('resignBtn').disabled;
        changeKey(part.fresh, 'fresh', window.PicoLichess.searchWord());
        part.fresh.disabled = byId('newGameBtn').disabled;
        ['fresh', 'draw', 'resign', 'lichessOff'].forEach(function (name) {
            part[name].hidden = byId({ fresh: 'newGameBtn', draw: 'drawBtn', resign: 'resignBtn' }[name] || 'lichessOffBtn').hidden;
        });
        part.fresh.classList.toggle('iv-attention', !window.PicoLichess.isOn() && /^[01]/.test(runningGame().result || ''));  // the game is over
        part.sync.classList.toggle('iv-attention', byId('DgtSyncBtn').classList.contains('sync-attention'));
        ['download', 'sound'].forEach(function (name) {
            var original = name === 'sound' ? byId('btn-mute') : byId('clockPgnActions');
            part[name].hidden = !original.classList.contains('is-visible') || original.style.display === 'none';
        });
        changeKey(part.sound, byId('btn-mute').classList.contains('is-muted') ? 'silent' : 'sound', 'sound');
        part.root.classList.toggle('iv-in-clock-menu', !!document.querySelector('.dgt-clock-menu-active'));
        setText(part['iv-tile-trainer'], t((system.trainer || {}).enabled ? 'on' : 'off'));
        setText(part['iv-tile-lichess'], t((system.lichess || {}).enabled ? 'on' : 'off'));
        setText(part['iv-tile-appboard'], t((system.appboard || {}).enabled ? 'on' : 'off'));
    }

    function showOrientation() {
        var black = window.chessground1 && window.chessground1.state.orientation === 'black';
        part.root.classList.toggle('iv-black-below', !!black);
        part.coordinates.querySelectorAll('.iv-rank').forEach(function (rank, i) {
            setText(rank, String(black ? i + 1 : 8 - i));
        });
        part.coordinates.querySelectorAll('.iv-file').forEach(function (file, i) {
            setText(file, 'abcdefgh'[black ? 7 - i : i]);
        });
    }

    function draw() {
        refreshing = false;
        // Squares are lit for other reasons, too. Only this tells that a move waits to be made on the board.
        var before = waits;
        waits = (window._picoSystemInfo || {}).pending_engine_move === true;
        if (before && !waits) { announced = null; }
        var live = liveNode();
        var said = whatToSay(readClock());
        setText(part.sayText, said.text);
        setText(part.sayMove, said.move || '');
        part.say.classList.toggle('iv-large', !!said.large);
        part.toNow.hidden = !said.back;
        markOwnName();
        showClocks(live, runningGame().result);
        showHands();
        showMoves(live);
        showKeys(live);
        showOrientation();
    }

    /** Draws the pieces anew when something else on the page has taken room from the board or given it back. */
    function fitBoard() {
        var now = byId('board').offsetWidth;
        if (now === boardWidth) { return; }
        boardWidth = now;
        if (window.chessground1) { window.chessground1.redrawAll(); }
    }

    /** Many things change together; they are drawn once. */
    function refresh() {
        if (refreshing || !ready) { return; }
        refreshing = true;
        setTimeout(draw, 0);
    }

    /* -- listening to the original page ------------------------------------ */

    function after(name, then) {
        var original = window[name];
        window[name] = function () {
            var answer = original.apply(this, arguments);
            then.apply(this, arguments);
            return answer;
        };
    }

    function listen() {
        var headersAreOurs = true;
        var loadGame = window.loadGame;
        window.loadGame = function (lines, options) {
            var ofDatabase = !!options && options.livePgnTree === false;
            if (ofDatabase && window.livePgnTreeActive) { aside = { node: liveNode(), game: window.gameHistory }; }
            headersAreOurs = !ofDatabase;
            try {
                return loadGame.apply(this, arguments);
            } finally {
                headersAreOurs = true;
                refresh();
            }
        };
        after('highlightBoard', function (uci, play) {
            var position = liveNode();  // the page may show an earlier one
            if (play === 'computer' && position.fen && !(position.move && position.move.from + position.move.to === uci.slice(0, 4))) {
                var move = new window.Chess(position.fen, window.chessGameType).move(uci, { sloppy: true }) ||
                    { from: uci.slice(0, 2), to: uci.slice(2, 4), promotion: uci.slice(4), san: '' };
                announced = { fen: position.fen, move: complete(move, position.fen) };
            }
            refresh();
        });
        after('setHeaders', function (headers) {
            if (!headersAreOurs) { return; }
            playing = headers || {};
            if (aside && !window.livePgnTreeActive) { aside.game.result = playing.Result; }
            refresh();
        });
        after('updateStatus', refresh);
        after('updateWebExploreButton', refresh);
        after('syncClockControls', refresh);
        document.addEventListener('picoboardhints', refresh);
        document.addEventListener('picolichess', function () { refresh(); fitBoard(); });
        document.addEventListener('picoinfo', refresh);  // hands or digits, another time
        document.addEventListener('picowords', loadSettings);  // another language, see clock.html
        var menuWasOpen = false;
        after('setClockMenuActive', function (open) {
            if (menuWasOpen && !open) { loadSettings(); }  // the language may have changed there
            menuWasOpen = !!open;
            refresh();
        });
        after('getAllInfo', function () {  // called when the connection is there again
            connected = true;
            refresh();
        });
        // the original function was bound to the button before this runs
        byId('flipOrientationBtn').addEventListener('click', refresh);
        var observer = new MutationObserver(refresh);
        observer.observe(byId('DGTClockText'), { childList: true, subtree: true, characterData: true });
        // The page writes there that the connection is lost, but also every single question that got no answer
        new MutationObserver(function () {
            if (byId('DGTClockStatus').textContent === 'connecting…') { connected = false; }
            refresh();
        }).observe(byId('DGTClockStatus'), { childList: true });
        observer.observe(byId('picoFooterDgt'), { attributes: true });
        observer.observe(byId('btn-mute'), { attributes: true });
        observer.observe(byId('clockPgnActions'), { attributes: true });
        observer.observe(byId('DgtSyncBtn'), { attributes: true });
        // The bar of the evaluation and the counters of the variant Three-check take room from the board
        var room = new MutationObserver(fitBoard);
        room.observe(byId('evaluationBar'), { attributes: true, attributeFilter: ['style'] });
        room.observe(byId('checkCounters'), { attributes: true, attributeFilter: ['style'] });
        new MutationObserver(function (records) {
            records.forEach(function (record) {
                if (record.type === 'characterData') { translateLists(record.target); }
                record.addedNodes.forEach(translateLists);
            });
        }).observe(byId('row-tabs'), { childList: true, subtree: true, characterData: true });
    }

    buildGame();
    loadSettings();
    document.addEventListener('DOMContentLoaded', function () {
        buildMenu();
        // the scripts further down in the page set up what is listened to
        setTimeout(function () { listen(); applyWords(); ready = true; refresh(); }, 0);
    });
}());
