frappe.ui.form.on("Project", {
	refresh(frm) {
		update_estimated_costing(frm);

		setTimeout(() => {
			["Task", "Timesheet", "Issue", "Project Update", "Expense Claim"].forEach(dt => {
				$(frm.wrapper).find(`.document-link[data-doctype="${dt}"]`).hide();
			});
			const hide_groups = ["Manufacture"];
			let $sales_group, $purchase_group;
			$(frm.wrapper).find(".transactions .col-md-4").each(function () {
				const label = $(this).find(".form-link-title span").text().trim();
				if (label === "Sales") $sales_group = $(this);
				if (label === "Purchase") $purchase_group = $(this);
				if (hide_groups.includes(label) || $(this).find(".document-link:visible").length === 0) {
					$(this).hide();
				}
			});

			// Move Purchase next to Sales so the row lays out as Material | Sales | Purchase
			if ($sales_group && $sales_group.length && $purchase_group && $purchase_group.length) {
				$purchase_group.detach().insertAfter($sales_group);
			}

			add_custom_project_connections(frm);

			if (frm.dashboard && frm.dashboard.links_area) {
				frm.dashboard.links_area.collapse(true);
			}

			// Make Activity section collapsible
			const $afterSave = $(frm.wrapper).find(".form-footer .after-save");
			if ($afterSave.length && !$afterSave.data("collapsible-setup")) {
				$afterSave.data("collapsible-setup", true);
				const $heading = $(`
					<div class="activity-section-head" style="cursor:pointer; padding: 8px 0; font-weight: 600; font-size: 13px; display:flex; align-items:center; gap:6px; border-top: 1px solid var(--border-color);">
						<span>${__("Activity")}</span>
						<span class="activity-chevron">&#x2303;</span>
					</div>
				`);
				$afterSave.before($heading);
				$heading.on("click", () => {
					const collapsed = $afterSave.is(":hidden");
					$afterSave.toggle();
					$heading.find(".activity-chevron").html(collapsed ? "&#x2303;" : "&#x2304;");
				});
			}
		}, 500);

		if (!frm.is_new()) {
			frm.add_custom_button(__("Project Budget"), function () {
				frappe.call({
					method: "jagadamba.jagadamba.api.create_project_budget",
					args: { project: frm.doc.name },
					freeze: true,
					freeze_message: __("Loading..."),
					callback: function (r) {
						if (!r.message) return;
						if (r.message.existing) {
							frappe.set_route("Form", "Project Budget", r.message.existing);
						} else {
							var doc = frappe.model.sync(r.message);
							frappe.set_route("Form", "Project Budget", doc[0].name);
						}
					},
				});
			}, __("Create"));

			frm.add_custom_button(__("Documents"), function () {
				frappe.call({
					method: "jagadamba.jagadamba.api.create_drawing",
					args: { project: frm.doc.name },
					freeze: true,
					freeze_message: __("Loading..."),
					callback: function (r) {
						if (!r.message) return;
						if (r.message.existing) {
							frappe.set_route("Form", "Documents", r.message.existing);
						} else {
							var doc = frappe.model.sync(r.message);
							frappe.set_route("Form", "Documents", doc[0].name);
						}
					},
				});
			}, __("Create"));

			frm.add_custom_button(__("BOM"), () => create_bom_from_project(frm), __("Create"));
		}
	},

	validate(frm) {
		update_estimated_costing(frm);
	},

	custom_types(frm) {
		if (!frm.doc.custom_types) return;
		frappe.call({
			method: "jagadamba.jagadamba.utils.get_cost_center",
			args: { type_name: frm.doc.custom_types },
			callback: (r) => {
				if (r.message) frm.set_value("cost_center", r.message);
			},
		});
	},
});


frappe.ui.form.on("Project Items", {
	estimated_amount(frm) {
		update_estimated_costing(frm);
	},

	custom_project_items_add(frm) {
		update_estimated_costing(frm);
	},

	custom_project_items_remove(frm) {
		update_estimated_costing(frm);
	},
});


function add_custom_project_connections(frm) {
	if (!frm.doc.name || frm.is_new()) return;

	const $form_documents = $(frm.wrapper).find(".transactions .form-documents");
	if (!$form_documents.length) return;
	if ($form_documents.find(".project-custom-links").length) return;

	const doctypes = ["Project Budget", "Documents"];

	const links_html = doctypes.map(dt => `
		<div class="document-link" data-doctype="${frappe.utils.escape_html(dt)}">
			<div class="document-link-badge" data-doctype="${frappe.utils.escape_html(dt)}">
				<span class="count hidden"></span>
				<a class="badge-link">${__(dt)}</a>
			</div>
			<button class="btn btn-new btn-secondary btn-xs icon-btn" data-doctype="${frappe.utils.escape_html(dt)}" title="${__("Create new")}">
				<svg class="icon icon-sm"><use href="#icon-add"></use></svg>
			</button>
		</div>
	`).join("");

	const $group = $(`
		<div class="row project-custom-links">
			<div class="col-md-4">
				<div class="form-link-title">
					<span>${__("Project")}</span>
				</div>
				${links_html}
			</div>
		</div>
	`);

	$form_documents.append($group);

	doctypes.forEach(dt => {
		const $link = $group.find(`.document-link[data-doctype="${dt}"]`);

		frappe.db.count(dt, { filters: { project: frm.doc.name } }).then(count => {
			const $count = $link.find(".count");
			$count.text(count || 0).removeClass("hidden");
		});

		$link.find(".badge-link").on("click", () => {
			frappe.set_route("List", dt, { project: frm.doc.name });
		});

		$link.find(".btn-new").on("click", (e) => {
			e.stopPropagation();
			frappe.new_doc(dt, { project: frm.doc.name });
		});
	});
}


function update_estimated_costing(frm) {
	let total = 0;

	(frm.doc.custom_project_items || []).forEach(row => {
		total += flt(row.estimated_amount);
	});

	frm.set_value("estimated_costing", total);
}

// The BOM's item is the Project's Job Item or Vehicle Type, else the Sales Order's finished good;
// with several finished goods on the order, pick one.
function create_bom_from_project(frm, item) {
	return frappe.call({
		method: "jagadamba.jagadamba.api.create_bom_from_project",
		args: { project: frm.doc.name, item: item || null },
		freeze: true,
		freeze_message: __("Creating BOM..."),
	}).then((r) => {
		const result = r && r.message;
		if (!result) return;
		if (result.choose) {
			frappe.prompt(
				{
					label: __("Finished Good"),
					fieldname: "item",
					fieldtype: "Select",
					options: result.choose.join("\n"),
					default: result.choose[0],
					reqd: 1,
				},
				(values) => create_bom_from_project(frm, values.item),
				__("Which finished good is this BOM for?"),
				__("Create BOM")
			);
			return;
		}
		const doc = frappe.model.sync(result);
		frappe.set_route("Form", "BOM", doc[0].name);
	});
}
