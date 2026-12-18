const normalize=value=>String(value??'').trim().toLocaleLowerCase('vi');
const tokens=value=>(Array.isArray(value)?value:[value]).flatMap(v=>String(v??'').split(/[,;\n]/)).map(normalize).filter(Boolean);
const fields=new Map(Object.entries({
 'Socket':'socket','Thế hệ RAM hỗ trợ':'ram_type','Thế hệ RAM':'ram_type',
 'Số khe RAM':'ram_slots','Kích thước':'form_factor','Kích thước hỗ trợ':'supported_mb'
}).map(([label,key])=>[normalize(label),key]));
const socketRam={AM4:'DDR4',AM5:'DDR5',LGA1200:'DDR4',LGA1700:'DDR4, DDR5',LGA1851:'DDR5',
 STR5:'DDR5',SWRX8:'DDR4',LGA4677:'DDR5'};
function attribute(product,name){
 const label=normalize(name),key=fields.get(label);
 const manual=product.attributes?.find(item=>normalize(item.name)===label&&tokens(item.value).length);
 if(!key)return manual;
 let value=manual?.value??product.specs?.[key];
 if(key==='socket'&&value!=null)value=String(value).toUpperCase().replace(/[\s-]/g,'').replace(/^FCLGA/,'LGA').replace(/^(\d{4})$/,'LGA$1');
 if(key==='ram_type'){
  if(!tokens(value).length&&product.cat==='CPU')value=socketRam[attribute(product,'Socket')?.value];
  if(typeof value==='string')value=value.replaceAll('/',',');
 }
 if(key==='form_factor'||key==='supported_mb'){
  value=tokens(value).map(v=>{
   const compact=v.replace(/[\s-]/g,'');
   return ({matx:'microatx',itx:'miniitx',extendedatx:'eatx'})[compact]??compact;
  });
 }
 return {value,unit:manual?.unit};
}
export function checkCompatibility(products,rules){
 return rules.filter(rule=>rule.active).flatMap(rule=>{
  const source=products.find(p=>p.cat===rule.source_category),target=products.find(p=>p.cat===rule.target_category);
  if(!source||!target)return [];
  const left=attribute(source,rule.source_attribute),right=attribute(target,rule.target_attribute);
  const result={rule:rule.name,pair:`${source.name} / ${target.name}`};
  if(!tokens(left?.value).length||!tokens(right?.value).length)return [{...result,status:'unknown',message:'Thiếu thông số để kiểm tra.'}];
  let valid;
  if(rule.operator==='equal')valid=normalize(left.value)===normalize(right.value);
  else if(rule.operator==='overlap')valid=tokens(left.value).some(value=>tokens(right.value).includes(value));
  else if(rule.operator==='gte'||rule.operator==='lte'){
   const a=Number(left.value),b=Number(right.value);
   if(!Number.isFinite(a)||!Number.isFinite(b)||normalize(left.unit)!==normalize(right.unit))return [{...result,status:'unknown',message:'Thông số phải là số và cùng đơn vị.'}];
   valid=rule.operator==='gte'?a>=b:a<=b;
  }else return [{...result,status:'unknown',message:'Phép so sánh không được hỗ trợ.'}];
  return [{...result,status:valid?'pass':'fail',message:`${rule.source_attribute}: ${left.value} ${left.unit||''} / ${rule.target_attribute}: ${right.value} ${right.unit||''}`}];
 });
}

const POWER_MARGIN=1.2;
export function estimatedWattage(product){
 return productWattage(product)??(['Mainboard','RAM','SSD','HDD','Case'].includes(product.cat)?DEFAULT_TDP_BY_CATEGORY[product.cat]:null);
}
const wattageOf=product=>estimatedWattage(product)??0;

export function estimatePsuRequirement(products){
 const psu=products.find(p=>p.cat==='Nguồn'),others=products.filter(p=>p.cat!=='Nguồn');
 const sum=others.reduce((total,p)=>total+wattageOf(p)*(p.quantity??1),0),required=Math.ceil(sum*POWER_MARGIN);
 if(!sum)return{sum,required:0,psuWattage:psu?wattageOf(psu):null,status:'empty'};
 if(!psu)return{sum,required,psuWattage:null,status:'suggest'};
 const psuWattage=wattageOf(psu);
 if(!psuWattage)return{sum,required,psuWattage:null,status:'unknown'};
 return{sum,required,psuWattage,status:psuWattage>=required?'pass':'fail'};
}

