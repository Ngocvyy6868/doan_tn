import React, { useState } from 'react';
import { Alert, Button, Card, Col, Input, Modal, Pagination, Row, Select, Space, Statistic, Table, Tabs, Tag } from 'antd';
import { combineCases, filterCases, reviewPage } from './reviewPage.mjs';
import report from '../../results/pilot7/report.json';
import suggestions from './reviewSuggestions.json';

const { runs, labels, audit, products, ragas, scored } = report;
const cases = Object.fromEntries(labels.map(r => [r.id,r]));
export function QuestionTurns({messages}) {
  const question = messages.map(text => text.trim()).filter(Boolean)
    .map((text, i, parts) => i === parts.length - 1 || /[.!?…,;:]$/.test(text) ? text : text + '.')
    .join(' ');
  return <div style={{whiteSpace:'normal',overflowWrap:'anywhere'}}>{question}</div>;
}
const fmt = n => Number.isFinite(n) ? n.toFixed(3).replace('.', ',') : '—';
const col = (title, dataIndex, render) => ({ title, dataIndex, render });
const ragasNames = {
  llm_context_precision_with_reference:'Context Precision', context_recall:'Context Recall',
  faithfulness:'Faithfulness', answer_relevancy:'Answer Relevancy',
};
const flagNames = {
  missing_skus:'Thiếu mã sản phẩm', partial_categories:'Thiếu nhóm linh kiện', duplicate:'Trùng câu',
  optional_only:'Chỉ thiếu tùy chọn', category_candidates:'Kiểm tra bộ lọc', verify_alternatives:'Duyệt phương án thay thế',
};
function save(name, text) {
  const a = document.createElement('a');
  a.href = URL.createObjectURL(new Blob([text], {type:'application/octet-stream'}));
  a.download = name;
  a.click();
  setTimeout(() => URL.revokeObjectURL(a.href), 1000);
}
export function DownloadPilot() {
  return <Space wrap>
    <Button onClick={() => save('pilot7.json',JSON.stringify(report,null,2))}>Tải JSON</Button>
    <Button onClick={() => {
      const rows = runs.map(r => ({run:r.name, correct:r.route.correct, macroF1:r.route.f1, ...r.ir}));
      save('pilot7.csv','\uFEFF'+[Object.keys(rows[0]),...rows.map(Object.values)].map(r=>r.join(',')).join('\r\n'));
    }}>CSV cho Excel</Button>
  </Space>;
}

async function reviewApi(csrf,body) {
  const url=(import.meta.env.VITE_API_BASE_URL||'http://localhost:8000/api')+'/admin/advisor-reviews/';
  const response=await fetch(url,{credentials:'include',cache:'no-store',...(body?{
    method:'POST',headers:{'Content-Type':'application/json','X-CSRFToken':csrf},body:JSON.stringify(body)
  }:{})});
  const result=await response.json();
  if(!response.ok) throw new Error(result.message||'Không thể đồng bộ nhãn');
  return result;
}

