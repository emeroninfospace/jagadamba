"""One-time defaults for existing types; later administrator changes are preserved."""
import functools

import frappe

from jagadamba import customizations
from jagadamba.jagadamba import crm_dashboard
from jagadamba.jagadamba.type_settings import SALES_DOCTYPES, get_configuration

MARKER = "jagadamba.setup_dynamic_estimation_v1"
COST_CODE_MARKER = "jagadamba.setup_estimation_cost_codes_v1"
REMOVE_QUOTATION_ESTIMATION_MARKER = "jagadamba.remove_quotation_estimation_v1"
FORM_CLEANUP_MARKER = "jagadamba.form_cleanup_v1"
QUOTATION_COSTING_MARKER = "jagadamba.enable_quotation_costing_v1"
REMOVE_QUOTATION_PRICING_MARKER = "jagadamba.remove_quotation_pricing_v1"
AUTO_ITEM_CODE_MARKER = "jagadamba.auto_item_code_v1"
ITEM_CLASSIFICATION_MARKER = "jagadamba.item_classification_fields_v1"
BOM_CUTTING_LIST_MARKER = "jagadamba.bom_cutting_list_v1"
DESIGN_MATERIAL_REQUEST_MARKER = "jagadamba.design_engineer_material_request_v1"
BOM_ITEM_DESCRIPTION_MARKER = "jagadamba.bom_item_description_v1"
# Design Engineers raise Material Requests from their BOMs; the approval workflow takes it from there.
DESIGN_MATERIAL_REQUEST_RIGHTS = ("read", "write", "create", "print", "email", "report")
# Types whose store items are coded from the classification sheet on first migrate.
AUTO_ITEM_CODE_TYPES = ("Trailers",)
# Types that quote manufactured jobs and get the Quotation Costing sheet on first migrate.
COSTING_TYPES = ("Oil & Gas",)
# Unused or empty layout fields; dropping them from the fixtures does not delete them on a site.
REMOVED_LAYOUT_FIELDS = (
	("Quotation", "custom_column_break_fqddl"), ("Quotation", "custom_column_break_gmu0q"),
	("Quotation", "custom_column_break_w0z8d"), ("Quotation", "custom_column_break_jwxq5"),
	("Quotation", "custom_estimation_tab"), ("Quotation", "custom_estimation_statement_section"),
	("Quotation", "custom_estimation_statement"), ("Quotation", "custom_item_groups"),
	("Sales Order", "custom_column_break_zo0jd"), ("Sales Order", "custom_column_break_7ozif"),
	("Sales Order", "custom_column_break_flwaf"), ("Sales Order", "custom_column_break_unsqa"),
	("Sales Order", "custom_item_groups"), ("Sales Order", "custom_estimation_cost_source"),
	("Lead", "custom_column_break_ddhxm"),
)
# The Costing sheet brought the pricing fields back to Quotation under their old names, so only
# the old estimation table is removed; deleting the others would drop the new fields on a fresh site.
REMOVED_QUOTATION_FIELDS = (
	"custom_estimation_section", "custom_estimation_cost_source", "custom_estimation_items",
)
# Quotation keeps only Total Estimated Value and Net Profit under its Costing table; the customer
# price is the Job Item's rate in Items, so the VAT/Tax summary is Sales Order only.
REMOVED_QUOTATION_PRICING_FIELDS = (
	"custom_sale_value_without_tax", "custom_vat_percent", "custom_vat_amount", "custom_column_break_og2",
	"custom_tax_percent", "custom_tax_basis", "custom_tax_amount", "custom_total_quoted_value",
)


def _once(marker):
	"""Runs a step once per site; its Patch Log entry records that it ran."""
	def decorate(step):
		@functools.wraps(step)
		def run():
			if frappe.db.exists("Patch Log", {"patch": marker}):
				return
			step()
			frappe.get_doc({"doctype": "Patch Log", "patch": marker}).insert(ignore_permissions=True)
		return run
	return decorate


