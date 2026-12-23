import React, {useEffect, useState} from 'react';
import {Alert, Button, Input, Modal, Select, Space, Table, message} from 'antd';
import {Review} from './PilotReport.jsx';

const endpoint = (import.meta.env.VITE_API_BASE_URL || 'http://localhost:8000/api')+'/admin/support-cases/';
const sources = {manual:'Nhập tay', legacy:'Hệ thống cũ', sheet:'Google Sheets', history:'Lịch sử chat', example:'Mẫu minh họa'};
const names = {product_lookup:'Tra cứu', price_lookup:'Hỏi giá', stock_lookup:'Tồn kho', build_pc:'Dựng PC',
  clarification:'Hỏi thêm',compare:'So sánh',compatibility:'Tương thích',upgrade:'Nâng cấp',out_of_scope:'Ngoài phạm vi',other:'Khác'};
const examples = [
  ['Bên mình có bán CPU Xeon không?', 'product_lookup'],
  ['SSD NVMe 2TB còn hàng không?', 'stock_lookup'],
  ['Giá RAM DDR5 32GB bao nhiêu?', 'price_lookup'],
  ['Máy em đang dùng main B450, có lắp được RAM DDR5 không?', 'compatibility'],
  ['Em muốn nâng cấp máy dựng phim, cần gửi những thông số nào?', 'upgrade'],
  ['So sánh RTX 4060 và RTX 4060 Ti giúp mình.', 'compare'],
  ['Tư vấn PC 25 triệu để dựng video, chưa gồm màn hình và Windows.', 'build_pc'],
  ['Mình muốn lắp máy chơi game.', 'clarification'],
  ['Đơn của tôi giao thiếu dây nguồn, cần liên hệ ai?', 'other'],
  ['Máy không lên hình sau khi thay RAM, shop hỗ trợ kiểm tra được không?', 'other'],
].map(([question,intent])=>({question,intent,source:'example',reference:''}));
const blank = {question:'',reference:'',source:'manual',intent:'other'};
const options = obj=>Object.entries(obj).map(([value,label])=>({value,label}));
const col = (title,dataIndex,render)=>({title,dataIndex,render});
const questionCell = () => ({style:{width:'auto'}});
const questionCol = {
  ...col('Câu hỏi','question',v=><div style={{whiteSpace:'pre-wrap',overflowWrap:'anywhere'}}>{v}</div>),
  onHeaderCell:questionCell, onCell:questionCell,
};
function download(name,text) {
  const link=document.createElement('a');
  link.href=URL.createObjectURL(new Blob([text],{type:'text/plain;charset=utf-8'}));
  link.download=name;
  link.click();
  setTimeout(()=>URL.revokeObjectURL(link.href),1000);
}

