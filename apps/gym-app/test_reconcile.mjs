import assert from 'node:assert/strict';
import {reconcile} from './static/reconcile.mjs';

const a = {id:'a', kind:'start', session:'a', at:1};
const end = {id:'end', kind:'finish', session:'a', at:2};
const b = {id:'b', kind:'start', session:'b', at:3};
const set = {id:'work', kind:'set', session:'b', at:4};
const book = {events:[b,set],revision:0};
assert.deepEqual(reconcile(book,[a,end]).pending,book.events);
assert.ok(reconcile(book,[a]).error);
assert.ok(reconcile(book,[a,{...end,at:5}]).error);
assert.deepEqual(reconcile(book,[a,end,b]).pending,[set]);
assert.deepEqual(reconcile(book,[a,end,b,set]).pending,[]);
assert.ok(reconcile(book,[{...b,at:5}]).error);
const c = {id:'c',kind:'start',session:'c',at:7};
const combined = {events:[a,end,b,set,{...end,id:'end2',session:'b',at:6},c],revision:5};
assert.deepEqual(reconcile(combined,[a,{...end,at:6},{...set,session:'a'}]).pending,[c]);
assert.ok(reconcile(combined,[a,end]).error);
