/*
  The page of the chess trainer: who practises, which lesson, and the lesson itself.
  Copyright (C) 2026 Andreas Rieger and Claude (AI by Anthropic)
  This file is part of PicoChess and is licensed under the GNU General Public
  License, version 3 or (at your option) any later version. See LICENSE.

  It draws what /trainer/status says (see docs/trainer.md) and sends what is tapped. The server
  judges every move; this script knows no chess beyond reading a FEN. Every text of a lesson and
  every name of a player is put into the page with textContent, never as HTML.

  One screen for each situation: the start (who practises, which lesson), a task with its board,
  and the way back of the pieces at the end.
*/
(function () {
    'use strict';

    var WORDS = {
        de: {
            back: 'Zur Partie', title: 'Trainer', end: 'Beenden', lessons: 'Lektionen', to_lesson: 'Zur Lektion',
            who: 'Wer übt?', guest: 'Gast', add: 'Neu', edit: 'Ändern', remove: 'Löschen', bin: 'Papierkorb ({n})',
            guest_note: 'Als Gast wird nichts gespeichert.', age: 'Stufe', kinder: 'Kinder', jugendliche: 'Jugendliche',
            erwachsene: 'Erwachsene', reading: 'Wird gelesen…', no_players: 'Spieler sind gerade nicht zu nutzen.',
            damaged: 'Beschädigte Lernstände: {n}. Sie lassen sich nur löschen.', delete_damaged: 'Beschädigte löschen',
            pick_lesson: 'Welche Lektion?', start: 'Anfangen', resume: 'Weitermachen', tasks: 'Aufgaben',
            solved: '{n} von {all} gelöst', on_board: 'am Brett', left_out: 'Lektionsdateien mit Fehlern wurden ausgelassen: {n}.',
            no_lessons: 'Es gibt keine Lektionen.', wait_move: 'PicoChess zieht noch, einen Moment…',
            task_of: 'Aufgabe {n} von {all}', hint: 'Tipp', more_hint: 'Noch ein Tipp', solution: 'Lösung', again: 'Nochmal',
            on_display: 'Am Display weiter', next: 'Weiter', finish: 'Fertig', done: 'Fertig', yes: 'Ja', no: 'Nein',
            squares_done: 'Fertig ({n})', solution_title: 'Lösung zeigen?',
            solution_text: 'Dann zählt die Aufgabe nicht als gelöst.', show: 'Zeigen', cancel: 'Abbrechen',
            lesson_done: 'Geschafft!', lesson_result: '{n} von {all} Aufgaben gelöst', again_lesson: 'Von vorn',
            other_lesson: 'Andere Lektion', hands: 'Handgriffe: {n}', restore_game: 'Zurück zur Partie ({n} Handgriffe)',
            restore_zero: 'Zurück zur Partie', restore_new: 'Neue Partie aufstellen ({n} Handgriffe)',
            restore_new_zero: 'Neue Partie', restore_now: 'Sofort beenden', practise: 'Weiter üben', leave: 'Trainer beenden?',
            restore_title: 'Figuren zurückstellen', no_board: 'Das Brett wird nicht gelesen.',
            no_link: 'Keine Verbindung zu PicoChess.', name: 'Name', picture: 'Bild', more_pictures: 'Andere Bilder',
            create: 'Anlegen', save: 'Speichern', new_player: 'Neuer Spieler', change_player: 'Spieler ändern',
            delete_title: '„{name}“ löschen?', delete_text: 'Aus dem Papierkorb lässt sich der Spieler 7 Tage lang zurückholen.',
            to_bin: 'In den Papierkorb', forever: 'Sofort und für immer', restore: 'Zurückholen', empty_bin: 'Papierkorb leeren',
            empty_title: 'Papierkorb leeren?', empty_text: 'Alle gelöschten Spieler sind dann für immer weg.', empty: 'Leeren',
            close: 'Schließen', password: 'Bitte melde dich an.', users: 'Benutzer und Passwörter', account: 'Mein Zugang',
            newer: 'Der Lernstand stammt von einer neueren Version und wird nicht geändert.', collected: 'Geschlagen: {n} von {all}',
            found: 'Gefunden: {n} von {all}', solution_moves: 'Der Weg: {list}', lesson_over: 'Durchgesehen',
            forever_title: '„{name}“ für immer löschen?', forever_text: 'Der Spieler und sein Lernstand lassen sich nicht zurückholen.', moves: 'Züge: {n}', mistakes: 'Fehler: {n}',
            who_allows: 'Wer erlaubt das?', password_of: 'Passwort von „{name}“', added: '„{name}“ ist angelegt.'
        },
        en: {
            back: 'To the game', title: 'Trainer', end: 'End', lessons: 'Lessons', to_lesson: 'To the lesson',
            who: 'Who practises?', guest: 'Guest', add: 'New', edit: 'Change', remove: 'Delete', bin: 'Bin ({n})',
            guest_note: 'Nothing is saved for a guest.', age: 'Level', kinder: 'Children', jugendliche: 'Teenagers',
            erwachsene: 'Adults', reading: 'Reading…', no_players: 'The players cannot be used just now.',
            damaged: 'Damaged records: {n}. They can only be deleted.', delete_damaged: 'Delete damaged',
            pick_lesson: 'Which lesson?', start: 'Start', resume: 'Go on', tasks: 'Tasks', solved: '{n} of {all} solved',
            on_board: 'on the board', left_out: 'Lesson files with mistakes were left out: {n}.', no_lessons: 'There are no lessons.',
            wait_move: 'PicoChess is still moving, one moment…', task_of: 'Task {n} of {all}', hint: 'Hint',
            more_hint: 'Another hint', solution: 'Solution', again: 'Again', on_display: 'Go on on the display', next: 'Next',
            finish: 'Finish', done: 'Done', yes: 'Yes', no: 'No', squares_done: 'Done ({n})', solution_title: 'Show the solution?',
            solution_text: 'The task then does not count as solved.', show: 'Show', cancel: 'Cancel', lesson_done: 'Done!',
            lesson_result: '{n} of {all} tasks solved', again_lesson: 'From the start', other_lesson: 'Another lesson',
            hands: 'Hand moves: {n}', restore_game: 'Back to the game ({n} hand moves)', restore_zero: 'Back to the game',
            restore_new: 'Set up a new game ({n} hand moves)', restore_new_zero: 'New game', restore_now: 'End at once',
            practise: 'Go on practising', leave: 'Leave the trainer?', restore_title: 'Put the pieces back',
            no_board: 'The board is not read.', no_link: 'No connection to PicoChess.', name: 'Name', picture: 'Picture',
            more_pictures: 'Other pictures', create: 'Add', save: 'Save', new_player: 'New player', change_player: 'Change player',
            delete_title: 'Delete “{name}”?', delete_text: 'From the bin the player can be brought back for 7 days.',
            to_bin: 'Into the bin', forever: 'At once and for good', restore: 'Bring back', empty_bin: 'Empty the bin',
            empty_title: 'Empty the bin?', empty_text: 'All deleted players are gone for good.', empty: 'Empty', close: 'Close',
            password: 'Please sign in.', users: 'Users and passwords', account: 'My account',
            newer: 'This record was made by a newer version and is not changed.', collected: 'Captured: {n} of {all}',
            found: 'Found: {n} of {all}', solution_moves: 'The way: {list}', lesson_over: 'Gone through',
            forever_title: 'Delete “{name}” for good?', forever_text: 'The player and the record cannot be brought back.', moves: 'Moves: {n}', mistakes: 'Mistakes: {n}',
            who_allows: 'Who allows this?', password_of: 'Password of “{name}”', added: '“{name}” has been added.'
        }
    };
    var AGES = ['kinder', 'jugendliche', 'erwachsene'];
    var FILES = 'abcdefgh';
    var COLOURS = ['#c0392b', '#1f4fc0', '#0c7a3f', '#8a4b00', '#6b2c91', '#00727a', '#a3216b', '#151412'];
    // 32 drawings of our own for the pictures of the players, in a box of 24 by 24
    var SYMBOLS = [
        'M12 3l2.6 5.8 6.4.7-4.8 4.3 1.3 6.3L12 17l-5.5 3.1 1.3-6.3L3 9.5l6.4-.7z',
        'M12 20C5 15 3 12 3 8.8 3 6 5 4.5 7.4 4.5c2 0 3.6 1.2 4.6 3 1-1.8 2.6-3 4.6-3C19 4.5 21 6 21 8.8 21 12 19 15 12 20z',
        'M12 7a5 5 0 1 1 0 10 5 5 0 0 1 0-10zM11 1h2v4h-2zM11 19h2v4h-2zM1 11h4v2H1zM19 11h4v2h-4zM3.5 4.9l1.4-1.4 2.8 2.8-1.4 1.4zM16.3 17.7l1.4-1.4 2.8 2.8-1.4 1.4zM3.5 19.1l2.8-2.8 1.4 1.4-2.8 2.8zM16.3 6.3l2.8-2.8 1.4 1.4-2.8 2.8z',
        'M15 3a9.5 9.5 0 1 0 6 16.5A8 8 0 0 1 15 3z',
        'M6 19a4.5 4.5 0 0 1-.5-9A6.5 6.5 0 0 1 18 9.5 4.8 4.8 0 0 1 17.5 19z',
        'M12 2a3.5 3.5 0 0 1 3.4 4.4A3.5 3.5 0 0 1 20 9.6a3.5 3.5 0 0 1-2.5 3.9 3.5 3.5 0 0 1-1 5.9 3.5 3.5 0 0 1-4.5-1.8 3.5 3.5 0 0 1-4.5 1.8 3.5 3.5 0 0 1-1-5.9A3.5 3.5 0 0 1 4 9.6a3.5 3.5 0 0 1 4.6-3.2A3.5 3.5 0 0 1 12 2zm0 7a3 3 0 1 0 0 6 3 3 0 0 0 0-6z',
        'M20 3C9 3 4 9 4 15c0 1 .2 2 .5 2.8L3 21h2.5l1-2C16 21 21 12 20 3zM7 17c2-5 6-8 9-9-4 3-7 6-8 9z',
        'M12 2l6 8h-3l5 7h-6v5h-4v-5H4l5-7H6z',
        'M12 3l10 9h-3v9h-5v-6h-4v6H5v-9H2z',
        'M11 2v13H4zM13 4l7 11h-7zM2 17h20l-3 5H5z',
        'M5 10l2-5h10l2 5 2 1v7h-2v2h-3v-2H8v2H5v-2H3v-7zm3-3l-1 3h10l-1-3zM7 13a1.5 1.5 0 1 0 0 3 1.5 1.5 0 0 0 0-3zm10 0a1.5 1.5 0 1 0 0 3 1.5 1.5 0 0 0 0-3z',
        'M12 2a7 7 0 0 1 7 7c0 4-4 8-6 9l1.5 2h-5L11 18c-2-1-6-5-6-9a7 7 0 0 1 7-7z',
        'M8 2a6 6 0 0 1 5.6 8.2L22 18.5V22h-4v-3h-3v-3h-2.2l-1.6-1.6A6 6 0 1 1 8 2zm-1 4a2 2 0 1 0 0 4 2 2 0 0 0 0-4z',
        'M12 2a2 2 0 0 1 2 2c3 1 4 4 4 8l2 5H4l2-5c0-4 1-7 4-8a2 2 0 0 1 2-2zM9.5 19h5a2.5 2.5 0 0 1-5 0z',
        'M12 1a3 3 0 0 1 1 5.8V9h4v2h-4v9c3-.4 5.3-2.3 6-5l-2 .5 3-4 3 4-2-.3c-.8 4.3-4.6 7.3-9 7.3s-8.2-3-9-7.3l-2 .3 3-4 3 4-2-.5c.7 2.7 3 4.6 6 5v-9H7V9h4V6.8A3 3 0 0 1 12 1z',
        'M5 2h2v20H5zM8 3h12l-3 4.5L20 12H8z',
        'M3 7l5 4 4-7 4 7 5-4-2 11H5zM5 19h14v2H5z',
        'M6 3h12l4 6-10 12L2 9zM6.5 5L5 8h4zM14 5h-4l-1 3h6zM17.5 5L15 8h4z',
        'M12 2c4 6 7 9 7 13a7 7 0 0 1-14 0c0-4 3-7 7-13z',
        'M13 1c1 5 7 7 7 13a8 8 0 0 1-16 0c0-4 2-6 4-8 0 3 1 4 2 4 0-3 0-6 3-9zm-1 12c-1 2-3 3-3 5.500a3 3 0 0 0 6 0c0-2-1.500-3-3-5.500z',
        'M14 1L4 14h6l-2 9 11-14h-7z',
        'M12 3c6 0 10 4 10 9-2-2-4-2-5 0-1-2-3-2-4 0v7a3 3 0 0 1-6 0h2a1 1 0 0 0 2 0v-7c-1-2-3-2-4 0-1-2-3-2-5 0 0-5 4-9 10-9z',
        'M12 7c3-3 9-1.500 9 5s-4 10-6 10c-1.500 0-1.500-1-3-1s-1.500 1-3 1c-2 0-6-3.500-6-10s6-8 9-5zm0-1c0-3 2-5 5-5-.3 3-2 5-5 5z',
        'M12 3c6 0 10 4 10 9H2c0-5 4-9 10-9zM8 7a1.5 1.5 0 1 0 0 3 1.5 1.5 0 0 0 0-3zm8 1a1.5 1.5 0 1 0 0 3 1.5 1.5 0 0 0 0-3zM9 13h6l1 8H8z',
        'M12 1l8 9-8 9-8-9zm0 3l-5 6 5 6zM11 19h2l1 2-2 2-2-2z',
        'M12 1c4 3 5 8 4 13l3 3v4l-4-2H9l-4 2v-4l3-3C7 9 8 4 12 1zm0 6a2 2 0 1 0 0 4 2 2 0 0 0 0-4zM10 20h4l-2 3z',
        'M2 12c3-5 7-7 10-7 4 0 7 3 8 5l2-3v10l-2-3c-1 2-4 5-8 5-3 0-7-2-10-7zm6-3a1.5 1.5 0 1 0 0 3 1.5 1.5 0 0 0 0-3z',
        'M11 8C9 3 2 2 2 7c0 4 3 6 6 6-4 1-5 8 0 8 2 0 3-3 3-5zm2 0c2-5 9-6 9-1 0 4-3 6-6 6 4 1 5 8 0 8-2 0-3-3-3-5z',
        'M9 3h11v13a3.5 3.5 0 1 1-2-3.2V7h-7v12a3.5 3.5 0 1 1-2-3.2z',
        'M7 2c2 0 4 1.500 5 4 1-2.500 3-4 5-4a3 3 0 0 1 1 5.800V8h3v5h-2v9H5v-9H3V8h3v-.2A3 3 0 0 1 7 2zm4 8H5v1h6zm8 0h-6v1h6zm-8 3H7v7h4zm2 0v7h4v-7z',
        'M1 21l8-15 4 7 3-4 7 12zM9 9l-2 4 2-1 2 1z',
        'M4 4h16v16H4zM7 7v4h4V7zm6 6v4h4v-4z'
    ];

    var text = WORDS[document.body.dataset.language] || (window.picoWords ? window.picoWords.dict(WORDS.en) : WORDS.en);
    var pieceSet = document.body.dataset.pieces || 'merida';
    var strip = document.getElementById('strip');
    var page = document.getElementById('page');
    var toastLine = document.getElementById('toast');

    var status = null;          // the last state from the server
    var lessons = null;         // {bereit, ausgelassen, lektionen}
    var players = null;         // the answer of /trainer/spieler
    var progress = {};          // ids of solved tasks of the chosen player
    var browsing = false;       // the start screen is shown although a lesson is on
    var chosen = stored('trainer-player') || 'gast';
    var guestAge = AGES.indexOf(stored('trainer-age')) >= 0 ? stored('trainer-age') : 'erwachsene';
    var openLesson = null;      // the lesson whose tasks are listed
    var picked = [];            // squares of a task of the kind "felder"
    var from = null;            // the square a move starts from
    var taskKey = '';           // what picked and from belong to
    var view = null;            // the board view, made once for each screen of a task
    var viewPlace = null;
    var online = true;
    var busy = false;           // a command is on its way
    var toastTimer = null;
    var openDialog = null;
    var sending = {};           // commands about players that have no answer yet
    var playersTimer = null;
    var told = '';              // the hint, message and question that have been scrolled into view

    /* -- small things ----------------------------------------------------- */

    function stored(key) {
        try { return window.localStorage.getItem(key); } catch (error) { return null; }
    }
    function store(key, value) {
        try { window.localStorage.setItem(key, value); } catch (error) { /* private window */ }
    }

    function t(key, values) {
        var out = text[key] || key;
        Object.keys(values || {}).forEach(function (name) { out = out.split('{' + name + '}').join(values[name]); });
        return out;
    }

    function el(tag, className, content, parent) {
        var node = document.createElement(tag);
        if (className) { node.className = className; }
        if (content !== undefined && content !== null) { node.textContent = content; }
        if (parent) { parent.appendChild(node); }
        return node;
    }

    function button(parent, className, label, action) {
        var node = el('button', className, label, parent);
        node.type = 'button';
        if (action) { node.addEventListener('click', action); }
        return node;
    }

    function empty(node) { while (node.firstChild) { node.removeChild(node.firstChild); } }

    function toast(message) {
        if (!message) { return; }
        toastLine.textContent = message;
        toastLine.hidden = false;
        clearTimeout(toastTimer);
        toastTimer = setTimeout(function () { toastLine.hidden = true; }, 5000);
    }

    /** A date of the server (year-month-day) in the way the language writes it. */
    function day(date) {
        var parts = String(date || '').split('-');
        // English keeps year-month-day, which nobody can read the wrong way round
        var between = { de: '.', nl: '-', fr: '/', es: '/', it: '/' }[document.body.dataset.language];
        return between && parts.length === 3 ? parts.reverse().join(between) : date;
    }

    /** A picture of a player as SVG. */
    function avatar(bild, size) {
        var NS = 'http://www.w3.org/2000/svg';
        var svg = document.createElementNS(NS, 'svg');
        svg.setAttribute('viewBox', '0 0 32 32');
        svg.setAttribute('class', 'avatar');
        svg.setAttribute('aria-hidden', 'true');
        if (size) { svg.style.width = svg.style.height = size; }
        var colour = bild ? COLOURS[bild.farbe % COLOURS.length] : '#5d574b';
        var frame = bild ? bild.rahmen % 4 : 0;
        var shape = document.createElementNS(NS, frame === 3 ? 'rect' : 'circle');
        if (frame === 3) {
            ['x', 'y'].forEach(function (a) { shape.setAttribute(a, '1.5'); });
            ['width', 'height'].forEach(function (a) { shape.setAttribute(a, '29'); });
        } else {
            shape.setAttribute('cx', '16');
            shape.setAttribute('cy', '16');
            shape.setAttribute('r', '15');
        }
        shape.setAttribute('fill', colour);
        shape.setAttribute('stroke', '#fff');
        shape.setAttribute('stroke-width', frame === 1 ? '2.4' : '1');
        if (frame === 2) { shape.setAttribute('stroke-dasharray', '3 2'); shape.setAttribute('stroke-width', '2'); }
        svg.appendChild(shape);
        var path = document.createElementNS(NS, 'path');
        path.setAttribute('d', bild ? SYMBOLS[bild.symbol % SYMBOLS.length] : 'M12 12a4.5 4.5 0 1 0 0-9 4.5 4.5 0 0 0 0 9zm-8 9c0-4 4-7 8-7s8 3 8 7z');
        path.setAttribute('fill', '#fff');
        path.setAttribute('fill-rule', 'evenodd');
        path.setAttribute('transform', 'translate(6.4 6.4) scale(.8)');
        svg.appendChild(path);
        return svg;
    }

    /* -- dialogs ----------------------------------------------------------- */

    /** A box over the page. ``build`` fills it and gets the function that closes it. */
    function dialog(title, build) {
        if (openDialog) { openDialog(); }
        var back = el('div', 'dialog-back', null, document.body);
        var box = el('div', 'dialog', null, back);
        box.setAttribute('role', 'dialog');
        box.setAttribute('aria-modal', 'true');
        el('h2', '', title, box);
        var born = Date.now();
        function close() {
            document.removeEventListener('keydown', key);
            back.remove();
            if (openDialog === close) { openDialog = null; }
        }
        function key(event) { if (event.key === 'Escape') { close(); } }
        document.addEventListener('keydown', key);
        // A second tap of a double tap must not answer the question.
        back.addEventListener('click', function (event) {
            if (Date.now() - born < 400) { event.stopPropagation(); event.preventDefault(); }
        }, true);
        openDialog = close;
        build(box, close);
        var first = box.querySelector('[data-safe], input');
        if (first) { first.focus(); }
        return close;
    }

    function question(title, message, choices) {
        dialog(title, function (box, close) {
            if (message) { el('p', '', message, box); }
            var row = el('div', 'choices', null, box);
            choices.forEach(function (choice) {
                var key = button(row, choice.kind || '', choice.label, function () {
                    close();
                    if (choice.action) { choice.action(); }
                });
                if (!choice.action) { key.setAttribute('data-safe', ''); }
            });
        });
    }

    /* -- the server --------------------------------------------------------- */

    function api(address, body) {
        var options = { cache: 'no-store', headers: {} };
        if (body) {
            options.method = 'POST';
            options.body = JSON.stringify(body);
            options.headers['Content-Type'] = 'application/json';
        }
        return fetch(address, options).then(function (response) {
            if (response.status === 401) { throw new Error(t('password')); }
            return response.json().then(function (data) { return { ok: response.ok, data: data }; });
        });
    }

    function lost() {
        if (online) { online = false; render(); }
    }

    /** Take over a state of the trainer, and draw again. */
    function take(news) {
        var wasOn = status && status.an;
        status = news;
        online = true;
        if (!news.an) { browsing = false; }
        if (wasOn && !news.an) { loadProgress(); loadPlayers(); }
        render();
    }

    /** Waits for news and draws it. A state that is older than the one shown is not taken. */
    function poll() {
        var asked = status ? status.nr : null;
        // While the trainer is off the lock of the board is not announced: ask again every few seconds.
        var wait = status && status.an ? '?nr=' + asked : '';
        api('/trainer/status' + wait).then(function (answer) {
            if (!answer.ok) { throw new Error(answer.data.text || ''); }
            var news = answer.data;
            var changed = !status || !online || news.nr > status.nr || (status.nr === asked && changedFrom(status, news));
            if (changed) { take(news); }
            setTimeout(poll, news.an ? 0 : 3000);
        }).catch(function (error) {
            lost();
            if (error && error.message === t('password')) { toast(error.message); }
            setTimeout(poll, 3000);
        });
    }

    function changedFrom(old, news) {
        return old.nr !== news.nr || JSON.stringify(old.sperre) !== JSON.stringify(news.sperre) || old.bereit !== news.bereit;
    }

    /** Sends an action of the trainer. The step the page shows goes along, so that a late tap is refused. */
    function act(action, extra, again) {
        if (busy) { return Promise.resolve(false); }
        busy = true;
        var body = { aktion: action };
        if (status && status.schritt !== undefined && ['start', 'beenden'].indexOf(action) < 0) { body.schritt = status.schritt; }
        Object.keys(extra || {}).forEach(function (key) { body[key] = extra[key]; });
        return api('/trainer/action', body).then(function (answer) {
            busy = false;
            if (answer.data.status) { take(answer.data.status); }
            if (answer.ok) { return true; }
            // PicoChess may be taking a move just now; it is ready in a moment.
            if (action === 'start' && answer.data.grund === 'engine_rechnet' && (again || 0) < 3) {
                toast(t('wait_move'));
                return new Promise(function (resolve) { setTimeout(resolve, 1500); }).then(function () {
                    return act(action, extra, (again || 0) + 1);
                });
            }
            toast(answer.data.text);
            return false;
        }).catch(function (error) {
            busy = false;
            toast(error && error.message === t('password') ? error.message : t('no_link'));
            return false;
        });
    }

    function loadLessons() {
        var age = currentAge();
        api('/trainer/lektionen?altersstufe=' + encodeURIComponent(age)).then(function (answer) {
            if (!answer.ok) { return; }
            lessons = answer.data;
            if (!lessons.bereit) { setTimeout(loadLessons, 1000); }
            render();
        }).catch(function () { setTimeout(loadLessons, 3000); });
    }

    function loadPlayers() {
        clearTimeout(playersTimer);
        api('/trainer/spieler').then(function (answer) {
            players = answer.ok ? answer.data : { bereit: true, fehler: answer.data.text, spieler: [], defekte: [], papierkorb: [], frei: [] };
            if (!players.bereit) { playersTimer = setTimeout(loadPlayers, 1000); }
            else if (!players.fehler) { checkChosen(); }
            else { chosen = 'gast'; playersTimer = setTimeout(loadPlayers, 30000); }
            render();
        }).catch(function () { playersTimer = setTimeout(loadPlayers, 3000); });
    }

    function playerById(kennung) {
        return ((players || {}).spieler || []).filter(function (p) { return p.kennung === kennung; })[0] || null;
    }

    /** The player chosen in this browser may have been deleted on another device. */
    function checkChosen() {
        if (players.nur) {  // signed in on another device as one player: nobody else can be chosen, see docs/accounts.md
            if (chosen !== players.nur) { choose(players.nur); } else { loadProgress(); loadLessons(); }
            return;
        }
        if (stored('trainer-player') === null && playerById(players.ich)) { choose(players.ich); return; }  // who has signed in
        if (chosen !== 'gast' && !playerById(chosen)) { choose('gast'); } else { loadProgress(); loadLessons(); }
    }

    function currentAge() {
        var player = chosen === 'gast' ? null : playerById(chosen);
        return player ? player.altersstufe : guestAge;
    }

    function choose(kennung) {
        chosen = kennung;
        store('trainer-player', kennung);
        progress = {};
        openLesson = null;
        loadProgress();
        loadLessons();
        render();
    }

    function loadProgress() {
        var wanted = chosen;
        if (wanted === 'gast') { progress = {}; return; }
        api('/trainer/lernstand?spieler=' + encodeURIComponent(wanted)).then(function (answer) {
            if (!answer.ok || chosen !== wanted) { return; }
            progress = {};
            answer.data.geloest.forEach(function (id) { progress[id] = true; });
            render();
        }).catch(function () {});
    }

    function playerAction(body, done) {
        var sent = JSON.stringify(body);
        if (sending[sent]) { return; }  // a double tap: the first one is on its way
        sending[sent] = true;
        api('/trainer/spieler', body).then(function (answer) {
            delete sending[sent];
            if (!answer.ok) { toast(answer.data.text); return; }
            players = answer.data;
            if (done) { done(); }
            checkChosen();
            render();
        }).catch(function () { delete sending[sent]; toast(t('no_link')); });
    }

    /* -- the strip on top --------------------------------------------------- */

    function renderStrip() {
        empty(strip);
        var on = status && status.an;
        var inLesson = on && status.stufe === 'lektion';
        if (!on) {
            var home = el('a', 'strip-key strip-back', '‹ ' + t('back'), strip);
            home.href = '/';
        } else {
            button(strip, 'strip-key strip-back', '× ' + t('end'), askToEnd);
        }
        if (on && browsing && inLesson) {
            button(strip, 'strip-key', t('to_lesson'), function () { browsing = false; render(); });
        } else if (inLesson) {
            button(strip, 'strip-key', t('lessons'), function () { browsing = true; loadProgress(); render(); });
        }
        var title = inLesson && !browsing ? status.lektion.titel : t('title');
        el('h1', '', title, strip);
        if (on && status.spieler) {
            var who = el('div', 'strip-player', null, strip);
            var player = playerById(status.spieler.kennung);
            who.appendChild(avatar(player && player.bild));
            el('span', '', status.spieler.name || t('guest'), who);
        }
    }

    /* -- the start screen ---------------------------------------------------- */

    function renderHome() {
        var home = el('div', 'home', null, page);
        renderPlayers(el('section', 'players black', null, home));
        renderLessons(el('section', 'lessons', null, home));
    }

    function renderPlayers(box) {
        el('h2', '', t('who'), box);
        if (!players || !players.bereit) { el('p', 'soft', t('reading'), box); return; }
        if (players.fehler) { el('p', 'error', t('no_players') + ' ' + players.fehler, box); }
        var grid = el('div', 'player-grid', null, box);
        if (!players.nur) { playerTile(grid, 'gast', t('guest'), null); }
        players.spieler.forEach(function (player) { playerTile(grid, player.kennung, player.name, player); });
        if (!players.fehler && players.anlegen && players.anlegen.darf) {  // see Accounts.adding()
            var add = button(grid, 'player new', '', function () { playerForm(null); });
            el('span', 'plus', '+', add);
            el('span', '', t('add'), add);
        }
        var player = chosen === 'gast' ? null : playerById(chosen);
        if (player) {
            var row = el('div', 'row', null, box);
            button(row, 'key', t('edit'), function () { playerForm(player); });
            if (!players.nur) { button(row, 'key', t('remove'), function () { askToDelete(player); }); }
            if (player.hinweis) { el('p', 'error', t(player.hinweis === 'neuer_stand' ? 'newer' : 'no_players'), box); }
        } else if (!players.nur) {
            el('p', 'soft', t('guest_note'), box);
            el('h3', '', t('age'), box);
            ages(box, guestAge, function (age) { guestAge = age; store('trainer-age', age); loadLessons(); render(); });
        }
        if (players.defekte && players.defekte.length) {
            el('p', 'error', t('damaged', { n: players.defekte.length }), box);
            button(box, 'key', t('delete_damaged'), function () {
                question(t('delete_damaged') + '?', '', [
                    { label: t('cancel') },
                    { label: t('forever'), kind: 'danger', action: function () {
                        players.defekte.forEach(function (kennung) { playerAction({ aktion: 'loeschen', kennung: kennung, sofort: true }); });
                    } }
                ]);
            });
        }
        if (players.papierkorb && players.papierkorb.length) {
            button(box, 'key bin', t('bin', { n: players.papierkorb.length }), showBin);
        }
        el('a', 'users-link', t(players.nur ? 'account' : 'users'), box).href = '/users';
    }

    function playerTile(grid, kennung, name, player) {
        var tile = button(grid, 'player' + (chosen === kennung ? ' chosen' : ''), '', function () { choose(kennung); });
        tile.setAttribute('aria-pressed', String(chosen === kennung));
        tile.appendChild(avatar(player && player.bild));
        el('span', name.split(/\s+/).some(function (word) { return word.length > 10; }) ? 'long' : '', name, tile);
    }

    function ages(parent, value, pick) {
        var row = el('div', 'row ages', null, parent);
        AGES.forEach(function (age) {
            var key = button(row, 'key' + (age === value ? ' chosen' : ''), t(age), function () { pick(age); });
            key.setAttribute('aria-pressed', String(age === value));
        });
    }

    /** Asks at the display who allows a new player, see Accounts._confirm(). Returns what puts the answer into a command. */
    function approval(box) {
        var may = (players.anlegen || {}).mit || [];
        var people = players.spieler.filter(function (one) { return may.indexOf(one.kennung) >= 0; });
        if (!people.length) { return function () {}; }
        var by = people[0], label = null;
        if (people.length > 1) {
            el('h3', '', t('who_allows'), box);
            var row = el('div', 'row ages', null, box);
            var draw = function () {
                empty(row);
                people.forEach(function (one) {
                    button(row, 'key' + (one === by ? ' chosen' : ''), one.name, function () { by = one; draw(); }).setAttribute('aria-pressed', String(one === by));
                });
                if (label) { label.textContent = t('password_of', { name: by.name }); }
            };
            draw();
        }
        var place = el('label', 'field', null, box);
        label = el('span', '', t('password_of', { name: by.name }), place);
        var own = el('input', '', null, place);
        own.type = 'password';
        own.autocomplete = 'off';
        return function (body) { body.von = by.kennung; body.passwort = own.value; };
    }

    function playerForm(player) {
        var bild = player ? player.bild : null;
        var age = player ? player.altersstufe : guestAge;
        var free = (players.frei || []).slice();
        var shown = [];
        function shuffle() {
            var pool = free.slice(), picks = [];
            while (picks.length < 10 && pool.length) { picks.push(pool.splice(Math.floor(Math.random() * pool.length), 1)[0]); }
            shown = player ? [player.bild].concat(picks) : picks;
        }
        shuffle();
        if (!bild && shown.length) { bild = shown[0]; }
        dialog(t(player ? 'change_player' : 'new_player'), function (box, close) {
            var label = el('label', 'field', t('name'), box);
            var input = el('input', '', null, label);
            input.type = 'text';
            input.maxLength = 20;
            input.autocomplete = 'off';
            input.value = player ? player.name : '';
            el('h3', '', t('picture'), box);
            var pictures = el('div', 'pictures', null, box);
            function drawPictures() {
                empty(pictures);
                shown.forEach(function (one) {
                    var same = bild && one.symbol === bild.symbol && one.farbe === bild.farbe && one.rahmen === bild.rahmen;
                    var key = button(pictures, 'picture' + (same ? ' chosen' : ''), '', function () { bild = one; drawPictures(); });
                    key.setAttribute('aria-pressed', String(Boolean(same)));
                    key.appendChild(avatar(one));
                });
                button(pictures, 'key', t('more_pictures'), function () { shuffle(); drawPictures(); });
            }
            drawPictures();
            el('h3', '', t('age'), box);
            var agePlace = el('div', '', null, box);
            function drawAges() { empty(agePlace); ages(agePlace, age, function (value) { age = value; drawAges(); }); }
            drawAges();
            var allow = player ? function () {} : approval(box);
            var row = el('div', 'choices', null, box);
            button(row, '', t('cancel'), close);
            button(row, 'primary', t(player ? 'save' : 'create'), function () {
                var name = input.value.trim();
                if (!name) { input.focus(); return; }
                var body = { aktion: player ? 'aendern' : 'anlegen', name: name, altersstufe: age, bild: bild };
                if (player) { body.kennung = player.kennung; }
                allow(body);
                var before = (players.spieler || []).map(function (p) { return p.kennung; });
                playerAction(body, function () {
                    close();
                    var fresh = player ? player : players.spieler.filter(function (p) { return before.indexOf(p.kennung) < 0; })[0];
                    if (fresh) { chosen = fresh.kennung; store('trainer-player', chosen); progress = {}; }
                    else { toast(t('added', { name: name })); }  // a device of one player does not see the others
                });
            });
        });
    }

    function askToDelete(player) {
        question(t('delete_title', { name: player.name }), t('delete_text'), [
            { label: t('cancel') },
            { label: t('to_bin'), action: function () { playerAction({ aktion: 'loeschen', kennung: player.kennung }); } },
            { label: t('forever'), kind: 'danger', action: function () {
                question(t('forever_title', { name: player.name }), t('forever_text'), [
                    { label: t('cancel') },
                    { label: t('forever'), kind: 'danger', action: function () {
                        playerAction({ aktion: 'loeschen', kennung: player.kennung, sofort: true });
                    } }
                ]);
            } }
        ]);
    }

    function showBin() {
        dialog(t('bin', { n: players.papierkorb.length }), function (box, close) {
            var list = el('ul', 'bin-list', null, box);
            players.papierkorb.forEach(function (player) {
                var item = el('li', '', null, list);
                item.appendChild(avatar(player.bild));
                el('span', '', player.name + ' (' + day(player.am) + ')', item);
                button(item, 'key', t('restore'), function () {
                    playerAction({ aktion: 'wiederherstellen', kennung: player.kennung }, close);
                });
            });
            var row = el('div', 'choices', null, box);
            button(row, '', t('close'), close).setAttribute('data-safe', '');
            button(row, 'danger', t('empty_bin'), function () {
                question(t('empty_title'), t('empty_text'), [
                    { label: t('cancel') },
                    { label: t('empty'), kind: 'danger', action: function () { playerAction({ aktion: 'papierkorb_leeren' }); } }
                ]);
            });
        });
    }

    function renderLessons(box) {
        el('h2', '', t('pick_lesson'), box);
        if (status && !status.an && status.sperre) { el('p', 'blocked', status.sperre.text, box); }
        if (!lessons || !lessons.bereit) { el('p', 'soft', t('reading'), box); return; }
        if (lessons.ausgelassen) { el('p', 'error', t('left_out', { n: lessons.ausgelassen }), box); }
        if (!lessons.lektionen.length) { el('p', 'soft', t('no_lessons'), box); }
        var locked = Boolean(status && !status.an && status.sperre);
        lessons.lektionen.forEach(function (lesson) {
            var card = el('article', 'lesson', null, box);
            var head = el('div', 'lesson-head', null, card);
            var words = el('div', 'lesson-words', null, head);
            el('h3', '', lesson.titel, words);
            if (lesson.einleitung) { el('p', 'soft', lesson.einleitung, words); }
            var solved = lesson.aufgaben.filter(function (task) { return progress[task.id]; }).length;
            if (chosen !== 'gast') {
                el('p', 'count', t('solved', { n: solved, all: lesson.aufgaben.length }), words);
                var bar = el('div', 'bar', null, words);
                el('div', '', null, bar).style.width = Math.round(100 * solved / (lesson.aufgaben.length || 1)) + '%';
            }
            var keys = el('div', 'lesson-keys', null, head);
            var next = lesson.aufgaben.filter(function (task) { return !progress[task.id]; })[0];
            var go = button(keys, 'key primary', t(solved && next ? 'resume' : 'start'), function () {
                start(lesson.id, solved && next ? next.id : null);
            });
            go.disabled = locked;
            button(keys, 'key', t('tasks'), function () {
                openLesson = openLesson === lesson.id ? null : lesson.id;
                render();
            }).setAttribute('aria-expanded', String(openLesson === lesson.id));
            if (openLesson === lesson.id) {
                var list = el('div', 'task-list', null, card);
                lesson.aufgaben.forEach(function (task, index) {
                    var key = button(list, 'task' + (progress[task.id] ? ' solved' : ''), '', function () { start(lesson.id, task.id); });
                    key.disabled = locked;
                    el('b', '', (progress[task.id] ? '✓ ' : '') + (index + 1), key);
                    el('span', '', task.titel, key);
                    if (task.am_brett) { el('small', '', t('on_board'), key); }
                });
            }
        });
    }

    function start(lesson, task) {
        var body = { lektion: lesson };
        if (task) { body.aufgabe = task; }
        if (chosen === 'gast') { body.altersstufe = guestAge; } else { body.spieler = chosen; }
        act('start', body).then(function (ok) {
            if (ok) { browsing = false; render(); }
        });
    }

    /* -- the board ------------------------------------------------------------ */

    /** The pieces of the first field of a FEN as square -> letter. */
    function read(fen) {
        var pieces = {};
        String(fen || '').split(' ')[0].split('/').forEach(function (row, fromTop) {
            var file = 0;
            row.split('').forEach(function (letter) {
                if (/[1-8]/.test(letter)) { file += Number(letter); return; }
                if (/^[prnbqk]$/i.test(letter) && file < 8 && fromTop < 8) { pieces[FILES.charAt(file) + (8 - fromTop)] = letter; }
                file += 1;
            });
        });
        return pieces;
    }

    function pieceName(letter) {
        return (letter === letter.toUpperCase() ? 'w' : 'b') + letter.toUpperCase();
    }

    function pieceImage(letter) {
        var image = document.createElement('img');
        image.src = '/static/css/chessground/images/pieces/' + pieceSet + '/' + pieceName(letter) + '.svg';
        image.alt = letter;
        image.draggable = false;
        return image;
    }

    /** What is marked on the squares, by kind: the classes are sm-<kind>. */
    function marksOf() {
        var marks = {};
        function mark(square, kind) {
            if (!square) { return; }
            (marks[square] = marks[square] || {})[kind] = true;
        }
        function move(uci, kind) {
            if (uci) { mark(uci.slice(0, 2), kind); mark(uci.slice(2, 4), kind); }
        }
        var task = status.aufgabe;
        move(task.letzter_zug, 'last');
        if (status.zaehler.zuege.length) { move(status.zaehler.zuege[status.zaehler.zuege.length - 1], 'last'); }
        move(task.zug, 'asked');
        if (task.art === 'weg' || task.art === 'sammeln') {
            var moved = status.zaehler.zuege.length ? status.zaehler.zuege[status.zaehler.zuege.length - 1].slice(2, 4) : task.figur;
            mark(moved, 'figure');
        } else if (task.art === 'felder') {
            mark(task.figur, 'figure');
        }
        mark(task.ziel, 'goal');
        (status.tipp ? status.tipp.felder : []).forEach(function (square) { mark(square, 'tip'); });
        if (status.meldung) {
            status.meldung.felder.forEach(function (square) { mark(square, 'wrong'); });
            status.meldung.ursachen.forEach(function (square) { mark(square, 'cause'); });
        }
        if (status.loesung) {
            (status.loesung.felder || []).forEach(function (square) { mark(square, 'right'); });
            (status.loesung.zuege || []).forEach(function (uci) { move(uci, 'right'); });
            (status.loesung.markiert || []).forEach(function (square) { mark(square, 'cause'); });
        }
        picked.forEach(function (square) { mark(square, 'picked'); });
        if (from) { mark(from, 'from'); }
        return marks;
    }

    function ownBoard(place) {
        var board = el('div', 'board', null, place);
        var pieces = read(status.stellung);
        var marks = marksOf();
        var can = status.kann;
        for (var row = 0; row < 8; row += 1) {
            for (var column = 0; column < 8; column += 1) {
                var name = FILES.charAt(column) + (8 - row);
                var square = button(board, 'square ' + ((column + row) % 2 ? 'dark' : 'light'), '', squareTap);
                square.dataset.square = name;
                square.setAttribute('aria-label', name + (pieces[name] ? ' ' + pieces[name] : ''));
                Object.keys(marks[name] || {}).forEach(function (kind) { square.classList.add('sm-' + kind); });
                if (pieces[name]) { square.appendChild(pieceImage(pieces[name])); }
                if (row === 7) { el('i', 'file', name.charAt(0), square); }
                if (column === 0) { el('i', 'rank', name.charAt(1), square); }
                if (can.indexOf('zug') < 0 && can.indexOf('felder') < 0) { square.tabIndex = -1; }
            }
        }
    }

    function squareTap(event) {
        var name = event.currentTarget.dataset.square;
        var can = status.kann;
        if (can.indexOf('felder') >= 0) {
            var index = picked.indexOf(name);
            if (index >= 0) { picked.splice(index, 1); } else { picked.push(name); }
            render();
            return;
        }
        if (can.indexOf('zug') < 0) { return; }
        var pieces = read(status.stellung);
        var white = status.am_zug === 'w';
        var letter = pieces[name];
        var mine = letter && (letter === letter.toUpperCase()) === white;
        if (from === name) { from = null; }
        else if (!from) { from = letter ? name : null; }
        else if (mine) { from = name; }
        else {
            var move = from + name;
            from = null;
            act('zug', { zug: move });
        }
        render();
    }

    /** The board of the lesson: the board view while pieces have to be set up, else the board of the task. */
    function boardArea(place) {
        var ansicht = status.ansicht;
        var hints = status.aufgabe.ort === 'brett' && ansicht && (ansicht.marks || []).length;
        if (hints) {
            showView(place, ansicht);
        } else {
            view = viewPlace = null;
            ownBoard(place);
        }
    }

    function showView(place, ansicht) {
        if (!viewPlace) {
            viewPlace = el('div', 'board view', null, null);
            view = window.PicoBoardView.create(viewPlace, { pieceSet: pieceSet, onSay: function (words) {
                var line = document.getElementById('view-words');
                if (line) { line.textContent = words; }
            } });
        }
        place.appendChild(viewPlace);
        view.show(ansicht);
    }

    /* -- a task ---------------------------------------------------------------- */

    function renderTask() {
        var key = status.lektion.id + ' ' + status.aufgabe.id;
        if (key !== taskKey) { taskKey = key; picked = []; from = null; }
        if (status.kann.indexOf('zug') < 0) { from = null; }
        var screen = el('div', 'task-screen', null, page);
        var boardPlace = el('div', 'board-place', null, screen);
        var panel = el('div', 'panel', null, screen);
        if (status.zustand === 'fertig') {
            ownBoard(boardPlace);
            return renderSummary(panel);
        }
        boardArea(boardPlace);
        var head = el('div', 'task-head', null, panel);
        el('span', '', t('task_of', { n: status.lektion.stelle, all: status.lektion.anzahl }), head);
        var dots = el('div', 'dots', null, head);
        status.lektion.aufgaben.forEach(function (task, index) {
            var dot = button(dots, 'dot' + (task.ergebnis ? ' ' + task.ergebnis : '') + (task.id === status.aufgabe.id ? ' now' : ''), '', function () {
                act('aufgabe', { id: task.id });
            });
            dot.setAttribute('aria-label', String(index + 1) + ' ' + task.titel);
        });
        var body = el('div', 'task-body', null, panel);
        el('h2', '', status.aufgabe.titel, body);
        el('p', 'task-text', status.aufgabe.text, body);
        var counter = counterText();
        if (counter) { el('p', 'counter', counter, body); }
        if (status.anweisung) { el('p', 'order', status.anweisung, body); }
        if (status.aufbau) { el('p', 'counter', t('hands', { n: status.aufbau.handgriffe }), body); }
        if (status.zwischen) { el('p', 'order', status.zwischen, body); }
        if (status.aufgabe.ort === 'brett' && !status.brett.verbunden) { el('p', 'error', t('no_board'), body); }
        el('p', 'words', '', body).id = 'view-words';
        if (status.tipp) { el('p', 'tip', status.tipp.text, body); }
        if (status.meldung) { el('p', 'message ' + status.meldung.art, status.meldung.text, body); }
        if (status.loesung && status.loesung.text) { el('p', 'tip', status.loesung.text, body); }
        if (status.loesung && (status.loesung.zuege || []).length > 1) {
            el('p', 'order', t('solution_moves', { list: status.loesung.zuege.map(function (uci, index) {
                return (index + 1) + '. ' + uci.slice(0, 2) + '\u2013' + uci.slice(2, 4);
            }).join(', ') }), body);
        }
        if (status.loesung && status.loesung.grund) { el('p', 'soft', status.loesung.grund, body); }
        if (status.erklaerung) { el('p', 'soft', status.erklaerung, body); }
        if (status.nicht_gespeichert) { el('p', 'error', status.nicht_gespeichert, body); }
        if (status.frage) { renderQuestion(body); }
        renderKeys(el('div', 'keys', null, panel));
    }

    function counterText() {
        var z = status.zaehler;
        var out = [];
        if (z.gesucht) { out.push(t('found', { n: z.gefunden.length, all: z.gesucht })); }
        if (z.geschlagen !== null && z.gegner !== null) { out.push(t('collected', { n: z.geschlagen, all: z.gegner })); }
        if ((status.aufgabe.art === 'weg' || status.aufgabe.art === 'sammeln') && z.gezogen) { out.push(t('moves', { n: z.gezogen })); }
        if (z.fehler) { out.push(t('mistakes', { n: z.fehler })); }
        return out.join(' · ');
    }

    function renderQuestion(parent) {
        var box = el('div', 'question', null, parent);
        el('p', '', status.frage.text, box);
        var row = el('div', 'row', null, box);
        if (status.frage.art === 'gedreht') {
            button(row, 'key primary', t('yes'), function () { act('gedreht', { wert: true }); });
            button(row, 'key', t('no'), function () { act('gedreht', { wert: false }); });
        } else {
            var white = status.am_zug === 'w';
            ['q', 'r', 'b', 'n'].forEach(function (piece) {
                var key = button(row, 'key promotion', '', function () {
                    act('zug', { zug: status.frage.von + status.frage.nach + piece });
                });
                key.appendChild(pieceImage(white ? piece.toUpperCase() : piece));
                key.setAttribute('aria-label', piece);
            });
        }
    }

    function renderKeys(keys) {
        var can = status.kann;
        if (can.indexOf('antwort') >= 0) {
            var answers = el('div', 'row answers', null, keys);
            button(answers, 'key primary', t('yes'), function () { act('antwort', { wert: true }); });
            button(answers, 'key primary', t('no'), function () { act('antwort', { wert: false }); });
        }
        if (can.indexOf('felder') >= 0) {
            var submit = button(keys, 'key primary wide', t('squares_done', { n: picked.length }), function () {
                act('felder', { felder: picked.slice() });
            });
            submit.disabled = !picked.length;
        }
        var row = el('div', 'row main-keys', null, keys);
        if (can.indexOf('tipp') >= 0) {
            button(row, 'key', t(status.tippstufe ? 'more_hint' : 'hint'), function () { act('tipp'); });
        }
        if (can.indexOf('loesung') >= 0) {
            button(row, 'key', t('solution'), function () {
                question(t('solution_title'), t('solution_text'), [
                    { label: t('cancel') },
                    { label: t('show'), kind: 'primary', action: function () { act('loesung'); } }
                ]);
            });
        }
        if (can.indexOf('am_display') >= 0) { button(row, 'key', t('on_display'), function () { act('am_display'); }); }
        if (status.ergebnis || status.zaehler.gezogen || status.zaehler.fehler) {
            button(row, 'key', t('again'), function () { picked = []; from = null; act('nochmal'); });
        }
        if (can.indexOf('weiter') >= 0) {
            var last = status.lektion.stelle === status.lektion.anzahl;
            button(row, 'key primary next', t(last ? 'finish' : 'next') + ' ›', function () { act('weiter'); });
        }
    }

    function renderSummary(panel) {
        var solved = status.lektion.aufgaben.filter(function (task) { return task.ergebnis === 'richtig' || task.ergebnis === 'umweg'; }).length;
        var body = el('div', 'task-body summary', null, panel);
        el('h2', '', t(solved ? 'lesson_done' : 'lesson_over'), body);
        if (solved) { el('p', 'task-text', status.anweisung, body); }
        el('p', 'counter', t('lesson_result', { n: solved, all: status.lektion.anzahl }), body);
        var keys = el('div', 'keys', null, panel);
        var row = el('div', 'row main-keys', null, keys);
        button(row, 'key', t('again_lesson'), function () { act('aufgabe', { id: status.lektion.aufgaben[0].id }); });
        button(row, 'key primary', t('other_lesson'), function () { browsing = true; loadProgress(); render(); });
    }

    /* -- the end ---------------------------------------------------------------- */

    function askToEnd() {
        if (status.stufe === 'rueckbau') { return leave('sofort'); }
        var ways = status.rueckweg || {};
        if (ways.partie === null || ways.partie === undefined || ways.partie === 0) { return leave('partie'); }
        var choices = [{ label: t('practise') }, {
            label: t('restore_game', { n: ways.partie }), kind: 'primary', action: function () { leave('partie'); }
        }];
        if (ways.neu !== null && ways.neu !== undefined) {
            choices.push({ label: ways.neu ? t('restore_new', { n: ways.neu }) : t('restore_new_zero'), action: function () { leave('neu'); } });
        }
        choices.push({ label: t('restore_now'), action: function () { leave('sofort'); } });
        question(t('leave'), '', choices);
    }

    function leave(goal) {
        act('beenden', { ziel: goal });
    }

    function renderRestore() {
        var screen = el('div', 'task-screen', null, page);
        var boardPlace = el('div', 'board-place', null, screen);
        var panel = el('div', 'panel', null, screen);
        if (status.ansicht) { showView(boardPlace, status.ansicht); }
        var body = el('div', 'task-body', null, panel);
        el('h2', '', t('restore_title'), body);
        el('p', 'task-text', status.rueckbau.text, body);
        if (status.rueckbau.handgriffe !== null) { el('p', 'counter', t('hands', { n: status.rueckbau.handgriffe }), body); }
        el('p', 'words', '', body).id = 'view-words';
        var keys = el('div', 'keys', null, panel);
        var row = el('div', 'row main-keys', null, keys);
        button(row, 'key', t('lessons'), function () { browsing = true; loadProgress(); render(); });
        button(row, 'key', t('restore_now'), function () { leave('sofort'); });
    }

    /* -- drawing the page -------------------------------------------------------- */

    function render() {
        var scrolled = page.scrollTop, windowY = window.scrollY;
        var parts = ['.home > .players', '.home > .lessons', '.task-body'];  // what scrolls by itself
        var places = parts.map(function (selector) { var node = page.querySelector(selector); return node ? node.scrollTop : 0; });
        renderStrip();
        var focused = document.activeElement && document.activeElement.dataset ? document.activeElement.dataset.square : null;
        empty(page);
        if (!online) { el('p', 'blocked', t('no_link'), page); }
        if (!status) { el('p', 'soft wait', t('reading'), page); return; }
        if (status.an && !browsing && status.stufe === 'rueckbau') { renderRestore(); }
        else if (status.an && !browsing && status.stufe === 'lektion') { renderTask(); }
        else { view = viewPlace = null; renderHome(); }
        page.scrollTop = scrolled;
        window.scrollTo(0, windowY);
        parts.forEach(function (selector, index) {
            var node = page.querySelector(selector);
            if (node) { node.scrollTop = places[index]; }
        });
        showNews();
        if (focused) {
            var again = page.querySelector('[data-square="' + focused + '"]');
            if (again) { again.focus({ preventScroll: true }); }
        }
    }

    /** A new hint, message or question comes into view where the words of a task are longer than their room. */
    function showNews() {
        var news = page.querySelectorAll('.task-body .tip, .task-body .message, .task-body .question');
        var said = Array.prototype.map.call(news, function (node) { return node.textContent; });
        var fresh = Array.prototype.filter.call(news, function (node) { return told.indexOf('|' + node.textContent + '|') < 0; });
        told = '|' + said.join('|') + '|';
        if (fresh.length) { fresh[fresh.length - 1].scrollIntoView({ block: 'nearest' }); }
    }

    // players may have been added on another device meanwhile
    window.addEventListener('focus', function () { if (players && players.bereit) { loadPlayers(); } });

    render();
    loadPlayers();
    loadLessons();
    poll();
}());
