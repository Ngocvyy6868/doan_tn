import React from 'react';
import { Alert, Button, Card, Col, Progress, Row, Space, Table, Tabs, Tag, Typography } from 'antd';
import { DownloadOutlined } from '@ant-design/icons';
import baseline from '../../results/docker-pilot/tn2-nohyde-norerank.ragas.summary.json';
import baselineRows from '../../results/docker-pilot/tn2-nohyde-norerank.ragas.jsonl?raw';
import baselineExamples from '../../results/docker-pilot/tn2-nohyde-norerank.ragas.examples.json';
import combined from '../../results/docker-pilot/tn2-combined.ragas.summary.json';
import combinedRows from '../../results/docker-pilot/tn2-combined.ragas.jsonl?raw';
import combinedExamples from '../../results/docker-pilot/tn2-combined.ragas.examples.json';
import intent from '../../results/docker-pilot/tn2-grounded.ragas.summary.json';
import intentRows from '../../results/docker-pilot/tn2-grounded.ragas.jsonl?raw';
import intentExamples from '../../results/docker-pilot/tn2-grounded.ragas.examples.json';

const parseRows = raw => raw.trim().split(/\r?\n/).filter(Boolean).map(line => JSON.parse(line));
const runs = [
  {key: 'grounded', label: 'Sau cải tiến', report: intent, samples: parseRows(intentRows), examples: intentExamples},
  {key: 'combined', label: 'Trước cải tiến', report: combined, samples: parseRows(combinedRows), examples: combinedExamples},
  {key: 'nohyde-norerank', label: 'Không HyDE, không reranker', report: baseline, samples: parseRows(baselineRows), examples: baselineExamples},
];
const metrics = [
  ['llm_context_precision_with_reference', 'Context Precision', 'Các kết quả liên quan có đứng đầu danh sách truy xuất?'],
  ['context_recall', 'Context Recall', 'Dữ liệu truy xuất bao phủ bao nhiêu thông tin trong đáp án chuẩn?'],
  ['faithfulness', 'Faithfulness', 'Các nhận định trong câu trả lời có căn cứ trong ngữ cảnh?', 0.85],
  ['answer_relevancy', 'Answer Relevancy', 'Câu trả lời có đi đúng trọng tâm câu hỏi?', 0.80],
];
const groups = { vague: 'Cần làm rõ', complete: 'Tư vấn cấu hình', lookup: 'Tra cứu linh kiện' };
function Example({ example }) {
  return <Row gutter={[24,16]} style={{ whiteSpace: 'pre-line', padding: 12 }}>
    <Col xs={24} lg={10}>
      <Tag color="blue">Câu hỏi</Tag>
      <p>{example.user_input}</p>
      <Tag color="cyan">Đáp án tham chiếu</Tag>
      <p>{example.reference || 'Không có đáp án tham chiếu. Theo nhãn, chatbot cần hỏi thêm mục đích sử dụng.'}</p>
    </Col>
    <Col xs={24} lg={14}>
      <Tag>Phản hồi của chatbot</Tag>
      <p>{example.response.replaceAll('**', '')}</p>
    </Col>
  </Row>;
}
const score = value => Number.isFinite(value) ? value.toLocaleString('vi-VN', {
  minimumFractionDigits: 3, maximumFractionDigits: 3,
}) : '—';
const columns = [
  { title: 'Tình huống', dataIndex: 'group', render: (group, row) => <>
    <strong>{groups[group] || group}</strong><br/><Typography.Text type="secondary">{row.id}</Typography.Text>
  </> },
  ...metrics.map(([key, name]) => ({ title: name, dataIndex: key, align: 'right', render: score })),
];

function PairedScores({ samples }) {
  const previous = new Map(runs.find(run => run.key === 'combined').samples.map(row => [row.id, row]));
  const data = metrics.map(([key, name]) => {
    const pairs = samples.map(row => [previous.get(row.id)?.[key], row[key]])
      .filter(pair => pair.every(Number.isFinite));
    const avg = i => pairs.length ? pairs.reduce((sum, pair) => sum + pair[i], 0) / pairs.length : null;
    return { name, count: pairs.length, before: avg(0), after: avg(1) };
  });
  return <Card title="So sánh trên các mẫu cùng có điểm">
    <Table rowKey="name" dataSource={data} size="small" pagination={false} scroll={{x: 580}} columns={[
      {title: 'Chỉ số', dataIndex: 'name'},
      {title: 'Số cặp', dataIndex: 'count', align: 'right'},
      {title: 'Trước', dataIndex: 'before', align: 'right', render: score},
      {title: 'Sau', dataIndex: 'after', align: 'right', render: score},
      {title: 'Thay đổi', align: 'right', render: (_, row) => {
        if (!row.count) return '—';
        const delta = row.after - row.before;
        return <Tag color={delta > 0 ? 'green' : delta < 0 ? 'orange' : 'default'}>
          {delta > 0 ? '+' : ''}{score(delta)}
        </Tag>;
      }},
    ]}/>
    <Typography.Text type="secondary">Hai lượt dùng cùng bộ câu hỏi, danh mục và giám khảo.
      Câu cần hỏi thêm được loại khỏi so sánh vì lượt mới không đề xuất cấu hình.</Typography.Text>
  </Card>;
}

