import test from 'node:test';
import assert from 'node:assert/strict';
import {isCompatibleCandidate,productWattage} from '../src/lib/compatibility.mjs';
const rule={active:true,name:'Socket',source_category:'CPU',target_category:'Mainboard',source_attribute:'Socket',target_attribute:'Socket',operator:'equal'};
test('7800X3D with only TDP in attributes can complete a build using imported specs',()=>{
 const cpu={cat:'CPU',attributes:[{name:'TDP',value:120}],specs:{socket:'AM5'}};
 const board={cat:'Mainboard',specs:{socket:'AM5',ram_type:'DDR5',ram_slots:4,form_factor:'Micro ATX'}};
 const rules=[rule,...['CPU','Mainboard'].map(source_category=>({active:true,source_category,target_category:'RAM',source_attribute:'Thế hệ RAM hỗ trợ',target_attribute:'Thế hệ RAM',operator:'overlap'})),
  {active:true,source_category:'Mainboard',target_category:'Case',source_attribute:'Kích thước',target_attribute:'Kích thước hỗ trợ',operator:'overlap'}];
 const selected=[cpu];
 const accepts=p=>isCompatibleCandidate(p,selected,rules);
 assert.equal(accepts(board),true);
 assert.equal(accepts({...board,specs:{socket:'AM4'}}),false);
 assert.equal(accepts({cat:'RAM',specs:{ram_type:'DDR4'}}),false);
 selected.push(board);
 const ram={cat:'RAM',specs:{ram_type:'DDR5',modules:2}};
 assert.equal(accepts(ram),true);
 assert.equal(accepts({...ram,specs:{...ram.specs,ram_form_factor:'SO-DIMM'}}),false);
 assert.equal(accepts({...ram,specs:{...ram.specs,modules:8}}),false);
 selected.push(ram,{cat:'VGA',specs:{tdp_w:300}},{cat:'SSD'});
 assert.equal(accepts({cat:'Nguồn',specs:{watt:550}}),false);
 selected.push({cat:'Nguồn',specs:{watt:750}});
 assert.equal(accepts({cat:'Case',specs:{supported_mb:['ATX','mATX']}}),true);
 assert.equal(accepts({cat:'Case',specs:{supported_mb:['Mini-ITX']}}),false);
});
const item=(cat,socket,power)=>({cat,name:cat,attributes:[{name:'Socket',value:socket},{name:cat==='Nguồn'?'Công suất':'TDP',value:power}]});
test('filter accepts matching sockets and hides mismatches or missing data',()=>{
 const selected=[item('CPU','AM5',100)];
 assert.equal(isCompatibleCandidate(item('Mainboard','AM5',50),selected,[rule]),true);
 assert.equal(isCompatibleCandidate(item('Mainboard','AM4',50),selected,[rule]),false);
 assert.equal(isCompatibleCandidate(item('Mainboard','',50),selected,[rule]),false);
});
test('replacement removes previous product in same category',()=>{
 assert.equal(isCompatibleCandidate(item('CPU','AM5',100),[item('CPU','AM4',100),item('Mainboard','AM5',50)],[rule]),true);
});
test('filter checks RAM quantities and PSU reserve',()=>{
 const board={...item('Mainboard','',50),attributes:[{name:'Số khe RAM',value:'2'}]};
 assert.equal(isCompatibleCandidate(item('RAM','',10),[board,{...item('RAM','',10),quantity:3}],[]),false);
 assert.equal(isCompatibleCandidate(item('Nguồn','',100),[item('CPU','',100)],[]),false);
 assert.equal(isCompatibleCandidate(item('Nguồn','',120),[item('CPU','',100)],[]),true);
});
test('power distinguishes unknown from genuine zero',()=>{
 assert.equal(productWattage(item('Case','','')),null);
 assert.equal(productWattage(item('Case','',0)),0);
 assert.equal(productWattage(item('CPU','',-20)),null);
});


test('TDP accepts watts and ignores unrelated power attributes',()=>{
 for(const value of [125,'125','125 W','125w'])assert.equal(productWattage(item('CPU','',value)),125);
 assert.equal(productWattage({cat:'CPU',attributes:[{name:' tdp ',value:'65,5',unit:'W'},{name:'Công suất',value:999}]}),65.5);
 assert.equal(productWattage({cat:'CPU',attributes:[{name:'Công suất',value:125}]}),null);
 assert.equal(productWattage({cat:'CPU',attributes:[{name:'TDP',value:125,unit:'kW'}]}),null);
 for(const value of ['unknown','-10','65-125 W',''])assert.equal(productWattage(item('CPU','',value)),null);
 assert.equal(productWattage({cat:'Nguồn',attributes:[{name:'Công suất',value:'750 W'},{name:'TDP',value:10}]}),750);
});
