import React from 'react';
import { Alert, Button, Card, Col, Row, Table, Tag, Typography } from 'antd';
import { DownloadOutlined } from '@ant-design/icons';
import report from '../../results/full180/report.json';

const { records, averages, summary, ragas } = report;
const metrics = [
  ['llm_context_precision_with_reference', 'Context Precision'],
  ['context_recall', 'Context Recall'],
  ['faithfulness', 'Faithfulness'],
  ['answer_relevancy', 'Answer Relevancy'],
];
const labels = { vague: 'Cần hỏi thêm', complete: 'Tư vấn cấu hình', lookup: 'Tra cứu' };
const stages = { clarification: 'Hỏi thêm', recommendation: 'Đề xuất cấu hình', lookup: 'Tra cứu' };
const variants = {
  original: 'Truy xuất gốc',
  catalog: 'Đồng bộ tồn kho tham chiếu',
  products: 'Thêm sản phẩm đã chọn',
  full: 'Thêm ngân sách và kiểm tra của backend',
  full_original: 'Đủ ngữ cảnh với nhãn gốc',
};
const fmt = n => Number.isFinite(n) ? n.toFixed(3).replace('.', ',') : '—';
const scored = records.filter(r => r.scores);
const groups = Object.keys(labels).map(key => {
  const rows = records.filter(r => r.group === key);
  return {key, total: rows.length, correct: rows.filter(r => r.correct).length,
    scored: rows.filter(r => r.scores).length};
});
const columns = [
  {title: 'Mã', dataIndex: 'id'},
  {title: 'Nhãn', dataIndex: 'group', render: key => labels[key],
    filters: groups.map(({key}) => ({text: labels[key], value:key})), onFilter: (v,r) => r.group === v},
  {title: 'Chatbot thực hiện', render: (_,r) =>
    <Tag color={r.correct ? 'green' : 'orange'}>{stages[r.stage]}</Tag>,
    filters: [{text:'Đúng nhánh', value:true}, {text:'Sai nhánh', value:false}], onFilter:(v,r) => r.correct === v},
  ...metrics.map(([key,title]) => ({title, align:'right', render: (_,r) => fmt(r.metrics[key]),
    sorter:(a,b)=>(a.metrics[key] ?? -2) - (b.metrics[key] ?? -2)})),
];

export function DownloadFullRecall() {
  return <Button icon={<DownloadOutlined/>} onClick={() => {
    const url = URL.createObjectURL(new Blob([JSON.stringify(report, null, 2)], {type:'application/json'}));
    const link = document.createElement('a');
    link.href = url;
    link.download = 'ragas-180.json';
    link.click();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
  }}>Tải báo cáo JSON</Button>;
}

export default function FullRecall() {
  return <>
    <Card styles={{body:{background:'#102747', color:'white', borderRadius:8}}}>
      <Row gutter={[16,16]}>
        {[[report.turns,'Lượt nhắn'],[records.filter(r=>r.correct).length + '/' + records.length,'Đúng nhánh'],
          [scored.length,'Mẫu chấm truy xuất'],[fmt(ragas.ragas_mean),'Trung bình 4 chỉ số']].map(([value,label]) =>
          <Col xs={12} lg={6} key={label}><div style={{fontSize:30,fontWeight:700}}>{value}</div>{label}</Col>)}
      </Row>
      <p style={{marginBottom:0}}>{summary.model} · HyDE + reranker · {summary.catalog_size} sản phẩm · Giám khảo {report.judge}</p>
    </Card>
    <Card title="Bốn chỉ số RAGAS">
      <Table rowKey="key" pagination={false} scroll={{x:760}}
        dataSource={metrics.map(([key,name])=>({key,name}))}
        columns={[{title:'Chỉ số',dataIndex:'name'},
          ...groups.map(group=>({title:labels[group.key],align:'right',render:(_,r)=>fmt(ragas.by_group[group.key][r.key])})),
          {title:'Số mẫu',align:'right',render:(_,r)=>ragas.scored_samples[r.key]},
          {title:'Chung', align:'right', render:(_,r)=><strong>{fmt(ragas.metrics[r.key])}</strong>}]} />
      <Typography.Paragraph type="secondary" style={{marginTop:12,marginBottom:0}}>
        Hai chỉ số truy xuất dùng ngữ cảnh và đáp án gốc. Hai chỉ số phản hồi áp dụng khi chatbot đề xuất hoặc tra cứu và có dữ liệu làm căn cứ.
        Dấu — là thiếu điểm, không tính vào trung bình. Mỗi chỉ số tính trung bình trên từng mẫu.
      </Typography.Paragraph>
    </Card>
    <Row gutter={[12,12]}>{groups.map(({key,total,correct,scored:count}) =>
      <Col xs={24} lg={8} key={key}><Card size="small" title={labels[key]}>
        <strong>{correct}/{total} đúng nhánh</strong> · {count} mẫu chấm truy xuất
      </Card></Col>)}</Row>
    <Card title="Context Recall theo dữ liệu đầu vào">
      <Table rowKey="key" pagination={false} size="small" scroll={{x:550}}
        dataSource={Object.entries(variants).map(([key,name]) => ({key,name}))}
        columns={[{title:'Điều kiện chấm',dataIndex:'name'},
          ...groups.filter(g=>g.scored).map(group=>({title: labels[group.key],align:'right',render:(_,r)=>
            fmt(scored.filter(s=>s.group===group.key).reduce((sum,s)=>sum+s.scores[r.key],0)/group.scored)})),
          {title:'Chung', align:'right', render:(_,r)=><strong>{fmt(averages[r.key])}</strong>}]} />
      <Typography.Paragraph style={{marginTop:12}}>
        {records.filter(r=>r.excluded==='no_reference').length} mẫu thiếu đáp án và {records.filter(r=>r.excluded==='no_retrieved_context').length} mẫu thiếu ngữ cảnh không tính vào trung bình.
        Hai dòng cuối tính cả dữ liệu sau truy xuất. Bộ nhãn vẫn ở trạng thái nháp.
      </Typography.Paragraph>
    </Card>
    <Card title="Đối chiếu từng hội thoại">
      <Table rowKey="id" columns={columns} dataSource={records} scroll={{x:1020}} pagination={{pageSize:10,showSizeChanger:false}}
        expandable={{expandRowByClick:true, expandedRowRender:r=><div style={{whiteSpace:'pre-line'}}>
          {r.has_compatibility_error && <Alert type="error" title="Cấu hình không đạt kiểm tra tương thích."/>}
          <b>Câu hỏi</b><p>{r.user_input}</p><b>Phản hồi</b><p>{r.response}</p>
          <b>Đáp án gốc</b><p>{r.reference || 'Không có đáp án tham chiếu.'}</p>
          {r.scores && r.scores.reference !== r.reference && <p>Đáp án đồng bộ tồn kho · {r.scores.reference}</p>}
          {r.excluded==='no_retrieved_context' && <Tag>Không có ngữ cảnh truy xuất</Tag>}
        </div>}}/>
    </Card>
  </>;
}
