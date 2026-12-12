frappe.ui.form.on("BOM", {
	refresh: function (frm) {
		if (frm.doc.docstatus === 0 || (frm.doc.docstatus === 1 && frm.doc.is_active)) {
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

// Cutting list: Pieces with Length/Width/Thickness (or a typed Unit Weight) set the line's Qty.
// The server works it out so the form and the saved BOM use the same rules.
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
	if (!row.item_code || !flt(row.custom_pieces)) return;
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
