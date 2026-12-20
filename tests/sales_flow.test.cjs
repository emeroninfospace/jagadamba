const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
const handlers = {};
const pending = [];
const context = vm.createContext({console, Promise, WeakMap, Map, Set, setImmediate,
	flt: (value, digits) => digits == null ? Number(value || 0) : Number(Number(value || 0).toFixed(digits)), precision: () => 2, __: (value, args = []) => value.replace(/{(\d+)}/g, (_, i) => args[i]),
	setTimeout: () => {},
	frappe: {
		provide: ns => { let o = context; for (const k of ns.split('.')) o = (o[k] = o[k] || {}); },
		call: async ({args}) => ({message: {
			enable_estimation: args.type_name === 'Oil & Gas' ? 1 : 0,
			show_additional_items: args.type_name === 'Trailers' ? 1 : 0,
		}}),
		db: {get_value: (...args) => new Promise(resolve => pending.push({args, resolve}))},
		ui: {form: {on: (doctype, events) => {
			for (const [name, handler] of Object.entries(events)) {
				(handlers[`${doctype}.${name}`] ||= []).push(handler);
			}
		}, off: (doctype, name) => { handlers[`${doctype}.${name}`] = []; }}},
	},
});
// ERPNext's own BOM Creator script runs before ours and registers its dialog.
handlers['BOM Creator.make_new_entry'] = [() => { throw new Error("ERPNext's dialog should be replaced"); }];
handlers['BOM Creator.create_multi_level_bom'] = [() => { throw new Error("ERPNext's stale-copy call should be replaced"); }];
for (const file of ['sales_flow', 'lead', 'opportunity', 'quotation', 'sales_order', 'prospect', 'purchase_order', 'item', 'bom', 'bom_creator', 'dashboard_motion']) {
	vm.runInContext(fs.readFileSync(`jagadamba/public/js/${file}.js`, 'utf8'), context);
}
function form(doctype, data, isNew=true) {
	const frm = {doc:{doctype, docstatus:0, custom_enable_estimation: data.custom_types === "Oil & Gas" ? 1 : 0, ...data}, writes:[], is_new:()=>isNew,
		set_query:()=>{},get_field:()=>null,add_custom_button:()=>{},refresh_fields:()=>{},refresh_field:()=>{},set_df_property:()=>{},toggle_reqd:()=>{},
		async set_value(field, value) {
			const values = typeof field === 'string' ? {[field]:value} : field;
			this.writes.push({...values});
			for (const [key, next] of Object.entries(values)) {
				if (this.doc[key] === next) continue;
				this.doc[key]=next;
				for (const handler of handlers[`${doctype}.${key}`] || []) await handler(this);
			}
		},
	};
	return frm;
}
const flow=context.jagadamba.sales_flow;
const options={doctype:'Lead',link_field:'party_name',fields:{custom_types:'custom_types',custom_vehicle_type:'custom_vehicle_type',custom_finished_item:'oil_gas_item'}};
const resolveNext = data => pending.shift().resolve({message:data});
let passed=0;
async function test(name, fn) { await fn(); assert.equal(pending.length,0,`${name}: pending requests`);passed++; }
(async()=>{
	await test('mapped type does not clear mapped item',async()=>{
		const frm=form('Opportunity',{party_name:'L1',opportunity_from:'Lead'});
		const task=flow.copy_from_source(frm,options);resolveNext({custom_types:'Oil & Gas',oil_gas_item:'PIPE'});await task;
		assert.equal(frm.doc.custom_finished_item,'PIPE');
		await frm.set_value('custom_types','Trading');assert.equal(frm.doc.custom_finished_item,'');
	});
	await test('late old source ignored',async()=>{
		const frm=form('Opportunity',{party_name:'L1'});
		const old=flow.copy_from_source(frm,options);frm.doc.party_name='L2';
		const current=flow.copy_from_source(frm,options);
		const a=pending.shift(),b=pending.shift();b.resolve({message:{custom_types:'Trailers',custom_vehicle_type:'TRAILER'}});await current;
		a.resolve({message:{custom_types:'Oil & Gas',oil_gas_item:'PIPE'}});await old;
		assert.equal(frm.doc.custom_vehicle_type,'TRAILER');assert.equal(frm.doc.custom_types,'Trailers');
	});
	await test('user type edit during lookup is preserved',async()=>{
		const frm=form('Opportunity',{party_name:'L1'});const task=flow.copy_from_source(frm,options);
		frm.doc.custom_types='Trading';resolveNext({custom_types:'Oil & Gas',oil_gas_item:'PIPE'});await task;
		assert.equal(frm.doc.custom_finished_item,undefined);
	});
	await test('concurrent refreshes share one lookup',async()=>{
		const frm=form('Opportunity',{party_name:'L1'});
		const a=flow.copy_from_source(frm,options),b=flow.copy_from_source(frm,options);
		assert.equal(pending.length,1);resolveNext({custom_types:'Trading'});await Promise.all([a,b]);
		assert.equal(frm.writes.length,1);
	});
	await test('quotation selection copies type and item, not pricing',async()=>{
		const frm=form('Sales Order',{custom_quotation:'Q1',custom_types:'Oil & Gas',custom_vat_percent:5});
		const task=handlers['Sales Order.custom_quotation'][0](frm);
		const refresh=flow.copy_from_source(frm,{doctype:'Quotation',link_field:'custom_quotation',fields:{custom_types:'custom_types'}});
		assert.equal(pending.length,1);assert.deepEqual([...pending[0].args[2]].sort(),['custom_types','custom_vehicle_type','oil_gas_item']);
		resolveNext({custom_types:'Oil & Gas',custom_vehicle_type:'',oil_gas_item:'PIPE'});await Promise.all([task,refresh]);
		assert.equal(frm.doc.oil_gas_item,'PIPE');assert.equal(frm.doc.custom_vat_percent,5);
	});
	await test('submitted documents are never recalculated or mapped',async()=>{
		const frm=form('Sales Order',{docstatus:1,custom_types:'Oil & Gas',custom_quotation:'Q1',custom_total_quoted_value:88});
		await flow.recalculate(frm);await handlers['Sales Order.custom_quotation'][0](frm);
		assert.equal(frm.writes.length,0);assert.equal(frm.doc.custom_total_quoted_value,88);
	});
	await test('calculation matches existing formula and skips identical writes',async()=>{
		const frm=form('Sales Order',{custom_types:'Oil & Gas',custom_sale_value_without_tax:1000,custom_vat_percent:5,custom_tax_percent:2,net_total:600});
		await flow.recalculate(frm);assert.equal(frm.doc.custom_total_quoted_value,1071);assert.equal(frm.doc.custom_net_profit,400);
		const count=frm.writes.length;await flow.recalculate(frm);assert.equal(frm.writes.length,count);
	});
	await test('old document instance is ignored after navigation',async()=>{
		const frm=form('Opportunity',{party_name:'L1'});const task=flow.copy_from_source(frm,options);
		frm.doc={docstatus:0,party_name:'L1'};resolveNext({custom_types:'Trading'});await task;assert.equal(frm.writes.length,0);
	});
	await test('clearing source invalidates pending lookup',async()=>{
		const frm=form('Opportunity',{party_name:'L1'});const task=flow.copy_from_source(frm,options);
		frm.doc.party_name='';await flow.copy_from_source(frm,options);resolveNext({custom_types:'Trading'});await task;assert.equal(frm.writes.length,0);
	});
	await test('lead customer lookup does not overwrite a later choice',async()=>{
		const frm=form('Lead',{custom_customers:'C1',first_name:'',last_name:''});const handler=handlers['Lead.custom_customers'][0];
		const a=handler(frm);frm.doc.custom_customers='C2';const b=handler(frm);
		const old=pending.shift(),current=pending.shift();current.resolve({message:{customer_name:'New   Customer'}});await b;
		old.resolve({message:{customer_name:'Old Customer'}});await a;assert.equal(frm.doc.first_name,'New');assert.equal(frm.doc.last_name,'Customer');
	});
	await test('refresh does not dirty saved quotation',async()=>{
		const frm=form('Quotation',{custom_types:'Oil & Gas',custom_vat_amount:0.12,custom_sale_value_without_tax:2.33,custom_vat_percent:5},false);
		await handlers['Quotation.refresh'][0](frm);assert.equal(frm.writes.length,0);
	});
	await test('sales order requirement example uses net total as cost',async()=>{
		const frm=form('Sales Order',{custom_enable_estimation:1,
			custom_sale_value_without_tax:85750,custom_vat_percent:5,custom_tax_percent:10,net_total:84250});
		await flow.recalculate(frm);
		assert.equal(frm.doc.custom_total_estimated_value,84250);assert.equal(frm.doc.custom_net_profit,1500);
		assert.equal(frm.doc.custom_vat_amount,4287.5);assert.equal(frm.doc.custom_tax_amount,9003.75);
		assert.equal(frm.doc.custom_total_quoted_value,99041.25);
	});
	await test('selectable tax base',async()=>{
		const frm=form('Sales Order',{custom_enable_estimation:1,net_total:1,
			custom_sale_value_without_tax:100,custom_vat_percent:5,custom_tax_percent:10,custom_tax_basis:'Sale Value'});
		await flow.recalculate(frm);assert.equal(frm.doc.custom_tax_amount,10);assert.equal(frm.doc.custom_total_quoted_value,115);
	});
	await test('configuration works with a renamed type and no fixed item group',async()=>{
		const original=context.frappe.call;
		context.frappe.call=async()=>({message:{enable_estimation:1,show_additional_items:0,finished_item_group:'Custom Equipment'}});
		try {
			const frm=form('Quotation',{custom_types:'Fabrication',company:'Company A'},false);
			await flow.configure(frm);
			assert.equal(frm.doc.custom_enable_estimation,1);assert.equal(frm.doc.custom_show_additional_items,0);
			assert.deepEqual(JSON.parse(JSON.stringify(flow.item_filters(frm))),{disabled:0,custom_types:'Fabrication',custom_company:'Company A'});
			assert.equal(frm.writes.length,0);
		} finally {context.frappe.call=original;}
	});
	await test('out of order type configuration cannot restore old visibility',async()=>{
		const original=context.frappe.call;const requests=[];
		context.frappe.call=()=>new Promise(resolve=>requests.push(resolve));
		try {
			const frm=form('Quotation',{custom_types:'Oil & Gas'},false);
			const old=flow.configure(frm);frm.doc.custom_types='Trailers';const latest=flow.configure(frm);
			requests[1]({message:{enable_estimation:0,show_additional_items:1}});await latest;
			requests[0]({message:{enable_estimation:1,show_additional_items:0}});await old;
			assert.equal(frm.doc.custom_enable_estimation,0);assert.equal(frm.doc.custom_show_additional_items,1);
		} finally {context.frappe.call=original;}
	});
	await test('type switching keeps additional items',async()=>{
		const frm=form('Quotation',{custom_types:'Oil & Gas',custom_additional_items:[{item_code:'AXLE'}]},false);
		await frm.set_value('custom_types','Trailers');
		assert.equal(frm.doc.custom_show_additional_items,1);assert.equal(frm.doc.custom_additional_items.length,1);
		assert.ok(frm.writes.every(values=>Object.keys(values).every(key=>!/estimat|vat|tax|quoted|profit/.test(key))));
	});
	await test('finished-item links use the server query with the document type',async()=>{
		const queries={};
		const frm=form('Quotation',{custom_types:'Oil & Gas',company:'Jagadamba'});
		frm.fields_dict={custom_vehicle_type:{},oil_gas_item:{}};
		frm.set_query=(field,fn)=>{queries[field]=fn;};
		for (const handler of handlers['Quotation.setup']) handler(frm);
		assert.deepEqual(JSON.parse(JSON.stringify(queries.oil_gas_item())),{query:'jagadamba.jagadamba.type_settings.finished_item_query',filters:{type:'Oil & Gas',company:'Jagadamba'}});
		frm.doc.custom_types='Trailers';
		assert.equal(queries.custom_vehicle_type().filters.type,'Trailers');
		const documents=form('Documents',{type:'Trailers'});documents.fields_dict={vehicle_type:{}};
		documents.set_query=(field,fn)=>{queries['documents.'+field]=fn;};
		for (const handler of handlers['Documents.setup']) handler(documents);
		assert.deepEqual(JSON.parse(JSON.stringify(queries['documents.vehicle_type']().filters)),{type:'Trailers',parent_item:1});
		assert.equal(handlers['Designing.setup'],undefined);
		const item=form('Item',{custom_types:'Trailers',custom_company:'Jagadamba'});item.fields_dict={custom_finished_item:{}};
		item.set_query=(field,fn)=>{queries['item.'+field]=fn;};
		for (const handler of handlers['Item.setup']) handler(item);
		assert.deepEqual(JSON.parse(JSON.stringify(queries['item.custom_finished_item']())),{query:'jagadamba.jagadamba.type_settings.finished_item_query',filters:{type:'Trailers',company:'Jagadamba'}});
	});
	await test('a new form without type still configures',async()=>{
		const frm=form('Quotation',{});
		await flow.configure(frm,true);await flow.configure(frm,true);
		assert.equal(frm.doc.custom_enable_estimation,0);
	});
	await test('additional items filter by row item group only',async()=>{
		const queries={};
		const frm=form('Quotation',{custom_types:'Oil & Gas',company:'Jagadamba'});
		frm.fields_dict={};frm.set_query=(field,table,fn)=>{queries[field+'.'+table]=fn;};
		for (const handler of handlers['Quotation.setup']) handler(frm);
		context.locals={'Quotation Additional Item':{r1:{item_group:'Axles'}}};
		assert.deepEqual(JSON.parse(JSON.stringify(queries['item_code.custom_additional_items'](frm.doc,'Quotation Additional Item','r1'))),
			{filters:{disabled:0,item_group:['descendants of (inclusive)','Axles']}});
	});
	await test('quotation costing: cost from rows, profit from items net total',async()=>{
		const rows=[[10,5000],[1,1000],[1000,20],[1,10000],[10,250],[7.5,100]].map(([qty,rate])=>({qty,rate,amount:qty*rate}));
		const frm=form('Quotation',{custom_enable_estimation:1,custom_costing:rows,net_total:85750,custom_vat_percent:5});
		await handlers['Quotation Cost Estimate.custom_costing_remove'][0](frm);
		assert.equal(frm.doc.custom_total_estimated_value,84250);assert.equal(frm.doc.custom_net_profit,1500);
		assert.ok(frm.writes.every(values=>Object.keys(values).every(key=>!/vat|tax|quoted|sale_value/.test(key))));
		const count=frm.writes.length;await handlers['Quotation Cost Estimate.custom_costing_remove'][0](frm);
		assert.equal(frm.writes.length,count,'no rewrite when unchanged');
	});
	await test('costing code lists non-stock items and fills a plain-text description',async()=>{
		const queries={};const frm=form('Quotation',{});frm.fields_dict={};
		frm.set_query=(field,table,fn)=>{queries[field+'.'+table]=fn;};
		for (const handler of handlers['Quotation.setup']) handler(frm);
		assert.deepEqual(JSON.parse(JSON.stringify(queries['item.custom_costing']())),{filters:{disabled:0,is_stock_item:0}});
		const row={item:'LAB'};context.locals={'Quotation Cost Estimate':{c1:row}};
		context.frappe.model={set_value:async(cdt,cdn,field,value)=>{context.locals[cdt][cdn][field]=value;}};
		context.frappe.utils={html2text:html=>html.replace(/<[^>]*>/g,'').replace(/&amp;/g,'&')};
		const task=handlers['Quotation Cost Estimate.item'][0](frm,'Quotation Cost Estimate','c1');
		resolveNext({item_name:'Labour',description:'<div><p>Welding &amp; fit-up</p></div>'});await task;
		assert.equal(row.description,'Welding & fit-up');
		row.item='CONS';const empty=handlers['Quotation Cost Estimate.item'][0](frm,'Quotation Cost Estimate','c1');
		resolveNext({item_name:'Consumables',description:'<p></p>'});await empty;assert.equal(row.description,'Consumables');
	});
	await test('job item from the lead is added on a new quotation',async()=>{
		const set=[];context.frappe.model={set_value:async(cdt,cdn,field,value)=>{set.push([cdn,field,value]);}};
		const frm=form('Quotation',{custom_types:'Oil & Gas',oil_gas_item:'PUMP',quotation_to:'Customer',items:[{doctype:'Quotation Item',name:'i1'}]});
		frm.doc.custom_show_job_item=1;
		const original=context.frappe.call;
		context.frappe.call=async()=>({message:{enable_estimation:1,show_job_item:1}});
		try { await handlers['Quotation.refresh'][0](frm); } finally {context.frappe.call=original;}
		assert.deepEqual(set,[['i1','item_code','PUMP']]);
	});
	await test('costing row amount is qty x unit price',async()=>{
		const row={doctype:'Quotation Cost Estimate',name:'c1',qty:1000,rate:20};
		const frm=form('Quotation',{custom_enable_estimation:1,custom_costing:[row],net_total:25000});
		context.locals={'Quotation Cost Estimate':{c1:row}};
		context.frappe.model={set_value:async(cdt,cdn,field,value)=>{context.locals[cdt][cdn][field]=value;}};
		await handlers['Quotation Cost Estimate.rate'][0](frm,'Quotation Cost Estimate','c1');
		assert.equal(row.amount,20000);assert.equal(frm.doc.custom_total_estimated_value,20000);assert.equal(frm.doc.custom_net_profit,5000);
	});
	await test('job item becomes the quoted line in items',async()=>{
		const set=[];context.frappe.model={set_value:async(cdt,cdn,field,value)=>{set.push([cdn,field,value]);
			frm.doc.items.find(row=>row.name===cdn)[field]=value;}};
		const frm=form('Quotation',{custom_show_job_item:1,items:[{doctype:'Quotation Item',name:'i1',qty:0}]});
		frm.add_child=(table,values={})=>{const row={doctype:'Quotation Item',name:'i'+(frm.doc[table].length+1),...values};frm.doc[table].push(row);return row;};
		const handler=handlers['Quotation.oil_gas_item'][0];
		frm.doc.oil_gas_item='PUMP';await handler(frm);
		assert.deepEqual(set,[['i1','item_code','PUMP']]);assert.equal(frm.doc.items[0].qty,1);
		await handler(frm);assert.equal(set.length,1,'not added twice');
		frm.doc.oil_gas_item='SKID';await handler(frm);
		assert.deepEqual(set[1],['i1','item_code','SKID']);assert.equal(frm.doc.items.length,1,'job item swapped in place');
		frm.doc.oil_gas_item='';await handler(frm);assert.equal(frm.doc.items[0].item_code,'SKID','clearing keeps items');
		frm.doc.items[0].item_code='OTHER';frm.doc.oil_gas_item='TANK';await handler(frm);
		assert.equal(frm.doc.items.length,2);assert.equal(frm.doc.items[1].item_code,'TANK');
		const trading=form('Quotation',{custom_show_job_item:0,oil_gas_item:'PUMP',items:[]});
		await handler(trading);assert.equal(set.length,3,'types without a job item leave items alone');
	});
	await test('downstream documents inherit type from the first source that is set',async()=>{
		const frm=form('Stock Entry',{project:'P1',work_order:'WO1'});
		await handlers['Stock Entry.work_order'][0](frm);assert.equal(pending.length,0,'project wins over work order');
		const task=handlers['Stock Entry.refresh'][0](frm);
		assert.equal(pending[0].args[0],'Project');resolveNext({custom_types:'Oil & Gas',oil_gas_item:'PUMP'});await task;
		assert.equal(frm.doc.custom_types,'Oil & Gas');assert.equal(frm.doc.oil_gas_item,'PUMP');
		await handlers['Stock Entry.refresh'][0](frm);assert.equal(pending.length,0,'filled forms do not refetch');
		const card=form('Job Card',{work_order:'WO1',custom_types:'Trailers'});
		const change=handlers['Job Card.work_order'][0](card);
		resolveNext({custom_types:'Oil & Gas',oil_gas_item:'PUMP'});await change;assert.equal(card.doc.custom_types,'Oil & Gas');
		const project=form('Project',{sales_order:'SO-9'},false);
		const filled=handlers['Project.sales_order'][0](project);
		assert.equal(pending[0].args[0],'Sales Order');resolveNext({custom_types:'Trailers',custom_vehicle_type:'FLATBED'});await filled;
		assert.equal(project.doc.custom_vehicle_type,'FLATBED');assert.equal(typeof project.save,'undefined','filled without saving');
		const submitted=form('Sales Invoice',{project:'P1',docstatus:1});
		await handlers['Sales Invoice.refresh'][0](submitted);assert.equal(submitted.writes.length,0);
	});
	await test('purchase order takes type from the material request before the project',async()=>{
		const frm=form('Purchase Order',{project:'P1',items:[{material_request:'MR1'}]});
		const task=handlers['Purchase Order.refresh'][0](frm);
		assert.equal(pending[0].args[0],'Material Request');resolveNext({custom_types:'Trading'});await task;
		assert.equal(frm.doc.custom_types,'Trading');
	});
	await test('no opportunity button on prospect or lead',async()=>{
		const removed=[];const frm=form('Prospect',{});frm.remove_custom_button=(label,group)=>removed.push([label,group]);
		await handlers['Prospect.refresh'][0](frm);assert.deepEqual(removed,[['Opportunity','Create']]);
		const timers=[];context.setTimeout=fn=>timers.push(fn);
		try {
			const lead=form('Lead',{},false);const added=[];lead.remove_custom_button=(label,group)=>removed.push([label,group]);
			lead.add_custom_button=label=>added.push(label);
			await handlers['Lead.refresh'][0](lead);timers.forEach(fn=>fn());
			assert.ok(removed.some(([label,group])=>label==='Opportunity'&&group==='Create'));assert.deepEqual(added,[]);
		} finally {context.setTimeout=()=>{};}
	});
	await test('item code is generated for groups with a prefix',async()=>{
		const original=context.frappe.call;const calls=[];
		context.frappe.call=async({method,args})=>{calls.push([method,args]);return {message:args.item_group==='Pipes'?{prefix:'404060',next:'4040600069'}:null};};
		try {
			const props={};const reqd={};const frm=form('Item',{item_group:'Pipes',custom_types:'Trailers',item_code:'TYPED'});
			frm.set_df_property=(field,prop,value)=>{props[field+'.'+prop]=value;};frm.toggle_reqd=(field,value)=>{reqd[field]=value;};
			await handlers['Item.item_group'][0](frm);
			assert.equal(calls[0][0],'jagadamba.jagadamba.item_code.get_item_code_preview');
			assert.deepEqual(JSON.parse(JSON.stringify(calls[0][1])),{item_group:'Pipes',item_type:'Trailers'});
			assert.equal(reqd.item_code,false);assert.equal(props['item_code.placeholder'],'Generated on save');
			assert.match(props['item_code.description'],/4040600069/);assert.equal(frm.doc.item_code,'');
			frm.doc.item_group='Other';await handlers['Item.item_group'][0](frm);
			assert.equal(reqd.item_code,true);assert.equal(props['item_code.placeholder'],'');
			const typeless=form('Item',{item_group:'Pipes',item_code:'OWN'});typeless.set_df_property=()=>{};typeless.toggle_reqd=()=>{};
			await handlers['Item.item_group'][0](typeless);assert.equal(typeless.doc.item_code,'OWN');assert.equal(calls.length,2,'no lookup without a Type');
			const saved=form('Item',{item_group:'Pipes',custom_types:'Trailers',item_code:'4040600001'},false);
			await handlers['Item.refresh'][0](saved);assert.equal(saved.doc.item_code,'4040600001');assert.equal(calls.length,2);
		} finally {context.frappe.call=original;}
	});
	await test('trailers item: classification labels and cascade',async()=>{
		const props={};const frm=form('Item',{custom_types:'Trailers',custom_auto_item_code:1});
		frm.set_df_property=(field,prop,value)=>{props[field+'.'+prop]=value;};frm.toggle_reqd=()=>{};
		const queries={};frm.set_query=(field,fn)=>{queries[field]=fn;};
		for (const handler of handlers['Item.setup']) handler(frm);
		assert.equal(queries.item_group().filters.level,'sub_group');
		frm.doc.name='4010100001';
		assert.deepEqual(JSON.parse(JSON.stringify(queries.custom_design_item())),{filters:[['Item','disabled','=',0],['Item','name','!=','4010100001']]});
		handlers['Item.custom_auto_item_code'][0](frm);assert.equal(props['item_group.label'],'Mat Sub-Group Description');
		frm.doc.custom_auto_item_code=0;handlers['Item.custom_auto_item_code'][0](frm);assert.equal(props['item_group.label'],'Item Group');
		assert.deepEqual(JSON.parse(JSON.stringify(queries.item_group())),{filters:[['Item Group','docstatus','!=',2]]});
		frm.doc.custom_auto_item_code=1;
		const original=context.frappe.call;context.frappe.call=async()=>({message:null});
		try {
			const tree={'MS Sheet & Plate':'HR/CR SHEET & PLATE','HR/CR SHEET & PLATE':'(RM) Raw Material'};
			const answer=async task=>{let done=false;task.then(()=>{done=true;});
				while(!done){await new Promise(r=>setImmediate(r));
					while(pending.length){const p=pending.shift();p.resolve({message:{parent_item_group:tree[p.args[1]]}});}}
				return task;};
			frm.doc.item_group='MS Sheet & Plate';await answer(handlers['Item.item_group'][0](frm));
			assert.equal(frm.doc.custom_mat_group,'HR/CR SHEET & PLATE');assert.equal(frm.doc.custom_material_category,'(RM) Raw Material');
			assert.equal(frm.doc.item_group,'MS Sheet & Plate');
			frm.doc.custom_material_category='(BO) Bought-out';await answer(handlers['Item.custom_material_category'][0](frm));
			assert.equal(frm.doc.custom_mat_group,'');assert.equal(frm.doc.item_group,'','clearing the group clears the sub-group');
		} finally {context.frappe.call=original;}
	});
	await test('trailers sales team item: typed code, plain item group, classification hidden',async()=>{
		const original=context.frappe.call;const calls=[];context.frappe.call=async(o)=>{calls.push(o);return {message:{prefix:'404060',next:'4040600069'}};};
		try {
			const props={};const reqd={};const shown={};
			const frm=form('Item',{custom_types:'Trailers',custom_auto_item_code:1,custom_sales_item:1,item_group:'Trailers',item_code:'TT-3AXLE',
				custom_mat_group:'HR/CR SHEET & PLATE',custom_material_category:'(RM) Raw Material',custom_parent_item:1});
			frm.set_df_property=(field,prop,value)=>{props[field+'.'+prop]=value;};frm.toggle_reqd=(field,value)=>{reqd[field]=value;};
			frm.fields_dict={custom_parent_item:{}};frm.toggle_display=(field,value)=>{shown[field]=value;};
			const queries={};frm.set_query=(field,fn)=>{queries[field]=fn;};
			for (const handler of handlers['Item.setup']) handler(frm);
			assert.deepEqual(JSON.parse(JSON.stringify(queries.item_group())),{filters:[['Item Group','docstatus','!=',2]]},'any item group');
			await handlers['Item.custom_sales_item'][0](frm);
			assert.equal(frm.doc.custom_mat_group,'');assert.equal(frm.doc.custom_material_category,'');assert.equal(frm.doc.custom_parent_item,0);
			assert.equal(props['item_group.label'],'Item Group');assert.equal(shown.custom_parent_item,false);
			assert.equal(reqd.item_code,true);assert.equal(frm.doc.item_code,'TT-3AXLE','typed code kept');assert.equal(calls.length,0,'no generated code');
			frm.doc.custom_sales_item=0;await handlers['Item.custom_sales_item'][0](frm);
			assert.equal(props['item_group.label'],'Mat Sub-Group Description');assert.equal(shown.custom_parent_item,true);
		} finally {context.frappe.call=original;}
	});
	await test('sales team users get Sales Team Item ticked on new trailers items',async()=>{
		const original=context.frappe.call;context.frappe.call=async()=>({message:null});
		const roles=new Set(['Sales Executive','Sales User']);context.frappe.user={has_role:r=>roles.has(r)};
		try {
			const make=(data,isNew=true)=>{const frm=form('Item',{custom_types:'Trailers',...data},isNew);frm.toggle_display=()=>{};return frm;};
			let frm=make({});await frm.set_value('custom_auto_item_code',1);
			assert.equal(frm.doc.custom_sales_item,1,'ticked when the Type is chosen');
			frm=make({custom_auto_item_code:1});await handlers['Item.refresh'][0](frm);assert.equal(frm.doc.custom_sales_item,1,'ticked on a new form');
			frm=make({custom_auto_item_code:1},false);await handlers['Item.refresh'][0](frm);assert.ok(!frm.doc.custom_sales_item,'saved items untouched');
			frm=make({custom_auto_item_code:0});await handlers['Item.refresh'][0](frm);assert.ok(!frm.doc.custom_sales_item,'only trailers');
			roles.add('Design Engineer');frm=make({custom_auto_item_code:1});await handlers['Item.refresh'][0](frm);
			assert.ok(!frm.doc.custom_sales_item,'designers keep the classification');
		} finally {context.frappe.call=original;delete context.frappe.user;}
	});
	await test('quotation for a lead with an existing customer keeps the lead reference',async()=>{
		const original=context.frappe.call;context.frappe.call=async()=>({message:{}});
		try {
			const frm=form('Quotation',{quotation_to:'Lead',party_name:'CRM-LEAD-1',items:[]});
			const task=handlers['Quotation.refresh'][0](frm);
			await new Promise(r=>setImmediate(r));resolveNext({custom_customers:'Acme LLC'});await task;
			assert.equal(frm.doc.quotation_to,'Customer');assert.equal(frm.doc.party_name,'Acme LLC');
			assert.equal(frm.doc.enquiry_reference,'CRM-LEAD-1');
		} finally {context.frappe.call=original;}
	});
	await test('bom grid: cutting columns replace the saved grid columns, within 10 units',async()=>{
		const saved=[{fieldname:'item_code',columns:3},{fieldname:'description',columns:2},{fieldname:'qty',columns:2},{fieldname:'uom',columns:1}];
		let resets=0;
		const grid={doctype:'BOM Item',fields_map:{},setup_user_defined_columns(){this.user_defined_columns=saved;},reset_grid(){resets++;this.setup_user_defined_columns();}};
		const frm=form('BOM',{custom_cutting_list:1});frm.fields_dict={items:{grid}};grid.frm=frm;
		context.frappe.meta={get_docfield:(dt,f)=>({fieldname:f})};
		await handlers['BOM.refresh'].at(-1)(frm);
		assert.equal(JSON.stringify(grid.user_defined_columns.map(c=>c.fieldname)),JSON.stringify(['item_code','custom_part_description','custom_pieces','custom_length','custom_width','qty','uom']));
		assert.equal(grid.user_defined_columns.reduce((sum,c)=>sum+c.columns,0),10);
		await handlers['BOM.refresh'].at(-1)(frm);assert.equal(resets,1,'no redraw when nothing changes');
		frm.doc.custom_cutting_list=0;await handlers['BOM.custom_cutting_list'][0](frm);
		assert.equal(grid.user_defined_columns,saved,'other Types keep the saved columns');
	});
	await test('bom cutting line: server weight sets unit weight and qty',async()=>{
		const original=context.frappe.call;const calls=[];
		context.frappe.call=async({method,args})=>{calls.push([method,args]);return {message:{unit_weight:802.057,qty:1604.114}};};
		const row={doctype:'BOM Item',name:'b1',item_code:'UB406',uom:'Kg',custom_pieces:2,custom_length:11971,qty:1};
		context.locals={'BOM Item':{b1:row}};
		context.frappe.model={set_value:async(cdt,cdn,field,value)=>{context.locals[cdt][cdn][field]=value;}};
		try {
			const off=form('BOM',{items:[row],custom_cutting_list:0});
			await handlers['BOM Item.custom_length'][0](off,'BOM Item','b1');assert.equal(calls.length,0,'only cutting-list BOMs');
			const frm=form('BOM',{items:[row],custom_cutting_list:1});
			await handlers['BOM Item.custom_length'][0](frm,'BOM Item','b1');
			assert.equal(calls[0][0],'jagadamba.jagadamba.bom_cutting.get_line_quantity');
			assert.equal(calls[0][1].pieces,2);assert.equal(row.custom_unit_weight,802.057);assert.equal(row.qty,1604.11);
			const lines=calls.length;row.custom_pieces=0;await handlers['BOM Item.custom_pieces'][0](frm,'BOM Item','b1');
			assert.equal(calls.length,lines,'no pieces, no lookup');
		} finally {context.frappe.call=original;}
	});
	await test('dashboard numbers count up keeping their format',async()=>{
		const frame=context.jagadamba.dashboard.frame_text;
		assert.equal(frame('AED 58.8K',0.5),'AED 29.4K');
		assert.equal(frame('66.7%',0),'0.0%');assert.equal(frame('66.7%',1),'66.7%');
		assert.equal(frame('1,234,000',0.5),'617,000');assert.equal(frame('-1.8K',0.5),'-0.9K');
		assert.equal(frame('—',0.5),null);assert.equal(frame('0.00',0.5),null);assert.equal(frame('…',0),null);
	});
	await test('dashboard tiles get an icon that fits their label',async()=>{
		const icon=context.jagadamba.dashboard.kpi_icon;
		assert.match(icon('Total Revenue'),/M12 1v22/,'money');
		assert.match(icon('New Leads'),/circle cx="9"/,'people');
		assert.match(icon('Completed'),/M22 4/,'check');
		assert.match(icon('Overdue Job Cards'),/M12 8v4/,'alert');
		assert.match(icon('Something else'),/M18 20V10/,'chart by default');
	});
	await test('dashboards load the company picked in the header',async()=>{
		const company=context.jagadamba.dashboard.company;
		const saved=context.frappe.defaults;
		context.frappe.defaults={get_user_default:()=> 'Jagadamba'};
		try {
			assert.equal(company(null),'Jagadamba','default company before a pick');
			const root={querySelector:sel=> sel==='.jdm-company'?{value:'Second Co'}:null};
			assert.equal(company(root),'Second Co');
		} finally {context.frappe.defaults=saved;}
		const blocks=JSON.parse(fs.readFileSync(__dirname+'/../jagadamba/fixtures/custom_html_block.json','utf8'));
		for(const b of blocks)assert.match(b.script,/company: (dashCompany\(\)|currentCompany)/,b.name+' sends the company');
	});
	await test('bom creator: one dialog, with the copy-from options',async()=>{
		assert.equal(handlers['BOM Creator.make_new_entry'].length,1,'only our dialog opens');
		const shown=[];
		context.frappe.defaults={get_user_default:()=> 'Jagadamba',get_global_default:()=> 'AED'};
		context.frappe.ui.Dialog=class{constructor(opts){this.opts=opts;this.values={};this.fields_dict={};
			for(const f of opts.fields)if(f.fieldname)this.fields_dict[f.fieldname]={df:f};}
			show(){shown.push(this);}get_value(k){return this.values[k];}set_values(v){Object.assign(this.values,v);}hide(){}};
		const gets=[];context.frappe.db.get_value=async(doctype,name,fields)=>{gets.push([doctype,name,fields]);return {message:{item_code:'OLD-TRAILER',qty:2,company:'Jagadamba'}};};
		const original=context.frappe.call;const calls=[];
		context.frappe.call=({method,args})=>{calls.push([method,args]);return Promise.resolve({message:'TRAILER-V2'});};
		context.frappe.set_route=(...route)=>calls.push(route);
		try {
			await handlers['BOM Creator.make_new_entry'][0](form('BOM Creator',{}));
			const dialog=shown[0];
			assert.deepEqual(dialog.fields_dict.source_type.df.options.split('\n'),['','Previous BOM','Previous BOM Creator']);
			dialog.values={source_type:'Previous BOM Creator',previous_bom_creator:'0CS-STD-027'};
			dialog.fields_dict.previous_bom_creator.df.onchange();await new Promise(r=>setImmediate(r));
			assert.deepEqual(JSON.parse(JSON.stringify(gets[0])),['BOM Creator','0CS-STD-027',['item_code','qty','company','currency','conversion_rate']]);
			assert.equal(dialog.values.item_code,'OLD-TRAILER');assert.equal(dialog.values.qty,2);
			dialog.opts.primary_action({...dialog.values,name:'TRAILER-V2',item_code:'NEW-TRAILER',qty:1,company:'Jagadamba',currency:'AED',conversion_rate:1});
			await new Promise(r=>setImmediate(r));
			assert.equal(calls[0][0],'jagadamba.jagadamba.bom_creator.create_from_previous');
			assert.equal(calls[0][1].source,'0CS-STD-027');assert.equal(calls[0][1].item_code,'NEW-TRAILER');
			assert.ok('project' in calls[0][1],'project picked in the dialog is sent');
			assert.ok(dialog.fields_dict.project,'dialog has a Project field');
			assert.deepEqual(JSON.parse(JSON.stringify(calls[1])),['Form','BOM Creator','TRAILER-V2']);
		} finally {context.frappe.call=original;}
	});
	await test('bom creator: Create Multi-level BOM asks the server by name and reloads',async()=>{
		assert.equal(handlers['BOM Creator.create_multi_level_bom'].length,1,'only our handler runs');
		const original=context.frappe.call;const calls=[];const shown=[];
		context.frappe.call=({method,args})=>{calls.push([method,args]);return Promise.resolve({message:{status:'Completed',boms:['BOM-45-003']}});};
		context.frappe.msgprint=m=>shown.push(m);context.frappe.utils={escape_html:v=>v};
		try {
			const frm=form('BOM Creator',{name:'test8393',docstatus:1},false);let reloads=0;frm.reload_doc=()=>reloads++;
			await handlers['BOM Creator.create_multi_level_bom'][0](frm);
			assert.deepEqual(JSON.parse(JSON.stringify(calls)),[['jagadamba.jagadamba.bom_creator.create_multi_level_boms',{name:'test8393'}]]);
			assert.match(shown[0].message,/BOM-45-003/);assert.equal(reloads,1);
		} finally {context.frappe.call=original;}
	});
	await test('bom: sub-assembly row shows its BOM materials and documents',async()=>{
		const html_escape=v=>String(v).replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;').replace(/"/g,'&quot;');
		context.frappe.utils={escape_html:html_escape};context.frappe.router={slug:dt=>dt.toLowerCase().replace(/ /g,'-')};
		const data={bom:'BOM-2050100001-005',item:'2050100001',quantity:1,
			materials:[{item_code:'4010100008',description:'MS Sheet <3.5mm>',bom_no:''},{item_code:'4020700017',description:'I-Beam',bom_no:'BOM-4020700017-001'}],
			documents:[{label:'chassis.pdf',url:'/private/files/chassis.pdf',source:'DRW-2026-0007'}]};
		const html=context.jagadamba.bom.sub_assembly_html(data);
		assert.match(html,/href="\/app\/item\/4010100008"/);assert.match(html,/MS Sheet &lt;3.5mm&gt;/,'descriptions escaped');
		assert.match(html,/href="\/app\/bom\/BOM-4020700017-001"/);assert.match(html,/href="\/private\/files\/chassis.pdf"/);
		assert.match(context.jagadamba.bom.sub_assembly_html({bom:'B',materials:[],documents:[]}),/No documents attached/);
		const original=context.frappe.call;const calls=[];
		context.frappe.call=({method,args})=>{calls.push([method,args]);return Promise.resolve({message:data});};
		try {
			let shown='';const wrapper={html:v=>{shown=v;},empty:()=>{shown='';}};
			const frm=form('BOM',{items:[]},false);
			frm.fields_dict={items:{grid:{grid_rows_by_docname:{r1:{grid_form:{fields_dict:{custom_sub_assembly_details:{$wrapper:wrapper}}}}}}}};
			context.locals={'BOM Item':{r1:{name:'r1',item_code:'2050100001',bom_no:'BOM-2050100001-005'}}};
			for (const handler of handlers['BOM Item.form_render']) await handler(frm,'BOM Item','r1');
			assert.equal(calls[0][0],'jagadamba.jagadamba.bom_sub_assembly.get_sub_assembly_details');
			assert.match(shown,/4020700017/);
			context.locals['BOM Item'].r1.bom_no='';
			for (const handler of handlers['BOM Item.bom_no']) await handler(frm,'BOM Item','r1');
			assert.equal(shown,'','no BOM, nothing shown');
		} finally {context.frappe.call=original;}
	});
	await test('bom list: description shows as short plain text',async()=>{
		context.frappe.listview_settings={BOM:{add_fields:['is_active']}};
		context.frappe.utils={html2text:v=>v.replace(/<[^>]*>/g,' '),escape_html:v=>String(v).replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/"/g,'&quot;')};
		vm.runInContext(fs.readFileSync('jagadamba/public/js/bom_list.js','utf8'),context);
		const f=context.frappe.listview_settings.BOM.formatters.custom_item_description;
		assert.equal(f('<div><p><strong>FG63CBM TANK</strong> ASSEMBLY</p></div>'),'<span title="FG63CBM TANK ASSEMBLY">FG63CBM TANK ASSEMBLY</span>');
		assert.match(f('x'.repeat(80)),/x{57}…<\/span>/);assert.equal(f(''),'');
		assert.deepEqual(JSON.parse(JSON.stringify(context.frappe.listview_settings.BOM.add_fields)),['is_active'],'ERPNext settings kept');
	});
	await test('bom: Material Request button only for roles that can create one',async()=>{
		const buttons=frm=>{const added=[];frm.add_custom_button=(label,fn,group)=>added.push(`${group}/${label}`);return added;};
		const original=context.frappe.model;
		try {
			for (const [allowed,expected] of [[false,[]],[true,['Create/Material Request']]]) {
				context.frappe.model={can_create:doctype=>doctype==='Material Request'&&allowed};
				const frm=form('BOM',{name:'BOM-1050400001-001',docstatus:0},false);const added=buttons(frm);
				await handlers['BOM.refresh'][0](frm);
				assert.deepEqual(JSON.parse(JSON.stringify(added)),expected);
			}
		} finally {context.frappe.model=original;}
	});
	console.log(`PASS: ${passed} sales-flow regression cases`);
})().catch(error=>{console.error(error);process.exitCode=1;});
