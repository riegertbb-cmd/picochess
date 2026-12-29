/*
  What a PicoChess appliance adds to every page, see appliance/web.py.
  Copyright (C) 2026 riegertbb-cmd and PicoChess contributors.
  This file is part of PicoChess and is licensed under the GNU General Public
  License, version 3 or (at your option) any later version. See LICENSE.
*/
(function () {
    'use strict';
    if (window.picochessAppliance) { return; }  // jQuery runs scripts again when it moves parts of a page
    window.picochessAppliance = true;
    var settings = JSON.parse(document.currentScript.dataset.settings || '{}');
    var LATER_KEY = 'picoUpdateLater';
    var LATER_FOR = 3 * 24 * 3600 * 1000;  // "later" means some days, or until there is something newer
    var ASK_EVERY = 30000;
    var ASK_EVERY_WITH_BAR = 4000;  // a game may begin, and then the bar has to go
    var HEALTH_KEY = 'picoHealthLater';  // with the name of the problem behind it
    var HEALTH_LATER_FOR = 24 * 3600 * 1000;

    // fork: the words are in web/words, and the language may change while the main page is open
    function german() { return (window.picoWords ? window.picoWords.lang : settings.language) === 'de'; }
    function t(de, en) { return german() ? de : window.picoWords ? window.picoWords.tr(en) : en; }

    function make(tag, className, text) {
        var element = document.createElement(tag);
        if (className) { element.className = className; }
        if (text !== undefined) { element.textContent = text; }
        return element;
    }

    var style = make('style');
    style.textContent = [
        '.pa-bar{position:fixed;left:50%;transform:translateX(-50%);top:.6rem;z-index:3000;display:flex;gap:.7rem;',
        'align-items:center;max-width:94vw;background:#24303c;color:#fff;border-radius:.6rem;padding:.6rem .9rem;',
        'box-shadow:0 .2rem 1rem #0008;font:16px/1.35 system-ui,sans-serif}',
        '.pa-bar button,.pa-ask button{font:inherit;padding:.55rem .9rem;border-radius:.45rem;border:1px solid #7f8c99;',
        'background:transparent;color:inherit;white-space:nowrap}',
        '.pa-bar button.pa-main,.pa-ask button.pa-main{background:#3692e7;border-color:#3692e7;color:#fff}',
        '.pa-home{position:fixed;right:.7rem;bottom:.7rem;z-index:2900;font:17px system-ui,sans-serif;padding:.7rem 1rem;',
        'border-radius:.6rem;border:0;background:#3692e7;color:#fff;box-shadow:0 .1rem .6rem #0007}',
        '.pa-keys{position:fixed;left:0;right:0;bottom:0;z-index:4000;background:#1b1f23;padding:.35rem;',
        'user-select:none;touch-action:manipulation}',
        '.pa-row{display:flex;justify-content:center;gap:.3rem;margin:.15rem 0}',
        '.pa-row button{flex:1 1 0;max-width:7rem;min-width:0;height:3rem;font:20px system-ui,sans-serif;border:0;',
        'border-radius:.4rem;background:#3a4149;color:#fff;padding:0}',
        '.pa-row button:active,.pa-row button.pa-on{background:#3692e7}',
        '.pa-row button.pa-wide{flex-grow:1.7;max-width:11rem;font-size:16px;background:#2a3037}',
        '.pa-row button.pa-space{flex-grow:6;max-width:none}',
        '.pa-ask{position:fixed;inset:0;z-index:3500;background:#000a;display:flex;align-items:flex-start;',
        'justify-content:center;padding-top:8vh;font:18px system-ui,sans-serif}',
        '.pa-ask form{background:#24303c;color:#fff;border-radius:.7rem;padding:1.1rem;width:min(30rem,92vw)}',
        '.pa-ask input{width:100%;box-sizing:border-box;font:inherit;padding:.6rem;margin:.7rem 0;border-radius:.4rem;',
        'border:1px solid #7f8c99;background:#fff;color:#111}',
        '.pa-ask div{display:flex;gap:.6rem;justify-content:flex-end}'
    ].join('');
    if (settings.look === 'ivory') {  // the colours of ivory-base.css
        style.textContent += [
            '.pa-bar,.pa-ask form{background:#151412;color:#ece5d3;border:2px solid #ece5d3;border-radius:0;box-shadow:none}',
            '.pa-bar{top:0;flex-wrap:wrap;justify-content:flex-end;padding:.4rem .4rem .4rem 1rem;font-size:18px;width:max-content}',
            '.pa-bar span{flex:1 1 14rem;max-width:26rem}@media(max-width:720px){.pa-bar span{flex:1 0 100%}}',
            '.pa-bar,.pa-ask,.pa-home,.pa-row button{font-family:"Atkinson Hyperlegible Next",system-ui,sans-serif}',
            '.pa-bar button,.pa-ask button{min-height:60px;border:0;border-radius:0;background:#4a463f;font-weight:600}',
            '.pa-bar button.pa-main,.pa-ask button.pa-main{background:#1f4fc0;color:#fff}',
            '.pa-ask{background:rgba(21,20,18,.8)}',
            '.pa-ask input{min-height:52px;border:0;border-radius:0;background:#fffaeb}',
            '.pa-home{right:0;bottom:0;min-height:60px;border-radius:0;background:#1f4fc0;box-shadow:none;font-weight:600}',
            '.pa-keys{background:#151412}',
            '.pa-row button{height:3.6rem;border-radius:0;background:#ece5d3;color:#151412;font-weight:600}',
            '.pa-row button.pa-wide{background:#2b2926;color:#ece5d3}',
            '.pa-row button:active,.pa-row button.pa-on{background:#1f4fc0;color:#fff}'
        ].join('');
    }
    document.head.appendChild(style);

    /* -- a word about updates, or that something is wrong with the computer (health.py), never while somebody plays -- */

    var bar = null;

    function hideBar() {
        if (bar) { bar.remove(); bar = null; }
    }

    function putOff(notice, key, duration) {
        try {
            var later = JSON.parse(localStorage.getItem(key) || '{}');
            return later.notice === notice && Date.now() - later.time < duration;
        } catch (error) {
            return false;
        }
    }

    function describe(status) {
        var parts = [];
        if (status.available && status.available.sha !== status.refused) {
            parts.push('PicoChess');
        }
        if (status.system) {
            parts.push(t('Betriebssystem', 'operating system') + ' (' + status.system.count + ' ' +
                (status.system.count === 1 ? t('Paket', 'package') : t('Pakete', 'packages')) +
                (status.system.security ? ', ' + status.system.security + ' ' + t('davon für die Sicherheit', 'for security') : '') + ')');
        }
        return t('Update verfügbar: ', 'Update available: ') + parts.join(t(' und ', ' and '));
    }

    function healthWords(name) {
        var HEALTH = {
            power: t('Das Netzteil liefert zu wenig Spannung.', 'The power supply gives too little voltage.'),
            heat: t('Der Schachcomputer ist zu heiß geworden und rechnet langsamer.', 'The chess computer got too hot and works more slowly.'),
            disk: t('Die Speicherkarte ist fast voll.', 'The card is almost full.')
        };
        return HEALTH[name];
    }

    function showBar(notice, text, address, key) {
        if (bar && bar.dataset.notice === notice) { return; }
        hideBar();
        bar = make('div', 'pa-bar');
        bar.dataset.notice = notice;
        bar.setAttribute('role', 'status');
        bar.appendChild(make('span', '', text));
        var look = make('button', 'pa-main', t('Ansehen', 'Show'));
        look.addEventListener('click', function () { location.href = address; });
        var later = make('button', '', t('Später', 'Later'));
        later.addEventListener('click', function () {
            localStorage.setItem(key, JSON.stringify({ notice: notice, time: Date.now() }));
            hideBar();
            askForUpdates();  // there may be something else to tell
        });
        bar.append(look, later);
        document.body.appendChild(bar);
    }

    function askForUpdates() {
        fetch('/update/status').then(function (answer) { return answer.json(); }).then(function (status) {
            var problem = location.pathname === '/network' ? '' : (status.health || []).filter(function (name) {
                return healthWords(name) && !putOff(name, HEALTH_KEY + name, HEALTH_LATER_FOR);
            })[0];
            if (problem) {
                showBar(problem, healthWords(problem), '/network', HEALTH_KEY + problem);
            } else if (status.notice && !putOff(status.notice, LATER_KEY, LATER_FOR)) {
                showBar(status.notice, describe(status), '/update', LATER_KEY);
            } else {
                hideBar();
            }
        }).catch(function () { hideBar(); });
    }

    if (location.pathname !== '/update') {
        askForUpdates();
        setInterval(askForUpdates, ASK_EVERY);
        setInterval(function () { if (bar) { askForUpdates(); } }, ASK_EVERY_WITH_BAR);
        document.addEventListener('picopagewords', function () { hideBar(); askForUpdates(); });
    }

    if (!settings.kiosk) { return; }

    /* As long as the display shows a page of PicoChess, PicoChess knows. When it does not hear from here any more
       (a crash, a page that is blocked), the kiosk opens the board again, see Kiosk.look() in kiosk.py. */

    function sayHere() { fetch('/update/status?kiosk=1').catch(function () {}); }
    sayHere();
    setInterval(sayHere, 20000);

    /* -- the display has no browser buttons, no second window and no files -- */

    if (location.pathname !== '/') {
        var home = make('button', 'pa-home', t('♟ Zum Brett', '♟ To the board'));
        home.addEventListener('click', function () { location.href = '/'; });
        document.body.appendChild(home);
    }

    function tell(text) {
        var note = make('div', 'pa-bar', text);
        document.body.appendChild(note);
        setTimeout(function () { note.remove(); }, 3500);
    }

    document.addEventListener('contextmenu', function (event) { event.preventDefault(); });

    document.addEventListener('click', function (event) {
        if (event.target.type === 'file') {
            event.preventDefault();
            tell(t('Das geht nur am Handy oder PC.', 'This works on a phone or computer only.'));
            return;
        }
        var link = event.target.closest && event.target.closest('a[href]');
        if (!link) { return; }
        var inside = link.origin === location.origin && !/\.pdf$/i.test(link.pathname) && !link.hasAttribute('download');
        if (!inside && link.protocol !== 'javascript:') {
            event.preventDefault();
            event.stopPropagation();
            tell(t('Das geht nur am Handy oder PC.', 'This works on a phone or computer only.'));
        } else if (link.target === '_blank') {
            event.preventDefault();
            location.href = link.href;
        }
    }, true);

    window.open = function (url) {
        if (url && new URL(url, location.href).origin === location.origin) { location.href = url; }
        return null;
    };

    /* -- keyboard on the display -- */

    // fork: the letters of each language of PicoChess, with the accented ones it needs most
    var LETTERS = {
        en: ['qwertyuiop', 'asdfghjkl', 'zxcvbnm'],
        de: ['qwertzuiopü', 'asdfghjklöä', 'yxcvbnmß'],
        nl: ['qwertyuiopë', 'asdfghjklï', 'zxcvbnmé'],
        fr: ['azertyuiopéîï', 'qsdfghjklmèôë', 'wxcvbnàçêùâû'],
        es: ['qwertyuiopá', 'asdfghjklñé', 'zxcvbnmíóú'],
        it: ['qwertyuiopè', 'asdfghjklàò', 'zxcvbnméìù']
    };
    function letters() {
        return LETTERS[window.picoWords ? window.picoWords.lang : settings.language] || LETTERS.en;
    }
    var LAYERS = {
        digits: ['1234567890', '-/:;()&@"\'', '.,?!+=#%'],
        signs: ['[]{}^*~|\\<>', '€$£§°`´_', '.,?!+=#%']
    };
    var keys = null;
    var field = null;
    var layer = 'letters';

    function typable(element) {
        return element instanceof HTMLElement && element.matches(
            'input:not([type]),input[type=text],input[type=password],input[type=number],input[type=search],' +
            'input[type=email],input[type=url],textarea'
        ) && !element.readOnly && !element.disabled && element.inputMode !== 'none';
    }

    function key(row, label, action, className) {
        var button = make('button', className || '', label);
        button.type = 'button';
        button.tabIndex = -1;
        button.pressed = action;
        row.appendChild(button);
    }

    function press(event) {
        event.preventDefault();  // no click follows, and the field keeps the focus
        var button = event.target.closest('button');
        if (button) { button.pressed(); }
    }

    function type(text) {
        document.execCommand('insertText', false, text);
        if (layer === 'capitals') { layer = 'letters'; drawKeys(); }
    }

    function enter() {
        var target = field;
        if (target instanceof HTMLTextAreaElement) { type('\n'); return; }
        target.blur();
        if (target.form) { target.form.requestSubmit(); }
    }

    function drawKeys() {
        keys.textContent = '';
        var rows = LAYERS[layer] || letters();
        if (layer === 'capitals') { rows = rows.map(function (row) { return row.replace(/ß/g, '').toUpperCase(); }); }
        rows.forEach(function (signs, index) {
            var row = make('div', 'pa-row');
            if (index === 2) {
                if (layer === 'letters' || layer === 'capitals') {
                    key(row, '⇧', function () {
                        layer = layer === 'capitals' ? 'letters' : 'capitals';
                        drawKeys();
                    }, layer === 'capitals' ? 'pa-wide pa-on' : 'pa-wide');
                } else {
                    key(row, layer === 'digits' ? '[ ] €' : '123', function () {
                        layer = layer === 'digits' ? 'signs' : 'digits';
                        drawKeys();
                    }, 'pa-wide');
                }
            }
            Array.from(signs).forEach(function (letter) { key(row, letter, function () { type(letter); }); });
            if (index === 2) {
                key(row, '⌫', function () { document.execCommand('delete'); }, 'pa-wide');
            }
            keys.appendChild(row);
        });
        var last = make('div', 'pa-row');
        var plain = layer === 'letters' || layer === 'capitals';
        key(last, plain ? '123' : 'ABC', function () { layer = plain ? 'digits' : 'letters'; drawKeys(); }, 'pa-wide');
        key(last, ' ', function () { type(' '); }, 'pa-space');
        key(last, '▾', function () { field.blur(); }, 'pa-wide');
        key(last, '⏎', enter, 'pa-wide');
        keys.appendChild(last);
    }

    document.addEventListener('focusin', function (event) {
        if (!typable(event.target)) { return; }
        field = event.target;
        layer = field.type === 'number' ? 'digits' : 'letters';
        if (!keys) {
            keys = make('div', 'pa-keys');
            keys.addEventListener('touchstart', press, { passive: false });
            keys.addEventListener('mousedown', press);
            document.body.appendChild(keys);
        }
        drawKeys();
        document.body.style.paddingBottom = keys.offsetHeight + 'px';
        document.documentElement.style.setProperty('--pa-keys', keys.offsetHeight + 'px');  // for what is fixed to the screen
        field.scrollIntoView({ block: 'center' });
    });

    document.addEventListener('focusout', function () {
        setTimeout(function () {
            if (keys && !typable(document.activeElement)) {
                keys.remove();
                keys = null;
                document.body.style.paddingBottom = '';
                document.documentElement.style.removeProperty('--pa-keys');
            }
        }, 0);
    });

    /* The dialog of window.prompt() is not part of the page, so the keyboard cannot reach it. Ask in the page
       instead: the first call returns null, as if cancelled. After the answer the same element is clicked once
       more, and that call returns the answer. */

    var answer = null;

    window.prompt = function (question, preset) {
        if (answer !== null) {
            var given = answer;
            answer = null;
            return given;
        }
        var clicked = window.event && window.event.target;
        var cover = make('div', 'pa-ask');
        var form = make('form');
        var input = make('input');
        var buttons = make('div');
        var cancel = make('button', '', t('Abbrechen', 'Cancel'));
        input.value = preset || '';
        input.autocomplete = 'off';
        cancel.type = 'button';
        cancel.addEventListener('click', function () { cover.remove(); });
        buttons.append(cancel, make('button', 'pa-main', 'OK'));
        form.append(make('label', '', question), input, buttons);
        form.addEventListener('submit', function (event) {
            event.preventDefault();
            cover.remove();
            if (clicked && clicked.isConnected) {
                answer = input.value;
                clicked.click();
                answer = null;
            }
        });
        cover.appendChild(form);
        document.body.appendChild(cover);
        setTimeout(function () { input.focus(); input.select(); }, 0);
        return null;
    };
})();
