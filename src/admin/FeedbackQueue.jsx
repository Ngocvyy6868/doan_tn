import React,{useEffect,useState} from 'react';
import {Alert,Button,Card,Input,Modal,Space,Table,Tag,message} from 'antd';

const endpoint=(import.meta.env.VITE_API_BASE_URL||'http://localhost:8000/api')+'/admin/chat-feedback/';
const filters={pending:'👎 Cần xử lý',closed:'Đã xử lý',positive:'👍 Hữu ích'};
const block={whiteSpace:'pre-wrap',overflowWrap:'anywhere'};

export default function FeedbackQueue(){
  const [status,setStatus]=useState('pending'),[page,setPage]=useState(1);
  const [data,setData]=useState({results:[],counts:{}}),[refresh,setRefresh]=useState(0);
  const [draft,setDraft]=useState(null),[conflict,setConflict]=useState(null);
  const [loading,setLoading]=useState(false),[saving,setSaving]=useState(false);
  const [msg,context]=message.useMessage();
  useEffect(()=>{
    const controller=new AbortController();
    setLoading(true);
    fetch(endpoint+'?status='+status+'&page='+page,{credentials:'include',signal:controller.signal})
      .then(r=>r.ok?r.json():Promise.reject()).then(result=>{if(!controller.signal.aborted)setData(result)})
      .catch(()=>{if(!controller.signal.aborted)msg.error('Không tải được phản hồi.')})
      .finally(()=>{if(!controller.signal.aborted)setLoading(false)});
    return ()=>controller.abort();
  },[status,page,refresh,msg]);
  async function resolve(action){
    setSaving(true);
    try{
      const res=await fetch(endpoint,{method:'POST',credentials:'include',
        headers:{'Content-Type':'application/json','X-CSRFToken':data.csrf},
        body:JSON.stringify({id:draft.id,revision:draft.revision,question:draft.question,
          reference:draft.reference,action,replace_version:conflict?.version})});
      const result=await res.json();
      if(result.version){setConflict(result);return}
      if(!res.ok)throw Error(result.message||'Không lưu được.');
      msg.success(action==='publish'?'Đã duyệt và lưu vào kho câu hỏi.':'Đã đóng phản hồi.');
      setDraft(null);setRefresh(n=>n+1);
    }catch(e){msg.error(e.message)}finally{setSaving(false)}
  }
  return <Card title="Phản hồi chatbot" extra={<Button onClick={()=>setRefresh(n=>n+1)}>Tải lại</Button>}>
    {context}
    <Space wrap style={{marginBottom:16}}>
      {Object.entries(filters).map(([key,label])=><Button key={key} type={status===key?'primary':'default'}
        disabled={loading} onClick={()=>{setPage(1);setStatus(key)}}>{label} · {data.counts[key]??0}</Button>)}
    </Space>
    <Table loading={loading} rowKey="id" tableLayout="fixed" scroll={{x:850}} dataSource={loading?[]:data.results}
      pagination={{current:data.page||1,pageSize:10,total:data.counts[status]||0,showSizeChanger:false,onChange:setPage}}
      columns={[
        {title:'Thời gian',dataIndex:'updated',width:150,render:v=>new Date(v).toLocaleString('vi-VN')},
        {title:'Câu hỏi',dataIndex:'question',render:v=><div style={block}>{v}</div>},
        {title:'Ý kiến khách',dataIndex:'note',render:v=><div style={block}>{v||'—'}</div>},
        {title:'Nguồn',dataIndex:'method',width:145,render:v=><Tag>{({exact:'Trùng khớp',alias:'Đồng nghĩa',semantic:'Ngữ nghĩa'})[v]||'Tư vấn'}</Tag>},
        {title:'Thao tác',width:120,render:(_,r)=><Button onClick={()=>{setConflict(null);setDraft({...r,reference:''})}}>{status==='pending'?'Xử lý':'Chi tiết'}</Button>}
      ]}/>
    <Modal width={760} open={!!draft} title="Chi tiết phản hồi" footer={null} onCancel={()=>setDraft(null)}>
      {draft&&<>
        <b>Câu hỏi ban đầu</b><p style={block}>{data.results.find(v=>v.id===draft.id)?.question}</p>
        <b>Chatbot đã trả lời</b><p style={{...block,maxHeight:210,overflow:'auto'}}>{draft.answer}</p>
        <b>Góp ý</b><p style={block}>{draft.note||'Không có ghi chú'}</p>
        {draft.correction&&<><b>Đáp án trong kho</b><p style={block}>{draft.correction}</p></>}
        {status==='pending'&&<Space orientation="vertical" style={{width:'100%'}}>
          <Alert type="info" showIcon title="Chỉ duyệt câu trả lời có thể dùng chung cho khách khác."
            description="Xóa thông tin cá nhân, viết rõ ngữ cảnh và tránh giá hay tồn kho cố định. Nếu không cần bổ sung kiến thức, hãy đóng phản hồi."/>
          Câu hỏi dùng chung
          <Input.TextArea rows={2} maxLength={2000} value={draft.question} onChange={e=>{setConflict(null);setDraft({...draft,question:e.target.value})}}/>
          Đáp án đã kiểm tra
          <Input.TextArea rows={5} maxLength={8000} value={draft.reference} onChange={e=>setDraft({...draft,reference:e.target.value})}/>
          {conflict&&<Alert type="warning" title={conflict.message} description={<div style={block}>{conflict.previous}</div>}/>}
          <Space wrap>
            <Button disabled={saving} onClick={()=>resolve('close')}>Đóng, không thêm vào kho</Button>
            <Button type="primary" loading={saving} disabled={!draft.question.trim()||!draft.reference.trim()}
              onClick={()=>resolve('publish')}>{conflict?'Thay thế và duyệt':'Lưu vào kho và duyệt'}</Button>
          </Space>
        </Space>}
      </>}
    </Modal>
  </Card>;
}
