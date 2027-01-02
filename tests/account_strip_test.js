// Runs account-strip.js with a page that is only made up here.
// Called by tests/test_account_strip.py: node account_strip_test.js <account-strip.js> <login.js>
// Copyright (C) 2026 riegertbb-cmd and PicoChess contributors.
// This file is part of PicoChess and is licensed under the GNU General Public
// License, version 3 or (at your option) any later version. See LICENSE.
'use strict';
const assert = require('assert');
const fs = require('fs');

const source = fs.readFileSync(process.argv[2], 'utf8');
const login = fs.readFileSync(process.argv[3], 'utf8');

class Element {
    constructor(tag) { Object.assign(this, { tag, childNodes: [], dataset: {}, style: {}, listeners: {}, attributes: {}, id: '', className: '', own: '' }); }
    set textContent(text) { this.childNodes = []; this.own = text; }
    get textContent() { return this.own + this.childNodes.map((one) => one.textContent).join(' '); }
    get nextSibling() { const all = this.parentNode.childNodes; return all[all.indexOf(this) + 1] || null; }
    appendChild(child) { child.parentNode = this; this.childNodes.push(child); return child; }
    insertBefore(child, before) {
        const at = this.childNodes.indexOf(before);
        child.parentNode = this;
        this.childNodes.splice(at < 0 ? this.childNodes.length : at, 0, child);
    }
    remove() { this.parentNode.childNodes.splice(this.parentNode.childNodes.indexOf(this), 1); }
    setAttribute(name, value) { this.attributes[name] = value; }
    addEventListener(name, then) { this.listeners[name] = then; }
    click() { this.listeners.click({ stopPropagation() {} }); }
    focus() {}
    contains(one) { return one === this || this.childNodes.some((child) => child.contains(one)); }
    getBoundingClientRect() { return { left: 0, bottom: 0 }; }
    all() { return this.childNodes.reduce((found, child) => found.concat(child, child.all()), []); }
    querySelector() { return this.all().find((one) => one.tag === 'button') || null; }
}

const settled = () => new Promise((then) => setTimeout(then, 5));

function open(status, kept) {
    const page = { sent: [], store: new Map(), said: [], games: [], events: [], menu: true, waiting: '', refuse: new Set() };
    if (kept) { page.store.set('pico-choice', JSON.stringify(kept)); }
    const body = new Element('body');
    const panel = body.appendChild(new Element('div'));
    const head = panel.appendChild(new Element('div'));
    panel.appendChild(new Element('div'));
    const overlay = { classList: { contains: () => page.menu }, querySelector: () => head };
    const listeners = {};
    page.status = status;
    page.info = {};
    page.document = {
        body, createElement: (tag) => new Element(tag),
        getElementById: (id) => id === 'pico-menu-overlay' ? overlay : body.all().find((one) => one.id === id) || null,
        addEventListener: (name, then) => { listeners[name] = then; }, removeEventListener: (name) => { delete listeners[name]; },
        dispatchEvent: (event) => {
            page.events.push(event.type);
            if (listeners[event.type]) { listeners[event.type](event); }
            return !event.defaultPrevented;
        },
        currentScript: { dataset: { language: 'de' } }
    };
    const window = page.window = {
        _picoSystemInfo: page.info, innerWidth: 1000, innerHeight: 600,
        location: { pathname: '/', search: '', href: 'http://pico/', origin: 'http://pico' },
        sessionStorage: {
            setItem: (key, value) => page.store.set(key, value), getItem: (key) => page.store.get(key) || null,
            removeItem: (key) => page.store.delete(key)
        },
        picoOverlay: { waitingFor: () => page.waiting },
        PicoControl: { watches: () => Boolean(page.watches), setsVoice: () => Boolean(page.plays) },
        PicoGame: { say: (text) => page.said.push(text), newGame: (side) => page.games.push(side), engineChosen: () => page.said.push('engine') },
        fetch: (address, options) => {
            if (address === '/login/status') {
                return Promise.resolve({ ok: Boolean(page.status), status: 200, headers: new Map(), json: () => Promise.resolve(page.status) });
            }
            page.sent.push(address + ' ' + options.body);
            const no = page.refuse.has(address);
            return Promise.resolve({ ok: !no, status: no ? 401 : 200, headers: new Map(no ? [['X-PicoChess-Login', 'user']] : []) });
        }
    };
    class Request { open() {} }
    const names = ['window', 'document', 'fetch', 'CustomEvent', 'XMLHttpRequest'];
    const event = class { constructor(type, more) { Object.assign(this, more, { type, defaultPrevented: false }); } preventDefault() { this.defaultPrevented = true; } };
    new Function(...names, login)(window, page.document, null, event, Request);
    new Function(...names, source)(window, page.document, window.fetch, event, Request);
    page.strip = () => page.document.getElementById('pico-account');
    page.field = () => page.document.getElementById('pa-field');
    page.bar = () => body.all().find((one) => one.attributes.role === 'alertdialog');
    page.keys = (where) => where.all().filter((one) => one.tag === 'button').map((one) => one.textContent);
    page.press = (where, word) => where.all().find((one) => one.tag === 'button' && one.textContent === word).click();
    return page;
}
const NOBODY = { signed_in: false, admin: false, name: '', here: false };
const ADMIN = { signed_in: true, admin: true, name: 'Ada <b>', here: false };

