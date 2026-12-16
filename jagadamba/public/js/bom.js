frappe.ui.form.on("BOM", {
	refresh: function (frm) {
		// Only for roles that may raise a Material Request; for others its form cannot open
		// ("Page material-request not found").
		const bom_open = frm.doc.docstatus === 0 || (frm.doc.docstatus === 1 && frm.doc.is_active);
		if (bom_open && frappe.model.can_create("Material Request")) {
			frm.add_custom_button(
				__("Material Request"),
				function () {
					frappe.call({
						method: "jagadamba.jagadamba.api.create_material_request_from_bom",
						args: { bom: frm.doc.name },
						freeze: true,
						freeze_message: __("Creating Material Request..."),
						callback: function (r) {
							if (r.message) {
								var doc = frappe.model.sync(r.message);
								frappe.set_route("Form", "Material Request", doc[0].name);
							}
						},
					});
				},
				__("Create")
			);
		}

		if (!frm.is_new() && frm.doc.project && !frm.doc.item) {
			frappe.db.get_value(
				"Project",
				frm.doc.project,
				["custom_vehicle_type", "oil_gas_item"],
				(r) => {
					if (!r) return;
					const finished_item = r.oil_gas_item || r.custom_vehicle_type || "";
					if (finished_item) frm.set_value("item", finished_item);
				}
			);
		}
	},

	project: function (frm) {
		if (!frm.doc.project) return;
		frappe.db.get_value(
			"Project",
			frm.doc.project,
			["custom_vehicle_type", "oil_gas_item"],
			(r) => {
				if (!r) return;
				const finished_item = r.oil_gas_item || r.custom_vehicle_type || "";
				if (finished_item) frm.set_value("item", finished_item);
			}
		);
	},
});

// Cutting list (BOMs whose Type has BOM Cutting List, i.e. Trailers): Pieces with
// Length/Width/Thickness (or a typed Unit Weight) set the line's Qty. The server works it out so
// the form and the saved BOM use the same rules.
frappe.ui.form.on("BOM", {
	refresh: show_cutting_columns,
	custom_cutting_list: show_cutting_columns,
});

function show_cutting_columns(frm) {
	const grid = frm.fields_dict.items && frm.fields_dict.items.grid;
	if (!grid || !grid.setup_user_defined_columns) return;
	const show = !!frm.doc.custom_cutting_list;
	if (!grid.__jagadamba_columns) {
		// The grid's columns come from each user's saved grid settings, falling back to the fields'
		// in-list-view flags; for a cutting list both make way for these (10 column units at most).
		const cutting = [["item_code", 2], ["custom_part_description", 2], ["custom_pieces", 1],
			["custom_length", 1], ["custom_width", 1], ["qty", 2], ["uom", 1]];
		const user_columns = grid.setup_user_defined_columns;
		grid.setup_user_defined_columns = function () {
			user_columns.call(this);
			if (!this.frm || !this.frm.doc.custom_cutting_list) return;
			this.user_defined_columns = cutting.map(([fieldname, columns]) => Object.assign({},
				this.fields_map[fieldname] || frappe.meta.get_docfield(this.doctype, fieldname), {in_list_view: 1, columns}));
		};
		grid.__jagadamba_columns = {shown: false};
	}
	if (grid.__jagadamba_columns.shown === show) return;
	grid.__jagadamba_columns.shown = show;
	if (grid.reset_grid) grid.reset_grid();
	else grid.refresh();
}

frappe.ui.form.on("BOM Item", {
	item_code: update_cutting_line,
	uom: update_cutting_line,
	custom_pieces: update_cutting_line,
	custom_length: update_cutting_line,
	custom_width: update_cutting_line,
	custom_thickness: update_cutting_line,
	custom_unit_weight: update_cutting_line,
});

