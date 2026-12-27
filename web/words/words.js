// Copyright (C) 2026 riegertbb-cmd and PicoChess contributors
//
// This program is free software: you can redistribute it and/or modify
// it under the terms of the GNU General Public License as published by
// the Free Software Foundation, either version 3 of the License, or
// (at your option) any later version.
//
// This program is distributed in the hope that it will be useful,
// but WITHOUT ANY WARRANTY; without even the implied warranty of
// MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE. See the
// GNU General Public License for more details.
//
// You should have received a copy of the GNU General Public License
// along with this program. If not, see <http://www.gnu.org/licenses/>.

// The words of a sub page in the language of PicoChess, see web/words/__init__.py.
// window.picoWords.tr(english) gives one sentence, dict(english words) a whole set.
// A script tag with data-dom also translates what stands on a page that was written in English only.
(function () {
    'use strict';
    var data = null /* the words */;
    var PLACEHOLDER = /\{[^{}]*\}/g;
    var has = Object.prototype.hasOwnProperty;
    var patterns = data.patterns.map(function (pair) {
        var parts = pair[0].split(PLACEHOLDER).map(function (part) {
            return part.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');
        });
        return { pattern: new RegExp('^' + parts.join('([\\s\\S]*?)') + '$'), names: pair[0].match(PLACEHOLDER), words: pair[1] };
    });

    function exact(text) { return has.call(data.exact, text) ? data.exact[text] : null; }

    function find(text) {
        var found = exact(text);
        if (found !== null) { return found; }
        for (var i = 0; i < patterns.length; i++) {
            var match = patterns[i].pattern.exec(text);
            if (match) {
                var filled = {};
                patterns[i].names.forEach(function (name, at) {
                    var value = match[at + 1];
                    filled[name] = exact(value) === null ? value : exact(value);
                });
                return patterns[i].words.replace(PLACEHOLDER, function (name) { return has.call(filled, name) ? filled[name] : name; });
            }
        }
        return null;
    }

    function tr(text) {
        var found = find(String(text));
        return found === null ? text : found;
    }

    function dict(words) {
        if (typeof words === 'string') { return tr(words); }
        if (Array.isArray(words)) { return words.map(dict); }
        if (!words || typeof words !== 'object') { return words; }
        var result = {};
        Object.keys(words).forEach(function (key) { result[key] = dict(words[key]); });
        return result;
    }

    window.picoWords = { lang: data.lang, tr: tr, dict: dict };

    var script = document.currentScript;
    if (data.lang === 'en' || !script || !script.hasAttribute('data-dom')) { return; }

    // what this script has written itself, so that it is not translated a second time
    var written = new WeakMap();

    function words(text) {
        var trimmed = text.replace(/\s+/g, ' ').trim();
        var found = trimmed ? find(trimmed) : null;
        return found === null ? null : text.match(/^\s*/)[0] + found + text.match(/\s*$/)[0];
    }

    function translate(node) {
        if (node.nodeType === 3) {
            if (written.get(node) === node.nodeValue) { return; }
            var found = words(node.nodeValue);
            if (found !== null && found !== node.nodeValue) {
                written.set(node, found);
                node.nodeValue = found;
            }
            return;
        }
        if (node.nodeType !== 1 || /^(SCRIPT|STYLE|TEXTAREA|CODE|PRE)$/.test(node.tagName)) { return; }
        var button = node.tagName === 'INPUT' && /^(submit|button)$/.test(node.type);
        ['title', 'placeholder', 'aria-label', 'alt', button ? 'value' : 'alt'].forEach(function (name) {
            var value = node.getAttribute(name);
            var found = value ? find(value) : null;
            if (found !== null && found !== value) { node.setAttribute(name, found); }
        });
        Array.prototype.forEach.call(node.childNodes, translate);
    }

    function start() {
        document.documentElement.lang = data.lang;
        document.title = words(document.title) || document.title;
        translate(document.body);
        new MutationObserver(function (records) {
            records.forEach(function (record) {
                if (record.type === 'characterData') { translate(record.target); }
                Array.prototype.forEach.call(record.addedNodes, translate);
            });
        }).observe(document.body, { childList: true, characterData: true, subtree: true });
    }

    if (document.readyState === 'loading') { document.addEventListener('DOMContentLoaded', start); } else { start(); }
}());
