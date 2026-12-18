import React, {useEffect, useState, useSyncExternalStore} from 'react';
import './personalization.css';

const endpoint = (import.meta.env.VITE_API_BASE_URL || 'http://localhost:8000/api') + '/account/personalization/';
let settings = null;
const listeners = new Set();
function update(next) {
  settings = next;
  listeners.forEach(fn => fn());
}
function subscribe(fn) {
  listeners.add(fn);
  return () => listeners.delete(fn);
}
const snapshot = () => settings;
export function usePersonalization() {
  return useSyncExternalStore(subscribe, snapshot);
}

async function load() {
  try {
    const response = await fetch(endpoint, {credentials:'include', cache:'no-store'});
    update(response.ok ? await response.json() : null);
  } catch { update(null); }
}

function submit(method, data) {
  return fetch(endpoint, {method, credentials:'include', keepalive:true,
    headers:{'Content-Type':'application/json', 'X-CSRFToken':settings.csrf_token},
    body:JSON.stringify(data)});
}
export function track(type, data) {
  if (!settings?.enabled) return;
  submit('POST', {type, ...data}).catch(() => {});
}

export function useShoppingActivity(account) {
  const preference = usePersonalization();
  useEffect(() => {
    if (!account) return;
    load();
    const refresh = event => { if (event.persisted) load(); };
    window.addEventListener('pageshow', refresh);
    return () => window.removeEventListener('pageshow', refresh);
  }, [account]);
  useEffect(() => {
    if (!preference?.enabled) return;
    const [, route, id] = location.pathname.split('/');
    const category = route === 'collections' ? id : route;
    if (['cpu','ram','mainboard','ssd','vga','case','nguon','pc-gaming','monitor','laptop','accessories'].includes(category)) {
      track('CATEGORY_VIEW', {category});
    }
    if (route !== 'product' || !id) return;
    const ids = [decodeURIComponent(id)];
    track('PRODUCT_VIEW', {ids});
    let start = document.hidden ? null : performance.now();
    let remaining = 1800;
    const flush = () => {
      if (start === null) return;
      const seconds = Math.min(remaining, Math.floor((performance.now()-start)/1000));
      start = null;
      if (seconds > 0) track('VIEW_TIME', {ids, seconds});
      remaining -= seconds;
    };
    const visibility = () => {
      if (document.hidden) flush();
      else start = performance.now();
    };
    document.addEventListener('visibilitychange', visibility);
    window.addEventListener('pagehide', flush);
    return () => {
      document.removeEventListener('visibilitychange', visibility);
      window.removeEventListener('pagehide', flush);
      flush();
    };
  }, [preference?.enabled]);
}

export default function Personalization() {
  const preference = usePersonalization();
  const [busy, setBusy] = useState(false);
  const [notice, setNotice] = useState('');
  async function toggle() {
    setBusy(true);
    setNotice('');
    try {
      if (!preference) { await load(); return; }
      const response = await submit('PUT', {enabled:!preference.enabled});
      if (!response.ok) throw Error();
      const {enabled} = await response.json();
      update({...preference, enabled});
      setNotice(enabled ? 'Đã bật cá nhân hóa.' : 'Đã tắt và xóa lịch sử hành vi.');
    } catch { setNotice('Chưa lưu được. Vui lòng tải lại trang và thử lại.'); }
    finally { setBusy(false); }
  }
  return <section id="personalization" className="tz-preferences">
    <h2>Cá nhân hóa tư vấn PC</h2>
    <p>Khi bật, TechZone lưu tối đa 150 hoạt động gần nhất trong hồ sơ khách hàng, gồm sản phẩm và danh mục đã xem, thời gian xem, sản phẩm tìm thấy và thêm vào giỏ. Trợ lý dùng hoạt động và đơn đã giao trong 30 ngày gần đây để gợi ý linh kiện.</p>
    <p>Tắt để xóa lịch sử hành vi. Đơn hàng và hội thoại đã lưu vẫn được giữ.</p>
    <button type="button" disabled={busy} onClick={toggle}>{busy ? 'Đang xử lý…' : !preference ? 'Tải cài đặt' : preference.enabled ? 'Tắt và xóa lịch sử hành vi' : 'Bật cá nhân hóa'}</button>
    <span role="status">{notice}</span>
  </section>;
}
