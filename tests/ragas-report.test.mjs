import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import test from 'node:test';

for (const variant of ['nohyde-norerank', 'combined', 'intent', 'grounded']) {
  const read = suffix => readFileSync(new URL(
    '../results/docker-pilot/tn2-' + variant + suffix, import.meta.url), 'utf8');
  const rows = suffix => read(suffix).trim().split(/\r?\n/).map(line => JSON.parse(line));
  const report = JSON.parse(read('.ragas.summary.json'));
  const samples = rows('.ragas.jsonl');
  const examples = JSON.parse(read('.ragas.examples.json'));
  const mean = values => values.reduce((sum, x) => sum + x, 0) / values.length;
  const equalScore = (a, b) => assert.ok(Number.isFinite(a) && Math.abs(a - b) < 1e-10);

  test(variant + ' matches the TN2 pilot trace', () => {
    const trace = rows('.jsonl');
    assert.equal(report.cases, trace.length);
    const enabled = variant !== 'nohyde-norerank';
    assert.equal(report.hyde, enabled ? 'combined' : 'none');
    assert.equal(report.reranker, enabled);
    if (variant === 'intent' || variant === 'grounded') {
      const previous = JSON.parse(readFileSync(new URL('../results/docker-pilot/tn2-combined.summary.json', import.meta.url)));
      const current = JSON.parse(read('.summary.json'));
      for (const key of ['catalog_sha256', 'dataset_sha256', 'model', 'embedding_model']) {
        assert.equal(current[key], previous[key]);
      }
      const stages = {vague: 'clarification', complete: 'recommendation', lookup: 'lookup'};
      for (const row of trace) {
        assert.equal(row.stage, stages[row.group]);
        if (variant === 'grounded' && row.group === 'complete') {
          const {total, peripheral_reserve: reserve} = row.result;
          assert.ok(row.response.includes(total.toLocaleString('vi-VN') + ' ₫'));
          if (reserve) assert.ok(row.response.includes((total + reserve).toLocaleString('vi-VN') + ' ₫'));
          if (row.user_input.includes('tự cài')) assert.ok(!row.result.products.some(p => p.cat === 'license'));
        }
        if (row.group === 'lookup') {
          const products = row.result.products;
          assert.ok(products.some(product => row.reference.includes(product.name)));
          for (const product of products) {
            assert.ok(row.response.includes(product.name));
            assert.ok(row.response.includes('Còn ' + product.stock + ' sản phẩm'));
          }
        }
      }
    }
    if (enabled) {
      assert.equal(trace.length, 9);
      for (const row of trace.filter(row => row.stage === 'recommendation')) {
        const groups = row.result.retrieval.groups;
        assert.ok(groups.some(group => group.hyde && group.hyde_mode === 'combined'));
        assert.ok(groups.some(group => group.reranker && group.retrieved_ids.length > 1));
      }
    }
    assert.notEqual(report.model, report.judge_model);
    assert.deepEqual(samples.map(row => row.id), trace.map(row => row.id));
    for (const { id, user_input, response, reference, model } of trace) {
      assert.equal(report.model, model);
      assert.deepEqual(examples[id], { user_input, response, reference });
    }
  });

  test(variant + ' averages and counts exclude unscored samples', () => {
    for (const key of ['llm_context_precision_with_reference', 'context_recall', 'faithfulness', 'answer_relevancy']) {
      const values = samples.map(row => row[key]).filter(Number.isFinite);
      assert.equal(report.scored_samples[key], values.length);
      assert.ok(values.length > 0);
      equalScore(report.metrics[key], mean(values));
    }
    equalScore(report.ragas_mean, mean(Object.values(report.metrics)));
  });
}