export function checkRamSlots(products){
 const board=products.find(p=>p.cat==='Mainboard'),ram=products.filter(p=>p.cat==='RAM');
 if(!board||!ram.length)return [];
 const integer=value=>/^\d+$/.test(String(value??'').trim())&&Number.isSafeInteger(Number(value))&&Number(value)>0?Number(value):null;
 const slots=integer(attribute(board,'Số khe RAM')?.value);
 const counts=ram.map(p=>integer(p.quantity??1)*integer(p.specs?.modules??1));
 const result={rule:'Số khe RAM',pair:`${board.name} / RAM`};
 if(!slots||counts.some(count=>!Number.isSafeInteger(count)||count<=0))return [{...result,status:'unknown',message:'Cần nhập Số khe RAM của mainboard và số lượng RAM bằng số nguyên dương để kiểm tra.'}];
 const format=p=>normalize(p.specs?.ram_form_factor||'DIMM').replace(/[\s-]/g,'');
 if(ram.some(p=>format(p)!==format(board)))return [{...result,status:'fail',message:'Loại khe RAM không phù hợp với mainboard (DIMM / SO-DIMM).'}];
 const max=Number(board.specs?.max_ram_gb);
 const capacity=ram.reduce((sum,p)=>sum+Number(p.specs?.capacity_gb)*(p.quantity??1),0);
 if(max>0&&capacity>max)return [{...result,status:'fail',message:`Dung lượng RAM ${capacity} GB vượt giới hạn ${max} GB của mainboard.`}];
 const total=counts.reduce((sum,count)=>sum+count,0);
 return [{...result,status:total>slots?'fail':'pass',message:total>slots?`Đã chọn ${total} thanh RAM nhưng mainboard chỉ hỗ trợ ${slots} khe RAM. Hãy giảm số lượng RAM hoặc đổi mainboard.`:`Đã sử dụng ${total}/${slots} khe RAM.`}];
}

// Mức tiêu thụ (W) điển hình, dùng để điền sẵn TDP khi tạo sản phẩm mới trong admin.
export const DEFAULT_TDP_BY_CATEGORY={CPU:65,Mainboard:50,RAM:5,SSD:7,HDD:8,Case:10,'Tản nhiệt':10};

export function productWattage(product){
 const isPsu=product.cat==='Nguồn',spec=attribute(product,isPsu?'Công suất':'TDP');
 // Dữ liệu import chỉ có specs.watt / specs.tdp_w; specs.tdp_w của tản nhiệt là khả năng tản, không phải điện tiêu thụ.
 const fallback=isPsu?product.specs?.watt:product.cat!=='Tản nhiệt'?product.specs?.tdp_w:undefined;
 if(!String(spec?.value??'').trim())return fallback==null||fallback===''?null:productWattage({cat:product.cat,attributes:[{name:isPsu?'Công suất':'TDP',value:fallback}]});
 if(spec?.unit&&normalize(spec.unit)!=='w')return null;
 const raw=String(spec?.value??'').trim();
 if(!/^\d+(?:[.,]\d+)?\s*(?:w)?$/i.test(raw))return null;
 const value=Number(raw.replace(/\s*w$/i,'').replace(',','.'));
 return Number.isFinite(value)?value:null;
}

export function isCompatibleCandidate(candidate,selected,rules){
 if(candidate.cat==='RAM'&&!selected.some(p=>p.cat==='Mainboard')&&normalize(candidate.specs?.ram_form_factor).replace(/[\s-]/g,'')==='sodimm')return false;
 const previous=selected.find(product=>product.cat===candidate.cat);
 const next=[...selected.filter(product=>product.cat!==candidate.cat),{...candidate,quantity:previous?.quantity??1}];
 const related=rules.filter(rule=>rule.source_category===candidate.cat||rule.target_category===candidate.cat);
 const checks=checkCompatibility(next,related);
 if(['RAM','Mainboard'].includes(candidate.cat))checks.push(...checkRamSlots(next));
 if(!checks.every(check=>check.status==='pass'))return false;
 if(next.some(product=>product.cat==='Nguồn')&&next.some(product=>product.cat!=='Nguồn')){
  if(next.some(product=>estimatedWattage(product)===null))return false;
  if(estimatePsuRequirement(next).status!=='pass')return false;
 }
 return true;
}