const tests = {
    async 'the strip says who has signed in before anything is chosen'() {
        const cases = [
            [NOBODY, false, 'account.sign_in_first', ['account.sign_in']],
            [ADMIN, false, 'Ada <b>', ['account.sign_out']],
            [{ signed_in: true, admin: false, name: 'Bo', here: false }, false, 'account.not_admin', ['account.sign_out']],
            [{ signed_in: true, admin: true, name: '', here: true }, true], [null, true]
        ];
        for (const [status, hidden, words, keys] of cases) {
            const page = open(status);
            page.window.PicoAccount.opened();
            await settled();
            assert.strictEqual(page.strip().hidden, hidden, JSON.stringify(status));
            if (!hidden) {
                assert(page.strip().textContent.includes(words), page.strip().textContent);
                assert.deepStrictEqual(page.keys(page.strip()), keys);
            }
        }
    },

    async 'who plays reads that the voice can be set, as long as the game runs'() {
        for (const [status, words, before] of [[NOBODY, 'account.voice_guest', 'account.sign_in_first'],
            [{ signed_in: true, admin: false, name: 'Bo', here: false }, 'account.voice_user', 'account.not_admin']]) {
            const page = open(status);
            page.window.PicoAccount.opened();
            await settled();
            assert(page.strip().textContent.includes(before));
            page.plays = true;
            page.document.dispatchEvent({ type: 'picoinfo' });
            assert(page.strip().textContent.includes(words), page.strip().textContent);
            const key = page.strip().all().find((one) => one.tag === 'button');
            page.document.dispatchEvent({ type: 'picoinfo' });
            assert(page.strip().contains(key));  // it does not vanish below the finger
            page.plays = false;
            page.document.dispatchEvent({ type: 'picoinfo' });
            assert(page.strip().textContent.includes(before));
        }
        const admin = open(ADMIN);
        admin.plays = true;
        admin.window.PicoAccount.opened();
        await settled();
        assert(!admin.strip().textContent.includes('voice'));
    },

    async 'a refused voice says who may set it, unless something else was refused as well'() {
        const page = open(NOBODY);
        page.window.PicoAccount.opened();
        await settled();
        page.window.PicoAccount.refuse('', 'user');  // login.js comes first and does not know what it was
        page.window.PicoAccount.refuse('action=voice_volume&val=3', 'user');
        assert(page.strip().textContent.includes('account.refused_voice account.later'));
        page.plays = true;
        page.document.dispatchEvent({ type: 'picoinfo' });
        assert(page.strip().textContent.includes('account.refused_voice'));
        page.window.PicoAccount.refuse('action=new_time&time=5', 'user');
        assert(page.strip().textContent.includes('account.refused_user'));
        page.press(page.strip(), 'play.cancel');
        page.window.PicoAccount.refuse('action=set_voice&type=comp&speaker=mute', 'admin');
        assert(page.strip().textContent.includes('account.refused_voice'));
    },

    async 'it says when somebody else has the board'() {
        const page = open(NOBODY);
        page.info.lichess = { enabled: true };
        page.window.PicoAccount.opened();
        await settled();
        assert(page.strip().textContent.includes('account.lichess_on') && !page.keys(page.strip()).length);
    },

    async 'a refused choice waits in the menu, is kept for signing in and made afterwards'() {
        const page = open(NOBODY);
        page.window.PicoAccount.opened();
        await settled();
        page.window.PicoAccount.refuse('action=new_time&time=5', 'user');
        page.window.PicoAccount.refuse('action=new_time&time=10', 'user');
        page.window.PicoAccount.refuse('action=set_mode&mode=normal', 'user');
        page.window.PicoAccount.refuse('action=sys_shutdown', 'user');
        assert(page.strip().textContent.includes('account.refused_user account.later'));
        page.waiting = 'black';
        page.press(page.strip(), 'account.sign_in');
        assert.strictEqual(page.window.location.href, '/login?admin=1&next=%2F');
        const kept = JSON.parse(page.store.get('pico-choice'));
        const after = open(ADMIN, kept);
        after.window.PicoAccount.setWords({});
        await settled();
        assert.deepStrictEqual(after.sent, ['/channel action=new_time&time=10', '/channel action=set_mode&mode=normal']);
        assert.deepStrictEqual([after.games, after.said, after.store.size], [['black'], [], 0]);
        after.window.PicoAccount.setWords({});  // another language: nothing is made twice
        await settled();
        assert.strictEqual(after.sent.length, 2);
    },

    async 'nothing is made up for somebody who may not, after a long time or that is no setting'() {
        const choice = (body) => ({ kind: body, body });
        const now = [choice('action=new_time&time=5')];
        const cases = [
            [NOBODY, { at: Date.now(), choices: now }], [ADMIN, { at: Date.now() - 11 * 60 * 1000, choices: now }],
            [ADMIN, { at: Date.now(), choices: [choice('action=sys_shutdown'), choice('action=resign_game')] }], [ADMIN, { choices: now }],
            [ADMIN, { at: Date.now() }]
        ];
        for (const [status, kept] of cases) {
            const page = open(status, kept);
            page.window.PicoAccount.setWords({});
            await settled();
            assert.deepStrictEqual([page.sent, page.store.size], [[], 0], JSON.stringify(kept));
        }
    },

    async 'cancelling forgets the choice'() {
        const page = open(NOBODY);
        page.window.PicoAccount.opened();
        await settled();
        page.window.PicoAccount.refuse('action=new_time&time=5', 'admin');
        page.press(page.strip(), 'play.cancel');
        assert(page.strip().textContent.includes('account.sign_in_first'));
        page.press(page.strip(), 'account.sign_in');
        assert.strictEqual(page.store.size, 0);
    },

    async 'a refusal that signing in would not change offers no sign-in'() {
        const page = open(ADMIN);
        page.window.PicoAccount.refuse('action=new_time&time=5', null);
        assert.deepStrictEqual(page.keys(page.strip()), ['account.ok']);
    },

    async 'a refusal is said in one place: in the open menu, or in the bar below'() {
        for (const menu of [true, false]) {
            const page = open(NOBODY);
            page.menu = menu;
            page.refuse.add('/channel');
            await page.window.fetch('/channel', { body: '' });
            await settled();
            assert.strictEqual(Boolean(page.bar()), !menu);
            assert.strictEqual(Boolean(page.strip() && page.strip().className === 'pa-refused'), menu);
        }
    },

    async 'the field at the own name signs out, and a second tap closes it'() {
        const page = open(ADMIN);
        page.menu = false;
        page.window.PicoAccount.openAt(new Element('button'));
        await settled();
        assert.deepStrictEqual(page.keys(page.field()), ['account.sign_out', 'account.users']);
        page.press(page.field(), 'account.sign_out');
        await settled();
        assert.deepStrictEqual([page.sent, page.said, page.field()], [['/login/action {"action":"out"}'], ['account.signed_out'], null]);
        page.status = NOBODY;
        page.window.PicoAccount.openAt(new Element('button'));
        await settled();
        assert.deepStrictEqual(page.keys(page.field()), ['account.sign_in']);
        page.window.PicoAccount.openAt(new Element('button'));
        assert.strictEqual(page.field(), null);
        page.status = { signed_in: true, admin: true, name: '', here: true };
        page.window.PicoAccount.openAt(new Element('button'));
        await settled();
        assert.deepStrictEqual(page.keys(page.field()), ['account.users']);
    }
};

(async function () {
    for (const [name, test] of Object.entries(tests)) {
        try { await test(); } catch (error) { console.error(name + '\n' + error.stack); process.exitCode = 1; }
    }
}());
