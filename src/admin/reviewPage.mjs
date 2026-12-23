export function combineCases(labels, edits, support) {
  const additions = support.map(r => ({
    id:'support-'+r.id, messages:[r.question], source:r.source, intent:r.intent,
    reference:r.reference, label_status:r.approved?'reviewed':'pending_review',
    group:r.intent==='clarification'?'vague':r.intent==='build_pc'?'complete':
      r.intent.endsWith('_lookup')?'lookup':'support',
    expect_clarification:r.intent==='clarification', requirements:{},
    relevant_product_ids:[], review_flags:[],
  }));
  return [...additions,...labels.map(r=>edits[r.id] || r)];
}

export function filterCases(rows,source,search) {
  const term=search.trim().toLowerCase();
  return rows.filter(r=>{
    const added=r.id.startsWith('support-');
    if(source==='original' && added || source==='added' && !added) return false;
    return !term || [r.id,...r.messages,r.reference].some(s=>s?.toLowerCase().includes(term));
  });
}

export function reviewPage(rows, filter, page, pageSize) {
  const matches = rows.filter(row => {
    if (filter === 'all') return true;
    if (filter === 'pending') return row.label_status === 'pending_review';
    if (filter === 'approved') return row.label_status === 'reviewed';
    return row.review_flags.includes(filter);
  });
  const total = matches.length;
  const current = Math.max(1, Math.min(page, Math.ceil(total / pageSize)));
  const start = (current - 1) * pageSize;
  return {current, total, items: matches.slice(start, start + pageSize)};
}