def execute():
	# Customization files first: the steps below rely on their fields.
	customizations.sync()
	_setup_type_configuration()
	_setup_finished_item_default()
	_remove_quotation_estimation()
	_remove_layout_fields()
	_enable_quotation_costing()
	_remove_quotation_pricing()
	_enable_auto_item_code()
	_fill_item_classification()
	_setup_bom_cutting_list()
	_allow_design_material_requests()
	_fill_bom_item_description()
	crm_dashboard.add_to_workspace()


@_once(MARKER)
def _setup_type_configuration():
	# These are migration defaults for existing installations, not runtime name checks.
	defaults = {
		"Oil & Gas": {"enable_estimation": 1, "show_job_item": 1, "show_project_details": 1},
		"Trailers": {"show_additional_items": 1, "show_vehicle_item": 1, "show_project_details": 1},
		"Trading": {},
	}
	for name, values in defaults.items():
		if not frappe.db.exists("Type", name):
			continue
		if frappe.db.exists("Item Group", "Finished Items"):
			values["finished_item_group"] = "Finished Items"
		if values:
			frappe.db.set_value("Type", name, values, update_modified=False)
		frappe.clear_document_cache("Type", name)
	for name in frappe.get_all("Type", pluck="name"):
		config = {"custom_" + key: value for key, value in get_configuration(name).items()}
		for dt in SALES_DOCTYPES:
			meta = frappe.get_meta(dt)
			values = {key: value for key, value in config.items() if meta.has_field(key)}
			# Metadata only; no submitted financial amounts or existing child rows are rewritten.
			if values:
				frappe.db.set_value(dt, {"custom_types": name}, values, update_modified=False)


@_once(COST_CODE_MARKER)
def _setup_finished_item_default():
	# One-time default; administrators change it in Jagadamba Settings afterwards.
	if not frappe.db.get_single_value("Jagadamba Settings", "default_finished_item_group") \
		and frappe.db.exists("Item Group", "Finished Items"):
		frappe.db.set_single_value("Jagadamba Settings", "default_finished_item_group", "Finished Items")


@_once(REMOVE_QUOTATION_ESTIMATION_MARKER)
def _remove_quotation_estimation():
	"""Removes the old Quotation estimation table. Fixture sync never deletes custom fields,
	so remove them here; stored column values and child rows are left in place."""
	for fieldname in REMOVED_QUOTATION_FIELDS:
		name = "Quotation-" + fieldname
		if frappe.db.exists("Custom Field", name):
			frappe.delete_doc("Custom Field", name, ignore_permissions=True, force=True)
	# The cost-code master only served the Quotation estimate.
	if frappe.db.exists("DocType", "Estimation Cost Code"):
		frappe.delete_doc("DocType", "Estimation Cost Code", ignore_permissions=True, force=True)
	frappe.clear_cache(doctype="Quotation")


@_once(FORM_CLEANUP_MARKER)
def _remove_layout_fields():
	"""Removes empty column breaks and unused hidden fields; stored column values stay."""
	for doctype, fieldname in REMOVED_LAYOUT_FIELDS:
		name = doctype + "-" + fieldname
		if frappe.db.exists("Custom Field", name):
			frappe.delete_doc("Custom Field", name, ignore_permissions=True, force=True)
	for doctype in {doctype for doctype, _ in REMOVED_LAYOUT_FIELDS}:
		frappe.clear_cache(doctype=doctype)


@_once(QUOTATION_COSTING_MARKER)
def _enable_quotation_costing():
	"""The Costing sheet follows the Type's Enable Costing and Pricing flag. Tick it once for the
	job-quoting types so the sheet appears after upgrading; administrators can untick it later."""
	for name in COSTING_TYPES:
		if frappe.db.exists("Type", name):
			frappe.db.set_value("Type", name, "enable_estimation", 1, update_modified=False)
			frappe.clear_document_cache("Type", name)


