"""BOM Creator: start a new one from the material tree of a previous BOM or BOM Creator.

The copy opens in the BOM Creator tree view, where materials can be edited before the BOM
Creator is submitted and its BOMs are created. Rows are written in tree order (each assembly
before its materials) with Parent Row No; ERPNext fills the reference ids and Is Expandable."""
import frappe
from frappe import _
from frappe.utils import cint, flt

SOURCES = {"Previous BOM": "BOM", "Previous BOM Creator": "BOM Creator"}
# BOM Creator Item fields copied from a BOM Creator row or a BOM Item line.
ROW_FIELDS = ("item_code", "qty", "uom", "stock_uom", "conversion_factor", "source_warehouse",
	"allow_alternative_item", "sourced_by_supplier", "description")
# Not Project: the new BOMs belong to the project picked in the dialog, not the previous one's.
HEADER_FIELDS = ("rm_cost_as_per", "buying_price_list", "default_warehouse")


def _row(line, fg_item, parent_row_no, factor):
	row = {field: line.get(field) for field in ROW_FIELDS}
	row.update(fg_item=fg_item, parent_row_no=parent_row_no, do_not_explode=1,
		qty=flt(line.get("qty")) * factor)
	row["stock_qty"] = row["qty"] * flt(line.get("conversion_factor") or 1)
	return row


def rows_from_bom_creator(source, item_code, factor=1):
	"""A BOM Creator's rows, in their order, for a new one whose final product is item_code.

	Each row goes under the row of its parent item (fg_item), as the tree view shows it. A saved
	Parent Row No is kept only when it points at that item: older BOM Creators can hold one that
	points at another assembly, and ERPNext then leaves the row out of the BOMs it creates."""
	lines = sorted(source.get("items") or [], key=lambda line: cint(line.get("idx")))
	position = {cint(line.get("idx")): number for number, line in enumerate(lines, 1)}
	first_of_item = {}
	for number, line in enumerate(lines, 1):
		first_of_item.setdefault(line.get("item_code"), number)

	rows = []
	for line in lines:
		fg_item = line.get("fg_item")
		saved = position.get(cint(line.get("parent_row_no")))
		if saved and lines[saved - 1].get("item_code") == fg_item:
			parent = saved
		elif fg_item and fg_item != source.get("item_code"):
			parent = first_of_item.get(fg_item)
		else:
			parent = None
		if parent:
			row = _row(line, fg_item, str(parent), factor)
		else:
			row = _row(line, item_code, "", factor)
		if line.get("instruction"):
			row["instruction"] = line.get("instruction")
		rows.append(row)
	return rows


def rows_from_bom(bom, item_code, get_bom, factor=1):
	"""A BOM's lines as a tree: a line with its own BOM (and not Do Not Explode) becomes an assembly
	whose materials follow it, scaled from that BOM's quantity to the line's quantity.
	get_bom(name) returns a BOM; one BOM already on the path is not opened again."""
	rows = []

	def walk(doc, fg_item, parent_row_no, scale, path):
		for line in sorted(doc.get("items") or [], key=lambda line: cint(line.get("idx"))):
			rows.append(_row(line, fg_item, parent_row_no, scale))
			sub = line.get("bom_no")
			if sub and not cint(line.get("do_not_explode")) and sub not in path:
				child = get_bom(sub)
				walk(child, line.get("item_code"), str(len(rows)),
					rows[-1]["qty"] / (flt(child.get("quantity")) or 1), path | {sub})

	walk(bom, item_code, "", factor, {bom.get("name")})
	return rows


@frappe.whitelist()
def create_from_previous(name, company, item_code, qty, source_type, source, currency=None,
		conversion_rate=None, project=None):
	"""Creates a BOM Creator holding a copy of source's material tree and returns its name.
	Quantities are scaled when qty differs from the source's quantity."""
	doctype = SOURCES.get(source_type)
	if not doctype or not source:
		frappe.throw(_("Select the previous BOM or BOM Creator to copy"))
	previous = frappe.get_doc(doctype, source)
	previous.check_permission("read")
	if previous.docstatus == 2:
		frappe.throw(_("{0} {1} is cancelled").format(_(doctype), source))

	source_qty = flt(previous.get("quantity") if doctype == "BOM" else previous.get("qty")) or 1
	factor = (flt(qty) or source_qty) / source_qty
	if doctype == "BOM":
		rows = rows_from_bom(previous, item_code, lambda bom: frappe.get_doc("BOM", bom), factor)
	else:
		rows = rows_from_bom_creator(previous, item_code, factor)
	if not rows:
		frappe.throw(_("{0} {1} has no materials to copy").format(_(doctype), source))

	doc = frappe.get_doc({
		"doctype": "BOM Creator",
		"name": name,
		"company": company,
		"item_code": item_code,
		"qty": flt(qty) or source_qty,
		"currency": currency or previous.get("currency"),
		"conversion_rate": flt(conversion_rate) or flt(previous.get("conversion_rate")) or 1,
		**{field: previous.get(field) for field in HEADER_FIELDS if previous.get(field)},
		"project": project or None,
		"remarks": _("Copied from {0} {1}").format(_(doctype), source),
		"items": rows,
	})
	doc.insert()
	return doc.name


@frappe.whitelist()
def create_multi_level_boms(name):
	"""Create Multi-level BOM, from the saved BOM Creator rather than the copy open in the browser:
	submitting already starts the BOM creation, which updates the BOM Creator, so the open copy is
	out of date and ERPNext's own call stops with "Document has been modified after you have opened
	it". Returns the status and the BOMs made so far."""
	doc = frappe.get_doc("BOM Creator", name)
	doc.check_permission("submit")
	if doc.docstatus != 1:
		frappe.throw(_("Submit the BOM Creator first; submitting creates its BOMs"))
	boms = frappe.get_all("BOM", filters={"bom_creator": name, "docstatus": 1}, pluck="name", order_by="creation")
	if doc.status not in ("Completed", "In Progress"):
		doc.enqueue_create_boms()
	return {"status": doc.status, "boms": boms}