export default function SupportCases(){
  const [msg,context]=message.useMessage();
  const [rows,setRows]=useState([]), [csrf,setCsrf]=useState('');
  const [draft,setDraft]=useState(null), [panel,setPanel]=useState('');
  const [sheet,setSheet]=useState(''), [preview,setPreview]=useState([]), [history,setHistory]=useState([]);
  const [mode,setMode]=useState('paste');
  const [busy,setBusy]=useState(false);
  async function api(data,query=''){
    const response=await fetch(endpoint+query,{credentials:'include',cache:'no-store',
      ...(data?{method:'POST',headers:{'Content-Type':'application/json','X-CSRFToken':csrf},body:JSON.stringify(data)}:{})});
    const result=await response.json().catch(()=>null);
    if (!response.ok || !result) throw new Error(result?.message||'Không kết nối được kho câu hỏi. Hãy tải lại trang.');
    return result;
  }
  async function run(fn){
    setBusy(true);
    try {await fn()} catch(e){msg.error(e.message)} finally {setBusy(false)}
  }
  async function refresh(){
    const data=await api();
    setRows(data.results);
    setCsrf(data.csrf);
  }
  useEffect(()=>{run(refresh)},[]);
  const close=()=>{setDraft(null);setPanel('');setPreview([]);setSheet('');setMode('paste');setHistory([])};
  function save(items){
    run(async()=>{
      const update=draft?.id?{id:draft.id,updated_at:draft.updated_at}:{};
      const {saved,skipped}=await api({items,...update});
      msg.success('Đã lưu '+saved+' câu · Bỏ qua '+skipped+' câu trùng');
      close();
      await refresh();
    });
  }
  function browse(q=''){
    setPanel('history');
    run(async()=>setHistory((await api(null,'?history='+encodeURIComponent(q))).results));
  }
  function edit(row){setDraft({...row});setPanel('edit')}
  const fresh=preview.filter(r=>!r.duplicate);
  const buttons = <Space wrap>
    <Button type="primary" onClick={()=>edit(blank)}>+ Thêm câu hỏi</Button>
    <Button onClick={()=>browse()}>Lịch sử chat</Button>
    <Button onClick={()=>setPanel('sheet')}>Nhập Google Sheets / CSV</Button>
    <Button onClick={()=>setPanel('examples')}>10 câu mẫu</Button>
  </Space>;
  return <>
    {context}
    {csrf?<Review support={rows} editSupport={edit} sources={sources} names={names} buttons={buttons}/>
      :<Button loading={busy} onClick={()=>run(refresh)}>Tải lại kho</Button>}
    <Modal open={!!panel} onCancel={close} width={850} footer={null} destroyOnHidden
      title={{edit:draft?.id?'Sửa và duyệt câu hỏi':'Thêm câu hỏi',history:'Chọn câu từ lịch sử chat',sheet:'Nhập Google Sheets / CSV',examples:'10 tình huống minh họa'}[panel]}>
      {panel==='edit'&&draft&&<Space orientation="vertical" style={{width:'100%'}}>
        <Space wrap>
          <Select aria-label="Nguồn" style={{width:180}} options={options(sources)} value={draft.source} onChange={source=>setDraft({...draft,source})}/>
          <Select aria-label="Ý định" style={{width:180}} options={options(names)} value={draft.intent} onChange={intent=>setDraft({...draft,intent})}/>
        </Space>
        Câu hỏi của khách
        <Input.TextArea rows={4} maxLength={2000} value={draft.question} onChange={e=>setDraft({...draft,question:e.target.value})}/>
        Đáp án tham chiếu
        <Input.TextArea rows={5} maxLength={8000} value={draft.reference} placeholder="Có thể bổ sung sau khi lưu nháp" onChange={e=>setDraft({...draft,reference:e.target.value})}/>
        <Space>
          <Button type="primary" loading={busy} disabled={!draft.question.trim()} onClick={()=>save([draft])}>
            {draft.reference.trim()?'Lưu và duyệt':'Lưu chờ duyệt'}
          </Button>
        </Space>
      </Space>}
      {panel==='history'&&<>
        <Input.Search placeholder="Tìm trong lịch sử · tối đa 50 câu gần nhất" onSearch={browse}/>
        <Table style={{marginTop:12}} size="middle" tableLayout="fixed" scroll={{y:'55vh'}}
          loading={busy} rowKey="id" dataSource={history} pagination={{size:'small',showSizeChanger:false}}
          columns={[
            {...questionCol,render:(value,r)=><>
              {questionCol.render(value)}
              <div style={{marginTop:4,fontSize:12,color:'#64748b'}}>{new Date(r.created).toLocaleString('vi-VN')}</div>
            </>},
            {title:'Thao tác',key:'choose',width:96,align:'center',render:(_,r)=>
              <Button onClick={()=>edit({...blank,question:r.question,source:'history'})}>Chọn</Button>},
          ]}/>
      </>}
      {panel==='examples'&&<>
        <p>Các câu gợi ý để chỉnh sửa, chưa được xác nhận là yêu cầu thực tế của khách.</p>
        <Button type="primary" loading={busy} onClick={()=>save(examples)}>Thêm cả 10 vào danh sách chờ duyệt</Button>
        <Table rowKey="question" dataSource={examples} pagination={false} columns={[questionCol,col('','intent',(_,r)=><Button onClick={()=>edit(r)}>Dùng mẫu</Button>)]}/>
      </>}
      {panel==='sheet'&&<Space orientation="vertical" style={{width:'100%'}}>
        <p>Sao chép vùng ô từ Google Sheets rồi dán bên dưới, hoặc chọn tệp CSV UTF-8. Mỗi hàng gồm câu hỏi, đáp án và mã ý định theo thứ tự. Hai cột cuối có thể bỏ trống. Tối đa 500 hàng.</p>
        <Button onClick={()=>download('mau-cau-hoi.csv','\uFEFFquestion,reference,intent\r\n'+examples.map(r=>'"'+r.question+'",,'+r.intent).join('\r\n'))}>Tải CSV mẫu</Button>
        <small>Mã ý định gồm {Object.keys(names).join(', ')}</small>
        <input type="file" accept=".csv,.tsv,.txt" onChange={e=>{
          const file=e.target.files[0];
          if(file)run(async()=>{setPreview([]);setSheet('');if(file.size>2000000)throw new Error('Tệp quá lớn');setMode(file.name.endsWith('.csv')?'auto':'paste');setSheet(await file.text())});
        }}/>
        <Input.TextArea rows={5} value={sheet} onChange={e=>{setPreview([]);setSheet(e.target.value)}} placeholder="Dán dữ liệu đã sao chép từ Google Sheets"/>
        <Space wrap>
          <Select style={{width:235}} value={mode} options={options({paste:'Ô Google Sheets / TSV',auto:'CSV tự nhận dấu phân cách'})}
            onChange={v=>{setPreview([]);setMode(v)}}/>
          <Button loading={busy} disabled={!sheet.trim()} onClick={()=>run(async()=>setPreview((await api({sheet,mode})).results))}>Xem trước</Button>
        </Space>
        {!!preview.length&&<>
          <Button type="primary" loading={busy} disabled={!fresh.length} onClick={()=>save(fresh)}>Lưu {fresh.length} câu mới · bỏ qua {preview.length-fresh.length} câu trùng</Button>
          <Table rowKey="index" dataSource={preview.map((r,index)=>({...r,index}))} columns={[questionCol,col('Đáp án','reference'),col('Ý định','intent',i=>names[i]),col('Khi lưu','duplicate',(v,r)=>v?'Bỏ qua câu trùng':r.approved?'Đã duyệt':'Chờ duyệt')]}/>
        </>}
      </Space>}
    </Modal>
  </>;
}