export function Review({support,editSupport,sources,names,buttons}) {
  const requested=new URLSearchParams(globalThis.location?.search).get('review');
  const initialFilter=['all','pending','approved',...Object.keys(audit.flags)].includes(requested)?requested:'all';
  const storage = 'advisor-review-'+audit.catalog_sha256+'-v1';
  const [db,setDb]=useState(null);
  const [error,setError]=useState('');
  const [busy,setBusy]=useState(false);
  React.useEffect(()=>{
    (async()=>{
      let data=await reviewApi();
      const legacy=JSON.parse(localStorage.getItem(storage)||'{}');
      const items=labels.filter(r=>legacy[r.id]?.label_status==='reviewed_local' &&
        !data.rows.some(d=>d.case_id===r.id)).map(({id})=>({id,reference:legacy[id].reference,
        relevant_product_ids:legacy[id].relevant_product_ids}));
      if(items.length) data=await reviewApi(data.csrf,{items,import_local:true});
      setDb(data);
    })().catch(e=>setError(e.message));
  },[]);
  const edits=Object.fromEntries((db?.rows||[]).map(d=>[d.case_id,{...cases[d.case_id],
    reference:d.reference,relevant_product_ids:d.product_ids,revision:d.revision,preferred:d.preferred,
    label_status:d.reference?'reviewed':'pending_review'}]));
  const [draft,setDraft] = useState(null);
  const [filter,setFilter] = useState(initialFilter || 'all');
  const [source,setSource]=useState('all');
  const [search,setSearch]=useState('');
  const [page,setPage] = useState(1);
  const [pageSize,setPageSize] = useState(10);
  const all=combineCases(labels,edits,support);
  const rows=filterCases(all,source,search);
  const {items,current,total} = reviewPage(rows,filter,page,pageSize);
  if(!db) return <Alert type={error?'error':'info'} title={error||'Đang đồng bộ nhãn với cơ sở dữ liệu…'}/>;
  const approved=all.filter(r=>r.label_status==='reviewed').length;
  const reviewed=rows.filter(r=>r.label_status==='reviewed' && (filter==='all'||filter==='approved'||r.review_flags.includes(filter)));
  const exportRows=(name,list)=>save(name,list.map(r=>JSON.stringify(r)).join('\n')+'\n');
  const openRow=r=>{
    if(r.id.startsWith('support-')) return editSupport(support.find(s=>'support-'+s.id===r.id));
    setError('');
    setDraft(r);
  };
  const selectFilter=value=>{
    setFilter(value);
    setPage(1);
    const url=new URL(window.location.href);
    url.searchParams.set('review',value);
    url.hash='ragas';
    window.history.replaceState(window.history.state,'',url);
  };
  return <Card title={'Kho câu hỏi · '+all.length+' câu'} extra={<Space wrap>
    <Tag color="green">Đã duyệt · {approved}</Tag>
    <Tag color="gold">Chờ duyệt · {all.length-approved}</Tag>
  </Space>}>
    {buttons}
    <p>{labels.length} câu gốc và {support.length} câu bổ sung. Lưu đáp án để duyệt, xóa đáp án để chuyển về chờ duyệt. Hãy bỏ thông tin riêng tư trước khi lưu.</p>
    <p>Chatbot tra cứu đáp án hỗ trợ đã duyệt và nhãn hỏi thêm phù hợp, gồm {db.live.length}/5 nhóm câu trùng. Giá, tồn kho và cấu hình được xử lý theo dữ liệu thực tế. Điểm RAGAS giữ nguyên.</p>
    {!!db.conflicts.length&&<Alert type="warning" title="Có nhiều đáp án khác nhau cho cùng câu hỏi. Mở bản phù hợp và chọn dùng cho khách để giải quyết."/>}
    <Space wrap style={{marginBottom:14}}>
      <Input style={{width:260}} placeholder="Tìm mã, câu hỏi hoặc đáp án" allowClear value={search} onChange={e=>{setSearch(e.target.value);setPage(1)}}/>
      <Select aria-label="Nguồn câu hỏi" style={{width:190}} value={source} onChange={v=>{setSource(v);setPage(1)}} options={[
        {value:'all',label:'Tất cả nguồn'}, {value:'original',label:'Bộ gốc · '+labels.length},
        {value:'added',label:'Bổ sung · '+support.length}]}/>
      <Select aria-label="Lọc nhãn tham chiếu" style={{width:270}} value={filter} onChange={selectFilter}
        options={Object.entries({all:'Tất cả',pending:'Chờ duyệt',approved:'Đã duyệt',...flagNames})
          .map(([value,label])=>({value,label:label+' · '+reviewPage(rows,value,1,1).total}))}/>
      <strong>{total} kết quả{total>0?' · Trang '+current+'/'+Math.ceil(total/pageSize):''}</strong>
      {(filter!=='all'||source!=='all'||search)&&<Button type="link" onClick={()=>{setSource('all');setSearch('');selectFilter('all')}}>Bỏ lọc</Button>}
      <Button disabled={!reviewed.length} onClick={()=>exportRows('approved.jsonl',reviewed)}>Xuất {reviewed.length} câu đã duyệt trong bộ lọc</Button>
      <Button onClick={()=>exportRows('questions.jsonl',all)}>Xuất toàn bộ JSONL</Button>
      <Button onClick={()=>exportRows('review.jsonl',filterCases(all,'original',''))}>Xuất 180 nhãn gốc</Button>
    </Space>
    <Table rowKey="id" size="small" tableLayout="fixed" scroll={{x:1150}} dataSource={items} pagination={false}
      columns={[{...col('Mã','id'),width:115},{...col('Câu hỏi','messages',v=><QuestionTurns messages={v}/>),width:'32%'},
        col('Ý định','intent',v=>names[v]||v),col('Nguồn','source',(v,r)=>r.id.startsWith('support-')?sources[v]:'Bộ gốc'),
        col('Cần kiểm tra','review_flags',v=>v.map(f=><Tag key={f}>{flagNames[f]||f}</Tag>)),
        col('Trạng thái','label_status',(status,r)=><Space wrap size={4}>
          {status==='reviewed'?<Tag color="green">Đã duyệt</Tag>:<Tag color="gold">Chờ duyệt</Tag>}
          {status==='pending_review' && suggestions[r.id] && <Tag color="blue">Có đề xuất</Tag>}
          {db.live.includes(r.id)&&<Tag color="blue">Đang dùng</Tag>}
          {db.conflicts.includes(r.id)&&<Tag color="red">Cần chọn đáp án</Tag>}
        </Space>),
        col('Thao tác','id',(_,r)=><Button onClick={()=>openRow(r)}>{r.label_status==='reviewed'?'Chỉnh sửa':'Mở duyệt'}</Button>)]}/>
    <Pagination style={{marginTop:16}} align="end" size="small" current={current}
      total={total} pageSize={pageSize} showSizeChanger={total>10 || pageSize!==10}
      showTotal={(n,[start,end])=>n?start+'–'+end+' / '+n+' câu':'0 câu'}
      onChange={(next,size)=>{setPage(size===pageSize?next:1);setPageSize(size)}}/>
    <Modal open={!!draft} width={760} title={draft?.id} onCancel={()=>setDraft(null)} okText={draft?.reference.trim()?'Lưu và duyệt':'Lưu chờ duyệt'} cancelText="Đóng"
      confirmLoading={busy} onOk={async()=>{
        setBusy(true);
        try {
          setDb(await reviewApi(db.csrf,{items:[draft]}));
          setDraft(null);
        } catch(e){setError(e.message)} finally{setBusy(false)}
      }}>
      {draft && <>
        {error&&<Alert type="error" title={error}/>}
        {draft.review_flags.includes('duplicate')&&<label><input type="checkbox" checked={!!draft.preferred}
          onChange={e=>setDraft({...draft,preferred:e.target.checked})}/> Dùng đáp án này cho khách nếu các bản trùng khác nhau</label>}
        <QuestionTurns messages={draft.messages}/>
        {draft.label_status==='pending_review' && suggestions[draft.id] &&
          <Alert type="info" title={draft.group==='complete'?'Cấu hình tham khảo · 12/2026 · Chưa xác minh giá và tồn kho TechZone':'Gợi ý trả lời'}
            description={<>
              <p>{suggestions[draft.id]}</p>
              <Button disabled={busy || draft.reference===suggestions[draft.id]}
                onClick={()=>setDraft({...draft,reference:suggestions[draft.id]})}>
                Thay nội dung ô đáp án bằng đề xuất
              </Button>
            </>}/>}
        <pre style={{whiteSpace:'pre-wrap'}}>{JSON.stringify({...draft.requirements,...draft.constraints},null,2)}</pre>
        Đáp án tham chiếu
        <Input.TextArea rows={5} value={draft.reference} onChange={e=>setDraft({...draft,reference:e.target.value})}/>
        Sản phẩm phù hợp
        <Select mode="multiple" showSearch optionFilterProp="label" maxTagCount={5} style={{width:'100%'}}
          options={Object.entries(products).map(([value,name])=>({value,label:name+' · '+value}))}
          value={draft.relevant_product_ids} onChange={v=>setDraft({...draft,relevant_product_ids:v})}/>
      </>}
    </Modal>
  </Card>;
}

