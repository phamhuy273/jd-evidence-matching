import test from "node:test";
import assert from "node:assert/strict";
import {speechGate} from "../src/evi/student/speechGate.js";

test("speaker echo and bursts shorter than 400ms never leave the browser",()=>{
  const gate=speechGate();
  for(let i=0;i<100;i++) assert.deepEqual(gate.feed(i,.07,true),[]);
  for(let i=0;i<9;i++) assert.deepEqual(gate.feed(i,.11,true),[]);
  for(let i=0;i<10;i++) assert.deepEqual(gate.feed(i,0,false),[]);
  for(let i=0;i<9;i++) assert.deepEqual(gate.feed(i,.04,false),[]);
  gate.reset();
  assert.deepEqual(gate.feed(0,.04,false),[]);
});

test("barge-in requires five consecutive loud frames, then replays onset and trailing silence",()=>{
  const gate=speechGate();
  for(let i=0;i<24;i++) assert.deepEqual(gate.feed(i,i%5===4?.06:.15,true),[]);
  gate.reset();
  for(let i=0;i<9;i++) assert.deepEqual(gate.feed(i,i<5?.12:.02,true),[]);
  assert.deepEqual(gate.feed(9,.02,true),[0,1,2,3,4,5,6,7,8,9]);
  for(let i=10;i<65;i++) assert.deepEqual(gate.feed(i,0,false),[i]);
});