async function update_cutting_line(frm, cdt, cdn) {
	const row = locals[cdt][cdn];
	if (!frm.doc.custom_cutting_list || !row.item_code || !flt(row.custom_pieces)) return;
	const snapshot = JSON.stringify([row.item_code, row.uom, row.custom_pieces, row.custom_length,
		row.custom_width, row.custom_thickness, row.custom_unit_weight]);
	const response = await frappe.call({
		method: "jagadamba.jagadamba.bom_cutting.get_line_quantity",
		args: {
			item_code: row.item_code, uom: row.uom || row.stock_uom, pieces: row.custom_pieces,
			length: row.custom_length, width: row.custom_width, thickness: row.custom_thickness,
			unit_weight: row.custom_unit_weight,
		},
	});
	const result = response && response.message;
	const current = locals[cdt] && locals[cdt][cdn];
	if (!result || current !== row || snapshot !== JSON.stringify([row.item_code, row.uom, row.custom_pieces,
		row.custom_length, row.custom_width, row.custom_thickness, row.custom_unit_weight])) return;
	if (flt(row.custom_unit_weight) !== flt(result.unit_weight)) {
		await frappe.model.set_value(cdt, cdn, "custom_unit_weight", result.unit_weight);
	}
	if (result.qty !== null && result.qty !== undefined && flt(row.qty) !== flt(result.qty, precision("qty", row))) {
		await frappe.model.set_value(cdt, cdn, "qty", flt(result.qty, precision("qty", row)));
	}
}

// Sub-assembly lines: the row form shows the line's BOM, i.e. its materials (item code and
// description) and its documents (files on that BOM, its drawings and their files).
frappe.provide("jagadamba.bom");

jagadamba.bom.sub_assembly_html = function (data) {
	const esc = (value) => frappe.utils.escape_html(value == null ? "" : String(value));
	const link = (url, label) => `<a href="${esc(url)}" target="_blank" rel="noopener">${esc(label)}</a>`;
	const route = (doctype, name) => `/app/${frappe.router.slug(doctype)}/${encodeURIComponent(name)}`;
	const materials = (data.materials || []).map((row) => `<tr>
			<td style="white-space:nowrap">${link(route("Item", row.item_code), row.item_code)}${row.bom_no
				? `<div class="text-muted small">${__("Sub-assembly")}: ${link(route("BOM", row.bom_no), row.bom_no)}</div>` : ""}</td>
			<td>${esc(row.description)}</td>
		</tr>`).join("");
	const documents = (data.documents || []).map((doc) =>
		`<li>${link(doc.url, doc.label)} <span class="text-muted small">${esc(doc.source)}</span></li>`).join("");
	return `<div class="jagadamba-sub-assembly">
		<p class="text-muted small" style="margin-bottom:8px">${__("Materials of {0} (for {1} {2})",
			[link(route("BOM", data.bom), data.bom), esc(data.quantity), esc(data.item)])}</p>
		${materials ? `<table class="table table-bordered table-sm" style="margin-bottom:12px">
			<thead><tr><th style="width:30%">${__("Item Code")}</th><th>${__("Description")}</th></tr></thead>
			<tbody>${materials}</tbody></table>` : `<p class="text-muted">${__("This BOM has no materials.")}</p>`}
		<div class="text-muted small" style="font-weight:600;margin-bottom:4px">${__("Documents")}</div>
		${documents ? `<ul style="padding-left:18px;margin:0">${documents}</ul>`
			: `<p class="text-muted small">${__("No documents attached to this BOM.")}</p>`}
	</div>`;
};

function show_sub_assembly(frm, cdt, cdn) {
	const row = locals[cdt] && locals[cdt][cdn];
	const grid = frm.fields_dict.items && frm.fields_dict.items.grid;
	const grid_row = grid && grid.grid_rows_by_docname && grid.grid_rows_by_docname[cdn];
	const field = grid_row && grid_row.grid_form && grid_row.grid_form.fields_dict.custom_sub_assembly_details;
	if (!row || !field) return;
	const bom_no = row.bom_no;
	if (!bom_no) {
		field.$wrapper.empty();
		return;
	}
	field.$wrapper.html(`<p class="text-muted small">${__("Loading {0}...", [frappe.utils.escape_html(bom_no)])}</p>`);
	return frappe.call({
		method: "jagadamba.jagadamba.bom_sub_assembly.get_sub_assembly_details",
		args: { bom_no },
	}).then((r) => {
		// The line may have moved to another BOM while this one loaded.
		if (r && r.message && row.bom_no === bom_no) field.$wrapper.html(jagadamba.bom.sub_assembly_html(r.message));
	});
}

frappe.ui.form.on("BOM Item", {
	form_render: show_sub_assembly,
	bom_no: show_sub_assembly,
});