@_once(REMOVE_QUOTATION_PRICING_MARKER)
def _remove_quotation_pricing():
	"""Drops the Quotation VAT/Tax summary fields; stored column values are left in place."""
	for fieldname in REMOVED_QUOTATION_PRICING_FIELDS:
		name = "Quotation-" + fieldname
		if frappe.db.exists("Custom Field", name):
			frappe.delete_doc("Custom Field", name, ignore_permissions=True, force=True)
	frappe.clear_cache(doctype="Quotation")


@_once(AUTO_ITEM_CODE_MARKER)
def _enable_auto_item_code():
	"""Ticks Auto Item Code once on Trailers; administrators can change it afterwards."""
	for name in AUTO_ITEM_CODE_TYPES:
		if frappe.db.exists("Type", name):
			frappe.db.set_value("Type", name, "auto_item_code", 1, update_modified=False)
			frappe.clear_document_cache("Type", name)


@_once(ITEM_CLASSIFICATION_MARKER)
def _fill_item_classification():
	"""Fills Auto Item Code from each Item's Type, and Material Category / Mat Group from the
	Item Group's parents for Trailers items in a prefixed sub-group. Runs once; saving an Item
	keeps them in step afterwards."""
	frappe.db.sql("""UPDATE `tabItem` it JOIN `tabType` ty ON ty.name = it.custom_types
		SET it.custom_auto_item_code = ty.auto_item_code""")
	frappe.db.sql("""UPDATE `tabItem` it
		JOIN `tabItem Group` sg ON sg.name = it.item_group
		LEFT JOIN `tabItem Group` mg ON mg.name = sg.parent_item_group
		SET it.custom_mat_group = sg.parent_item_group, it.custom_material_category = mg.parent_item_group
		WHERE it.custom_auto_item_code = 1 AND CHAR_LENGTH(IFNULL(sg.custom_item_code_prefix, '')) = 6""")


@_once(BOM_CUTTING_LIST_MARKER)
def _setup_bom_cutting_list():
	"""Ticks BOM Cutting List once on Trailers, copies it onto existing BOMs, and removes the BOM
	Vehicle Type field (fixture sync never deletes custom fields; stored values stay)."""
	for name in AUTO_ITEM_CODE_TYPES:
		if frappe.db.exists("Type", name):
			frappe.db.set_value("Type", name, "bom_cutting_list", 1, update_modified=False)
			frappe.clear_document_cache("Type", name)
	frappe.db.sql("""UPDATE `tabBOM` bom JOIN `tabType` ty ON ty.name = bom.custom_types
		SET bom.custom_cutting_list = ty.bom_cutting_list""")
	if frappe.db.exists("Custom Field", "BOM-custom_vehicle_type"):
		frappe.delete_doc("Custom Field", "BOM-custom_vehicle_type", ignore_permissions=True, force=True)
		frappe.clear_cache(doctype="BOM")


@_once(DESIGN_MATERIAL_REQUEST_MARKER)
def _allow_design_material_requests():
	"""Gives Design Engineer the Material Request rights above, without submit, cancel or delete.
	add_permission first copies the standard permissions into custom ones when there are none."""
	from frappe.permissions import add_permission, update_permission_property

	if not frappe.db.exists("Role", "Design Engineer"):
		return
	add_permission("Material Request", "Design Engineer", 0)
	for right in DESIGN_MATERIAL_REQUEST_RIGHTS:
		update_permission_property("Material Request", "Design Engineer", 0, right, 1)


@_once(BOM_ITEM_DESCRIPTION_MARKER)
def _fill_bom_item_description():
	"""Fills the Description shown under Item on BOMs made before it existed (new BOMs fetch it
	from the Item), from the Item Description the BOM already holds."""
	frappe.db.sql("""UPDATE `tabBOM` SET custom_item_description = description
		WHERE IFNULL(custom_item_description, '') = '' AND IFNULL(description, '') != ''""")
