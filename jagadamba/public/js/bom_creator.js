// BOM Creator: start from a previous BOM or BOM Creator. The new BOM Creator opens in the tree
// view with the copied materials, ready to edit; submitting it creates the BOMs as usual.
frappe.provide("jagadamba.bom_creator");

jagadamba.bom_creator.SOURCES = { "Previous BOM": "BOM", "Previous BOM Creator": "BOM Creator" };

// Header values a source passes on to the dialog: [dialog field, field on BOM, field on BOM Creator].
jagadamba.bom_creator.SOURCE_FIELDS = [
	["item_code", "item", "item_code"],
	["qty", "quantity", "qty"],
	["company", "company", "company"],
	["currency", "currency", "currency"],
	["conversion_rate", "conversion_rate", "conversion_rate"],
];

jagadamba.bom_creator.new_entry = function (frm, preset) {
	const { SOURCES, SOURCE_FIELDS } = jagadamba.bom_creator;
	const dialog = new frappe.ui.Dialog({
		title: __("Multi-level BOM Creator"),
		fields: [
			{
				label: __("Copy Materials From"),
				fieldtype: "Select",
				fieldname: "source_type",
				options: ["", ...Object.keys(SOURCES)].join("\n"),
				description: __("Leave empty to start with an empty tree."),
				default: preset?.source_type || "",
			},
			{ fieldtype: "Column Break" },
			{
				label: __("Previous BOM"),
				fieldtype: "Link",
				fieldname: "previous_bom",
				options: "BOM",
				depends_on: "eval:doc.source_type=='Previous BOM'",
				mandatory_depends_on: "eval:doc.source_type=='Previous BOM'",
				onchange: () => fill_from_source(),
			},
			{
				label: __("Previous BOM Creator"),
				fieldtype: "Link",
				fieldname: "previous_bom_creator",
				options: "BOM Creator",
				default: preset?.source || "",
				depends_on: "eval:doc.source_type=='Previous BOM Creator'",
				mandatory_depends_on: "eval:doc.source_type=='Previous BOM Creator'",
				onchange: () => fill_from_source(),
			},
			{ fieldtype: "Section Break" },
			{ label: __("Name"), fieldtype: "Data", fieldname: "name", reqd: 1 },
			{ fieldtype: "Column Break" },
			{
				label: __("Company"),
				fieldtype: "Link",
				fieldname: "company",
				options: "Company",
				reqd: 1,
				default: frappe.defaults.get_user_default("Company"),
			},
			{ fieldtype: "Section Break" },
			{
				label: __("Item Code (Final Product)"),
				fieldtype: "Link",
				fieldname: "item_code",
				options: "Item",
				reqd: 1,
			},
			{ fieldtype: "Column Break" },
			{ label: __("Quantity"), fieldtype: "Float", fieldname: "qty", reqd: 1, default: 1.0 },
			{ fieldtype: "Section Break" },
			{
				label: __("Project"),
				fieldtype: "Link",
				fieldname: "project",
				options: "Project",
				description: __("The new BOMs are linked to this project; nothing is taken from the previous one."),
			},
			{ fieldtype: "Section Break" },
			{
				label: __("Currency"),
				fieldtype: "Link",
				fieldname: "currency",
				options: "Currency",
				reqd: 1,
				default: frappe.defaults.get_global_default("currency"),
			},
			{ fieldtype: "Column Break" },
			{ label: __("Conversion Rate"), fieldtype: "Float", fieldname: "conversion_rate", reqd: 1, default: 1.0 },
		],
		primary_action_label: __("Create"),
		primary_action: (values) => {
			const source = values.source_type === "Previous BOM" ? values.previous_bom : values.previous_bom_creator;
			if (!values.source_type) {
				// Same as ERPNext's own dialog: an empty BOM Creator.
				const doc = { doctype: "BOM Creator" };
				for (const key of ["name", "company", "item_code", "qty", "currency", "conversion_rate", "project"]) doc[key] = values[key];
				frappe.db.insert(doc).then((saved) => frappe.set_route("Form", saved.doctype, saved.name));
				return;
			}
			frappe.call({
				method: "jagadamba.jagadamba.bom_creator.create_from_previous",
				args: {
					name: values.name,
					company: values.company,
					item_code: values.item_code,
					qty: values.qty,
					currency: values.currency,
					conversion_rate: values.conversion_rate,
					project: values.project,
					source_type: values.source_type,
					source,
				},
				freeze: true,
				freeze_message: __("Copying materials..."),
			}).then((r) => {
				dialog.hide();
				frappe.set_route("Form", "BOM Creator", r.message);
			});
		},
	});

	// Picking a source fills the product, quantity and currency from it; all stay editable.
	const fill_from_source = () => {
		const type = dialog.get_value("source_type");
		const doctype = SOURCES[type];
		const source = type === "Previous BOM" ? dialog.get_value("previous_bom") : dialog.get_value("previous_bom_creator");
		if (!doctype || !source) return;
		const column = doctype === "BOM" ? 1 : 2;
		frappe.db.get_value(doctype, source, SOURCE_FIELDS.map((f) => f[column])).then((r) => {
			const data = r.message || {};
			const values = {};
			for (const field of SOURCE_FIELDS) {
				if (data[field[column]] != null && data[field[column]] !== "") values[field[0]] = data[field[column]];
			}
			dialog.set_values(values);
		});
	};

	dialog.fields_dict.item_code.get_query = "erpnext.controllers.queries.item_query";
	dialog.fields_dict.previous_bom.get_query = () => ({ filters: { docstatus: ["<", 2] } });
	dialog.fields_dict.previous_bom_creator.get_query = () => ({ filters: { docstatus: ["<", 2] } });
	dialog.show();
	if (preset?.source) fill_from_source();
	return dialog;
};

// Our dialog replaces ERPNext's, which would otherwise open as well.
frappe.ui.form.off("BOM Creator", "make_new_entry");
// ERPNext's Create Multi-level BOM sends the open copy, which submitting has already made stale.
frappe.ui.form.off("BOM Creator", "create_multi_level_bom");

frappe.ui.form.on("BOM Creator", {
	make_new_entry(frm) {
		jagadamba.bom_creator.new_entry(frm);
	},

	create_multi_level_bom(frm) {
		return frappe
			.call({
				method: "jagadamba.jagadamba.bom_creator.create_multi_level_boms",
				args: { name: frm.doc.name },
				freeze: true,
			})
			.then((r) => {
				const { status, boms } = r.message || {};
				const list = (boms || []).map((b) => `<a href="/app/bom/${encodeURIComponent(b)}">${frappe.utils.escape_html(b)}</a>`).join(", ");
				if (status === "Completed") {
					frappe.msgprint({ title: __("BOMs already created"), indicator: "green", message: list });
				} else if (status === "In Progress") {
					frappe.show_alert({ message: __("BOMs are being created; refresh in a moment."), indicator: "blue" });
				}
				frm.reload_doc();
			});
	},

	// Submitting starts the BOM creation in the background; show its result once it is done.
	after_submit(frm) {
		setTimeout(() => {
			if (cur_frm === frm && frm.doc.docstatus === 1) frm.reload_doc();
		}, 4000);
	},

	refresh(frm) {
		if (frm.is_new()) return;
		frm.add_custom_button(__("Copy to New BOM Creator"), () => {
			jagadamba.bom_creator.new_entry(frm, { source_type: "Previous BOM Creator", source: frm.doc.name });
		});
	},
});