export default function RagasReport() {
  const [runKey, setRunKey] = React.useState('grounded');
  const { report, samples, examples } = runs.find(run => run.key === runKey);
  return <div style={{ display: 'grid', gap: 16, gridTemplateColumns: 'minmax(0, 1fr)' }}>
    <div className="content-title" style={{ flexWrap: 'wrap', gap: 12, margin: 0 }}>
      <div>
        <Typography.Title level={2}>Đánh giá RAGAS</Typography.Title>
        <Typography.Text type="secondary">TN2 · Đánh giá truy xuất và phản hồi của chatbot tư vấn PC</Typography.Text>
      </div>
      <Button icon={<DownloadOutlined/>} download={`tn2-${runKey}-ragas.json`}
        href={'data:application/json;charset=utf-8,' + encodeURIComponent(JSON.stringify({ ...report, samples }, null, 2))}>
        Tải báo cáo JSON
      </Button>
    </div>
    <Tabs activeKey={runKey} onChange={setRunKey} items={runs.map(({key, label, report}) =>
      ({ key, label: label + ' · ' + report.cases + ' mẫu' }))}/>
    <Card styles={{ body: { background: '#102747', color: 'white', borderRadius: 8 } }}>
      <Row align="middle" gutter={[24, 14]}>
        <Col xs={24} md={8}>
          Trung bình 4 chỉ số
          <div style={{ fontSize: 42, fontWeight: 700, fontVariantNumeric: 'tabular-nums' }}>{score(report.ragas_mean)}</div>
          <span style={{ color: '#bdd3f5' }}>Điểm tham khảo</span>
        </Col>
        <Col xs={24} md={16}>
          <Space wrap>
            <Tag color="blue">Thử nghiệm · {report.cases} mẫu</Tag>
            <span>{report.retrieval_samples} mẫu truy xuất</span>·<span>{report.generation_samples} mẫu sinh câu trả lời</span>
          </Space>
          <div style={{ marginTop: 16 }}>Chatbot <strong>{report.model}</strong></div>
          <div style={{ marginTop: 6 }}>Giám khảo <strong>{report.judge_model === 'tz-ragas-direct:8b' ? 'Qwen3-8B · Trả lời trực tiếp · 16.384 token' : report.judge_model}</strong></div>
          <div style={{ marginTop: 6 }}>HyDE <strong>{report.hyde === 'combined' ? 'kết hợp câu gốc' : 'tắt'}</strong> · Reranker <strong>{report.reranker ? 'bật' : 'tắt'}</strong></div>
        </Col>
      </Row>
    </Card>
    <Row gutter={[16,16]}>
      {metrics.map(([key, name, description, target], index) => {
        const value = report.metrics[key];
        const color = index < 2 ? '#1768f2' : '#087f75';
        return <Col xs={24} md={12} xxl={6} key={key}>
          <Card style={{ height: '100%' }}>
            <Space wrap>
              <Tag color={index < 2 ? 'blue' : 'cyan'}>{index < 2 ? 'Truy xuất' : 'Sinh câu trả lời'}</Tag>
              <Typography.Text type="secondary">{report.scored_samples[key]} mẫu có điểm</Typography.Text>
            </Space>
            <Typography.Title level={5} style={{ marginTop: 16 }}>{name}</Typography.Title>
            <Space wrap>
              <strong style={{ fontSize: 30, color }}>{score(value)}</strong>
              {target && <Tag color={!Number.isFinite(value) ? 'default' : value >= target ? 'green' : 'orange'}>
                Mục tiêu ≥ {score(target)}
              </Tag>}
            </Space>
            {Number.isFinite(value) && <Progress percent={Math.max(0, value * 100)} showInfo={false} strokeColor={color}/>}
            <Typography.Text type="secondary">{description}</Typography.Text>
          </Card>
        </Col>;
      })}
    </Row>
    {runKey === 'grounded' && <PairedScores samples={samples}/>}
    <Card title="Điểm từng tình huống">
      {runKey === 'grounded' && <Alert type="info" showIcon style={{ marginBottom: 16 }}
        title="4 tư vấn cấu hình · 4 tra cứu linh kiện · 1 câu hỏi bổ sung"
        description="Cả 4 đáp án tra cứu ghi tồn kho 10 sản phẩm. Danh mục tại thời điểm chạy ghi 30. Báo cáo giữ nguyên đáp án nháp để đối chiếu với lần trước."/>}
      {runKey === 'combined' && <Alert type="warning" showIcon style={{ marginBottom: 16 }}
        title="Chatbot đề xuất cấu hình ở cả 9 tình huống"
        description="Nhóm trong bảng thể hiện yêu cầu của người dùng. Có 4 yêu cầu tra cứu và 1 câu cần hỏi thêm. Câu này thiếu đáp án tham chiếu nên chỉ chấm phần sinh câu trả lời."/>}
      <Table key={runKey} rowKey="id" dataSource={samples} columns={columns} pagination={false} scroll={{ x: 820 }}
        expandable={{ expandRowByClick: true, rowExpandable: row => Boolean(examples[row.id]),
          expandedRowRender: row => <Example example={examples[row.id]}/> }}/>
      <Typography.Paragraph type="secondary" style={{ marginTop: 14, marginBottom: 0 }}>
        Chọn một dòng để đối chiếu câu trả lời với đáp án. Dấu — biểu thị mẫu không áp dụng hoặc không chấm được.
        Mỗi chỉ số chỉ tính trung bình trên các mẫu có điểm.
      </Typography.Paragraph>
    </Card>
    <Alert type="info" showIcon title="Kết quả thử nghiệm trên bộ câu hỏi có nhãn nháp"
        description="Bản 3 mẫu dùng danh mục và cấu hình giám khảo khác. Hai bản 9 mẫu đều bật HyDE và reranker khi tư vấn cấu hình. Với mã linh kiện khớp duy nhất, chatbot tra cứu trực tiếp trong danh mục."/>
  </div>;
}
