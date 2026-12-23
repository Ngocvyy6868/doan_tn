import React from 'react';
import { Alert, Button, Card, Col, Row, Segmented, Statistic, Table, Tag } from 'antd';
import report from '../../results/pilot18/report.json';

const {before,after,detail,judge} = report;
const n = detail.length;
const fmt = v => Number.isFinite(v) ? v.toLocaleString('vi-VN',{minimumFractionDigits:4,maximumFractionDigits:4}) : '—';
const scores = {
  llm_context_precision_with_reference:'Context Precision',context_recall:'Context Recall',
  answer_relevancy:'Answer Relevancy',faithfulness:'Faithfulness',
};
const stage = value => ({recommendation:'Đề xuất PC',clarification:'Hỏi thêm',lookup:'Tra cứu'})[value] || value;

export function Download18(){
  return <Button download="techzone-18-cau.json" href={'data:application/json;charset=utf-8,'+
    encodeURIComponent(JSON.stringify(report,null,2))}>Tải báo cáo JSON</Button>;
}

export default function Pilot18(){
  const [k,setK] = React.useState(5);
  const metrics = [['Precision','P@'+k],['Recall','R@'+k],['MRR','MRR'],['NDCG','NDCG@'+k]];
  const review = detail.filter(d=>d.needs_review).length;
  return <>
    <Alert type="info" showIcon title="18 câu dựng PC được bổ sung mã sản phẩm"
      description={<>So sánh với cùng 18 câu trong lần chạy 180 hội thoại. Hai bên dùng chung nhãn sản phẩm mới.
        Điểm truy xuất được tính trung bình theo nhóm linh kiện rồi theo câu. Đây là nhóm kiểm thử có chủ đích.
        {' '}Mô hình {report.model} · HyDE kết hợp · Reranker bật.</>}/>
    <Row gutter={[12,12]}>
      {[['Đúng luồng dựng PC',after.routed],['Không vượt ngân sách',after.budget],
        ['Có lỗi tương thích',after.compatible_errors],['Đáp án cần rà soát',review]].map(([label,value])=>
        <Col xs={12} lg={6} key={label}><Card size="small"><Statistic title={label} value={value} suffix={'/ '+n}/></Card></Col>)}
    </Row>
    <Card title="Chất lượng truy xuất" extra={<Segmented options={[1,3,5,10].map(value=>({value,label:'K='+value}))} value={k} onChange={setK}/>}>
      <Table rowKey="name" size="small" pagination={false} tableLayout="fixed" scroll={{x:500}}
        dataSource={metrics.map(([name,id])=>({name,old:before.ir[id],now:after.ir[id]}))}
        columns={[{title:'Chỉ số',dataIndex:'name',width:'34%'},{title:'Trước',dataIndex:'old',render:fmt},
          {title:'Sau',dataIndex:'now',render:fmt},{title:'Thay đổi',render:(_,row)=>{
            const d=row.now-row.old;
            return <Tag color={d>0?'green':d<0?'red':'default'}>{d>0?'+':''}{fmt(d)}</Tag>;
          }}]}/>
      <p>Đúng luồng dựng PC từ {before.routed}/{n} lên {after.routed}/{n}. MRR tính trên toàn danh sách.</p>
      <p>{after.exact}/{n} câu khớp đủ trường yêu cầu. {after.stock}/{n} cấu hình có hàng.
        {' '}{after.unknown} cấu hình còn thông số tương thích cần xác minh.</p>
    </Card>
    <Card title="Điểm RAGAS" extra={judge?.judge_model}>
      {judge?.partial && <Alert type="warning" showIcon style={{marginBottom:16}}
        title="Kết quả tạm thời · Mỗi chỉ số chỉ tính trên các câu đã có điểm"/>}
      {judge ? <Row gutter={[12,12]}>{Object.entries(scores).map(([key,label])=>
        <Col xs={12} lg={6} key={key}><Statistic title={label} value={fmt(judge.metrics[key])}/>
          {judge.scored_samples[key]}/{judge.cases} câu có điểm</Col>)}</Row> :
        'Chưa có điểm từ mô hình giám khảo cho lần chạy này.'}
      {judge && <>
        <p>Hai nhóm có câu hỏi khác nhau. Đáp án hỏi lại có thể làm sai lệch điểm đánh giá ngữ cảnh.</p>
        <Table rowKey="name" size="small" pagination={false} tableLayout="fixed" scroll={{x:600}}
          dataSource={report.reference_groups} columns={[
            {title:'Đáp án tham chiếu',dataIndex:'name',width:'30%'},
            {title:'Số câu',dataIndex:'count',width:90},
            {title:'Context Precision',dataIndex:'llm_context_precision_with_reference',render:fmt},
            {title:'Context Recall',dataIndex:'context_recall',render:fmt},
          ]}/>
      </>}
    </Card>
    <Card title="Đối chiếu từng câu">
      <p>Mở dấu + để xem phản hồi. {review} đáp án tham chiếu vẫn hỏi lại dù khách đã cung cấp nhu cầu.</p>
      <Table rowKey="id" dataSource={detail} tableLayout="fixed" scroll={{x:920}} size="small"
        pagination={{pageSize:9,showSizeChanger:false}} expandable={{expandedRowRender:r=>
          <div style={{whiteSpace:'pre-wrap',overflowWrap:'anywhere'}}>
            <b>Đáp án tham chiếu</b><p>{r.reference}</p><b>Chatbot trả lời</b><p>{r.answer}</p>
            {judge&&<p>{Object.entries(scores).map(([key,label])=>
              <Tag key={key}>{label} · {fmt(r.ragas[key])}</Tag>)}</p>}
            <b>{Object.keys(r.matches).length} mã khớp trong 5 kết quả đầu mỗi nhóm</b>
            <ul>{Object.entries(r.matches).map(([id,name])=><li key={id}>{name} · {id}</li>)}</ul>
            {r.ragas?.llm_context_precision_with_reference===0 && Object.keys(r.matches).length>0 &&
              <p>Giám khảo chấm Context Precision bằng 0 dù có mã khớp. Hãy đối chiếu tên linh kiện trong đáp án với mã đã gắn.</p>}
            {[...r.errors,...r.issues].map((s,i)=><Tag color="gold" key={i}>{String(s)}</Tag>)}
            {r.mismatches.length>0&&<p>Trường chưa khớp · {r.mismatches.join(', ')}</p>}
            {r.unknown.length>0&&<><b>Cần kiểm tra tương thích</b><ul>{r.unknown.map((s,i)=><li key={i}>{s}</li>)}</ul></>}
          </div>}}
        columns={[{title:'Mã',dataIndex:'id',width:122},{title:'Câu hỏi',dataIndex:'question',render:v=>v.replaceAll('\n',' ')},
          {title:'Trước',dataIndex:'before',width:110,render:stage},{title:'Sau',dataIndex:'after',width:110,render:stage},
          {title:'P@'+k,width:80,render:(_,r)=>fmt(r.ir['P@'+k])},
          {title:'Ngân sách',width:135,render:(_,r)=>r.over_budget>0?
            <Tag color="red">+{r.over_budget.toLocaleString('vi-VN')} ₫</Tag> : r.budget?'Trong mức':'Chưa rõ'},
          {title:'Tham chiếu',width:136,filters:[{text:'Cần rà soát',value:true},{text:'Có cấu hình',value:false}],
            onFilter:(v,r)=>r.needs_review===v,render:(_,r)=>r.needs_review?<Tag color="gold">Cần rà soát</Tag>:'Có cấu hình'}]}/>
    </Card>
  </>;
}
