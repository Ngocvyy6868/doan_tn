import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { combineCases, filterCases, reviewPage } from '../src/admin/reviewPage.mjs';

const data = JSON.parse(readFileSync(new URL('../results/pilot7/report.json', import.meta.url)));

test('shared question bank retains benchmark IDs, review state and filters',()=>{
  const first=data.labels[0];
  const reviewed={...first,reference:'Edited',label_status:'reviewed'};
  const rows=combineCases(data.labels,{[first.id]:reviewed},[
    {id:1,question:'Có bán laptop không?',reference:'X',intent:'other',approved:true,source:'manual'}
  ]);
  assert.equal(new Set(rows.map(r=>r.id)).size,181);
  assert.equal(filterCases(rows,'original','').length,180);
  assert.equal(filterCases(rows,'added','LAPTOP')[0].id,'support-1');
  assert.equal(filterCases(rows,'original','Edited')[0].id,first.id);
  assert.equal(reviewPage(rows,'approved',1,10).total,2);
  assert.equal(reviewPage(rows,'duplicate',2,10).items.length,4);
  assert.equal(reviewPage(rows,'all',19,10).items.length,1);
});

test('review pagination keeps only filtered records on every page', () => {
  const first = reviewPage(data.labels, 'duplicate', 1, 10);
  const last = reviewPage(data.labels, 'duplicate', 2, 10);
  assert.deepEqual([first.total,first.items.length,last.total,last.items.length],[14,10,14,4]);
  assert.deepEqual([...first.items,...last.items],data.labels.filter(r=>r.review_flags.includes('duplicate')));
  assert.deepEqual(reviewPage(data.labels,'duplicate',18,10),last);
  assert.equal(reviewPage(data.labels,'duplicate',2,20).current,1);
  assert.equal(reviewPage(data.labels,'all',18,10).total,180);
  for (const [flag,count] of Object.entries(data.audit.flags))
    assert.equal(reviewPage(data.labels,flag,2,10).total,count);
});

test('pending review clamps the page when the last row is approved', () => {
  const rows = data.labels.slice(0,11).map(row=>({...row,label_status:'pending_review'}));
  assert.equal(reviewPage(rows,'pending',2,10).items.length,1);
  rows[10].label_status='reviewed';
  assert.deepEqual(reviewPage(rows,'approved',1,10).items,[rows[10]]);
  assert.equal(reviewPage(rows,'pending',2,10).current,1);
  assert.deepEqual(reviewPage([rows[10]],'pending',2,10),{current:1,total:0,items:[]});
});

test('seven matched conversations, separate historic baseline and six pilot runs', () => {
  assert.equal(data.runs.length, 7);
  assert.equal(new Set(data.labels.map(d=>d.id)).size, 180);
  const ids = data.runs[0].detail.map(r=>r.id);
  assert.equal(new Set(ids).size, 7);
  for (const [i,r] of data.runs.entries()) {
    assert.deepEqual(r.detail.map(d=>d.id), ids);
    if (i) {
      assert.equal(r.config.catalog_sha256, data.audit.catalog_sha256);
      assert.equal(r.config.dataset_sha256, data.runs[1].config.dataset_sha256);
      assert.ok(r.intent.f1>=0 && r.intent.f1<=1);
    }
    assert.equal(r.count,5);
    for (const key of ['P@5','R@5','MRR','NDCG@5']) assert.ok(r.ir[key]>=0 && r.ir[key]<=1);
    for (const d of r.detail) {
      if (d.expected==='clarification') assert.deepEqual(d.ir,{});
      for (const e of d.evidence) for (const c of e.candidates) assert.ok(data.products[c.id]);
    }
  }
});

test('judge sample denominators match individual scores', () => {
  if (!data.ragas) return;
  assert.equal(data.ragas.cases,7);
  for (const [metric,n] of Object.entries(data.ragas.scored_samples)) {
    const scores = Object.values(data.scored).map(s=>s[metric]).filter(Number.isFinite);
    assert.equal(scores.length,n);
    if (n) assert.ok(Math.abs(data.ragas.metrics[metric]-scores.reduce((x,y)=>x+y,0)/n)<1e-9);
  }
});