function Matrix({data}) {
  if (!data) return null;
  return <Card title={'Nhãn thật theo hàng, dự đoán theo cột · Macro F1 '+fmt(data.f1)}>
    <Table rowKey="label" scroll={{x:600}} pagination={false} dataSource={data.matrix}
      columns={[col('Nhãn thật','label'),...data.matrix.map(r=>col(r.label,r.label))]}/>
  </Card>;
}

export default function PilotReport({openReview}) {
  const [k,setK] = useState(5);
  const [index,setIndex] = useState(6);
  const [errors,setErrors] = useState(false);
  const run = runs[index];
  const keys = ['P@'+k,'R@'+k,'MRR','NDCG@'+k];
  const irCols = keys.map(key=>col(key,key,fmt));
  return <>
    <Alert type="info" showIcon title="Thử nghiệm nhỏ · 7 hội thoại, 6 cấu hình"
      description="2 câu hỏi thêm, 2 cấu hình PC và 3 tra cứu. Nhãn đang chờ duyệt. Dòng cũ lấy từ đợt 180 câu, tính lại trên cùng 7 mã. Chỉ TN6 được chấm RAGAS trong đợt này."/>
    <Row gutter={[12,12]}>{Object.entries(ragasNames).map(([key,name])=>
      <Col key={key} xs={12} lg={6}><Card><Statistic title={name+' · TN6'} value={ragas?.metrics[key]??0} formatter={()=>fmt(ragas?.metrics[key])}/>
        {ragas?.scored_samples[key]??0}/7 câu có điểm</Card></Col>)}</Row>
    {ragas && <Card title="RAGAS theo nhóm · TN6">
      <Table size="small" pagination={false} scroll={{x:740}} rowKey="group"
        dataSource={Object.entries(ragas.by_group).map(([group,metrics])=>({group,...metrics}))}
        columns={[col('Nhóm','group',g=>({complete:'Dựng PC',lookup:'Tra cứu',vague:'Hỏi thêm'}[g]||g)),
          ...Object.entries(ragasNames).map(([key,name])=>col(name,key,fmt))]}/>
      <p>Giám khảo {ragas.judge_model} đối chiếu từng đoạn truy xuất với đáp án văn bản. Điểm theo mã sản phẩm ở bảng dưới dùng bộ nhãn riêng. Dấu — biểu thị câu không có điểm.</p>
    </Card>}
    <Card title="So sánh truy xuất" extra={<Select value={k} onChange={setK}
      options={[1,3,5,10].map(value=>({value,label:'K = '+value}))}/>}>
      <Table rowKey="name" pagination={false} size="small" scroll={{x:930}}
        dataSource={runs.map((r,i)=>({...r,...r.ir,i}))}
        columns={[col('Cấu hình','name',(name,r)=><Button type={index===r.i?'primary':'text'} onClick={()=>setIndex(r.i)}>{name}</Button>),
          col('Phương pháp','config',(c,r)=>r.i?[c.lexical?'Hybrid':'Vector',c.hyde!=='none'&&'HyDE',c.reranker&&'Rerank',c.metadata&&'Metadata'].filter(Boolean).join(' + '):'Lịch sử'),
          col('Đúng luồng','route',v=>v.correct+'/7'),col('F1 luồng','route',v=>fmt(v.f1)),...irCols,
          col('Giây/lượt','config',v=>fmt(v.mean_latency_ms/1000))]}/>
      <p>Chọn cấu hình để xem chi tiết. {run.count} câu có nhãn sản phẩm. Precision chia cho K kể cả khi trả ít hơn K. Recall chia cho tổng số mã phù hợp. MRR dùng toàn bộ danh sách. NDCG dùng nhãn nhị phân.</p>
      <small>Tính trung bình theo nhóm linh kiện trong từng câu rồi theo câu. Sai luồng nhận 0. Mọi cấu hình mới đều áp dụng nhận diện ý định và lọc cơ bản. Thời gian có thể chịu ảnh hưởng của bộ nhớ đệm.</small>
    </Card>
    <Tabs key={run.name} tabBarExtraContent={<Space><Button onClick={openReview}>Duyệt câu hỏi</Button><Tag color="blue">{run.name}</Tag></Space>} items={[
      {key:'samples',label:'Chi tiết từng câu',children:<Card>
        <Button onClick={()=>setErrors(!errors)}>{errors?'Xem tất cả':'Chỉ xem lỗi'}</Button>
        <Table rowKey="id" pagination={false} scroll={{x:800}} dataSource={run.detail.filter(d=>!errors||d.errors.length)}
          columns={[col('Mã','id'),col('Câu hỏi','id',id=><QuestionTurns messages={cases[id].messages}/>),col('Mong đợi','gold'),
            col('Dự đoán','predicted',(v,d)=>v||d.stage),col('Lỗi','errors',v=>v.join(', ')||'—')]}
          expandable={{expandedRowRender:d=><div style={{whiteSpace:'pre-wrap'}}>
            <b>Hội thoại</b><p>{cases[d.id].messages.join('\n')}</p>
            <b>Trả lời</b><p>{d.answer}</p><b>Tham chiếu</b><p>{cases[d.id].reference||'Cần hỏi thêm'}</p>
            {d.evidence.map(e=><details key={e.category}>
              <summary style={{cursor:'pointer'}}>{e.category} · {e.relevant} mã tham chiếu · xem top {k}</summary>
              <ol>{e.candidates.slice(0,k).map(p=><li key={p.id}><Tag color={p.hit?'green':'default'}>{p.hit?'Khớp':'Ngoài nhãn'}</Tag>{products[p.id]}</li>)}</ol>
            </details>)}
            {keys.map(key=><Tag key={key}>{key} {fmt(d.ir[key])}</Tag>)}
            {index===6&&Object.entries(ragasNames).map(([key,name])=><Tag key={key}>{name} {fmt(scored[d.id]?.[key])}</Tag>)}
          </div>}}/></Card>},
      {key:'ir',label:'Theo linh kiện',children:<Table rowKey="cat" pagination={false} dataSource={run.categories} columns={[col('Nhóm','cat'),col('Số câu','n'),...irCols]}/>},
      {key:'intent',label:'Ý định và luồng',children:<><Matrix data={run.intent}/><Matrix data={run.route}/></>},
    ]}/>
  </>;
}
